"""Tierra Clara — FastAPI backend.

Run from the project root:
    uvicorn app.main:app --reload

Endpoints:
    POST /api/transcribe   audio (multipart) → {transcription: str}
    POST /api/analyze      {text: str} → AnalyzeResponse
    POST /api/explore      {question: str} → ExploreResponse
"""

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import certifi
import pymongo
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

load_dotenv()

import google.genai as genai
from google.adk.runners import InMemoryRunner
from google.genai import types

from tierra_clara.agents.comparator import run_analysis
from tierra_clara.agents.db_explorer import make_db_explorer_agent
from tierra_clara.agents.root_agent import build_site_input, extract_site_input, transcribe_audio
from tierra_clara.domain.schemas import AnalysisReport
from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_analogous_projects import MongoAnalogousProjectsClient
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Audit paths (relative to project root) ────────────────────────────────────

_ROOT = Path(__file__).parent.parent
_REGULATION_AUDIT = _ROOT / "data" / "audit" / "regulation_queries.jsonl"
_ANALOGOUS_AUDIT = _ROOT / "data" / "audit" / "analogous_queries.jsonl"
_COMPARATOR_AUDIT = _ROOT / "data" / "audit" / "comparator_runs.jsonl"
_ROOT_AGENT_AUDIT = _ROOT / "data" / "audit" / "root_agent_runs.jsonl"

# ── Audio validation ──────────────────────────────────────────────────────────

_MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB

_ACCEPTED_MIME_TYPES: dict[str, str] = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/x-m4a": "m4a",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/aac": "aac",
    "audio/ogg": "ogg",
}


# ── API schemas ───────────────────────────────────────────────────────────────


class TranscribeResponse(BaseModel):
    transcription: str


class AnalyzeRequest(BaseModel):
    text: str
    input_type: Literal["audio", "text"] = "text"
    audio_duration_seconds: float | None = None


class AnalyzeResponse(BaseModel):
    status: Literal["incomplete", "complete"]
    missing_fields: list[str] = []
    report: AnalysisReport | None = None


class ExploreRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=500)


class ExploreResponse(BaseModel):
    answer: str
    tool_calls: list[dict]  # each dict: {tool, args, result}
    elapsed_seconds: float


# ── Audit logging ─────────────────────────────────────────────────────────────


def _log_pipeline_run(
    site_id: str | None,
    input_type: str,
    audio_duration_seconds: float | None,
    transcription_length: int,
    extraction_succeeded: bool,
    missing_fields: list[str],
    analysis_invoked: bool,
    report_id: str | None,
    total_elapsed_seconds: float,
) -> None:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "site_id": site_id,
        "input_type": input_type,
        "audio_duration_seconds": audio_duration_seconds,
        "transcription_length": transcription_length,
        "extraction_succeeded": extraction_succeeded,
        "missing_fields": missing_fields,
        "analysis_invoked": analysis_invoked,
        "report_id": report_id,
        "total_elapsed_seconds": round(total_elapsed_seconds, 1),
    }
    _ROOT_AGENT_AUDIT.parent.mkdir(parents=True, exist_ok=True)
    with _ROOT_AGENT_AUDIT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ── Lifespan ──────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI):
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    db = mongo_client["tierra_clara"]

    app.state.genai_client = genai_client
    app.state.mongo_client = mongo_client
    app.state.embedding_port = GeminiEmbeddingClient(genai_client)
    app.state.regulation_port = MongoRegulationClient(db["regulation_corpus"])
    app.state.analogous_port = MongoAnalogousProjectsClient(db["analogous_projects"])

    log.info("Tierra Clara API started — clients initialized")
    yield
    mongo_client.close()
    log.info("Tierra Clara API shutdown — connections closed")


# ── App ───────────────────────────────────────────────────────────────────────


app = FastAPI(title="Tierra Clara", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)


# ── Endpoints ─────────────────────────────────────────────────────────────────


@app.post("/api/transcribe", response_model=TranscribeResponse)
async def transcribe_endpoint(
    request: Request,
    audio: UploadFile = File(...),
) -> TranscribeResponse:
    content = await audio.read()

    if len(content) > _MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"El audio excede el límite de 10 MB ({len(content) // (1024*1024)} MB recibidos).",
        )

    mime_type = (audio.content_type or "").lower()
    if mime_type not in _ACCEPTED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Formato de audio no soportado: '{mime_type}'. "
                "Formatos aceptados: mp3, m4a, wav, aac, ogg."
            ),
        )

    transcription = await transcribe_audio(
        audio_bytes=content,
        genai_client=request.app.state.genai_client,
        mime_type=mime_type,
    )
    return TranscribeResponse(transcription=transcription)


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze_endpoint(
    request: Request,
    body: AnalyzeRequest,
) -> AnalyzeResponse:
    import time

    t0 = time.monotonic()
    site_id: str | None = None
    report_id: str | None = None
    missing_fields: list[str] = []
    analysis_invoked = False

    try:
        extracted = await extract_site_input(
            text=body.text,
            genai_client=request.app.state.genai_client,
        )

        missing_fields = extracted.missing_fields

        if missing_fields:
            return AnalyzeResponse(status="incomplete", missing_fields=missing_fields)

        site_input = build_site_input(extracted)
        site_id = site_input.site_id
        analysis_invoked = True

        report = await run_analysis(
            site_input=site_input,
            embedding_port=request.app.state.embedding_port,
            regulation_port=request.app.state.regulation_port,
            analogous_port=request.app.state.analogous_port,
            regulation_audit_path=_REGULATION_AUDIT,
            analogous_audit_path=_ANALOGOUS_AUDIT,
            comparator_audit_path=_COMPARATOR_AUDIT,
            genai_client=request.app.state.genai_client,
        )

        report_id = report.report_id
        return AnalyzeResponse(status="complete", report=report)

    finally:
        _log_pipeline_run(
            site_id=site_id,
            input_type=body.input_type,
            audio_duration_seconds=body.audio_duration_seconds,
            transcription_length=len(body.text),
            extraction_succeeded=not bool(missing_fields) or missing_fields == ["error_parsing"],
            missing_fields=missing_fields,
            analysis_invoked=analysis_invoked,
            report_id=report_id,
            total_elapsed_seconds=time.monotonic() - t0,
        )


# ── DB explorer helper ────────────────────────────────────────────────────────


async def _run_db_explorer(question: str) -> tuple[str, list[dict]]:
    agent = make_db_explorer_agent()
    runner = InMemoryRunner(agent=agent, app_name="tierra_clara")
    session = await runner.session_service.create_session(
        app_name="tierra_clara",
        user_id="explore_user",
    )
    message = types.Content(
        role="user",
        parts=[types.Part(text=question)],
    )

    tool_calls: list[dict] = []
    final_answer = ""
    pending_calls: dict[str, dict] = {}

    async for event in runner.run_async(
        user_id="explore_user",
        session_id=session.id,
        new_message=message,
    ):
        if event.content and event.content.parts:
            for part in event.content.parts:
                fc = getattr(part, "function_call", None)
                fr = getattr(part, "function_response", None)
                if fc:
                    call_key = fc.id or fc.name
                    pending_calls[call_key] = {
                        "tool": fc.name,
                        "args": dict(fc.args or {}),
                        "result": None,
                    }
                elif fr:
                    call_key = fr.id or fr.name
                    entry = pending_calls.pop(call_key, None) or {
                        "tool": fr.name,
                        "args": {},
                        "result": None,
                    }
                    raw = json.dumps(fr.response, ensure_ascii=False)
                    entry["result"] = raw[:800] + "…" if len(raw) > 800 else raw
                    tool_calls.append(entry)

        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    final_answer = part.text
                    break

    return final_answer, tool_calls


@app.post("/api/explore", response_model=ExploreResponse)
async def explore_endpoint(
    body: ExploreRequest,
) -> ExploreResponse:
    import time

    t0 = time.monotonic()
    try:
        answer, tool_calls = await _run_db_explorer(body.question)
        elapsed = round(time.monotonic() - t0, 1)
        log.info("explore_endpoint: %d tool calls, %.1fs", len(tool_calls), elapsed)
        return ExploreResponse(answer=answer, tool_calls=tool_calls, elapsed_seconds=elapsed)
    except Exception as exc:
        log.error("explore_endpoint failed: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error del agente explorador: {str(exc)}")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


# Sirve el frontend estático (landing + chat) desde el mismo origen que la API,
# para que el app desplegado sea una sola URL y el frontend llame a /api/*
# de forma relativa. Se monta al final: las rutas /api/* y /health tienen prioridad.
_FRONTEND_DIR = _ROOT / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
