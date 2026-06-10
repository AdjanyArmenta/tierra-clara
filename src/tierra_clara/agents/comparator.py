import asyncio
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import google.genai as genai
from google.adk.runners import InMemoryRunner
from google.genai import types
from google.genai import types as genai_types
from pydantic import ValidationError

from tierra_clara.agents.site_analyzer import (
    _try_extract_json_fallback,
    extract_site_analysis,
    make_site_analyzer_agent,
)
from tierra_clara.domain.ports.analogous_projects import AnalogousProjectsSearchPort
from tierra_clara.domain.ports.embedding import EmbeddingPort
from tierra_clara.domain.ports.regulation import RegulationSearchPort
from tierra_clara.domain.schemas import (
    AnalysisMetadata,
    AnalysisReport,
    ComparativeOutput,
    SiteAnalysis,
    SiteInput,
)
from tierra_clara.prompts.comparator import build_comparative_prompt
from tierra_clara.tools.analogous_projects import make_search_analogous_projects_tool

log = logging.getLogger(__name__)

_OUTPUT_RE = re.compile(r"<output_json>(.*?)</output_json>", re.DOTALL)


# ── ID and logging ────────────────────────────────────────────────────────────


def _generate_report_id(audit_path: Path) -> str:
    date_str = datetime.now().strftime("%Y_%m_%d")
    seq = 1
    if audit_path.exists():
        seq = sum(1 for _ in audit_path.open(encoding="utf-8")) + 1
    return f"report_{date_str}_{seq:03d}"


def _log_run(
    audit_path: Path,
    report_id: str,
    site_id: str,
    analogous_query: str,
    analogous_projects: list[dict],
    comparative_reasoning_succeeded: bool,
    elapsed_seconds: float,
) -> None:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "report_id": report_id,
        "site_id": site_id,
        "analogous_query_used": analogous_query,
        "num_analogous_retrieved": len(analogous_projects),
        "top_analogous_citation_ids": [p["citation_id"] for p in analogous_projects[:3]],
        "comparative_reasoning_succeeded": comparative_reasoning_succeeded,
        "elapsed_seconds": elapsed_seconds,
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ── Site analysis (step 1a) ───────────────────────────────────────────────────


_CORRECTIVE_PROMPTS = [
    (
        "Tu análisis fue correcto pero la respuesta no incluyó el bloque de salida estructurada. "
        "Reproduce EXACTAMENTE el mismo análisis en el formato requerido, envuelto en:\n"
        "<output_json>\n{ ... }\n</output_json>\n"
        "No cambies el contenido del análisis. Solo el formato."
    ),
    (
        "El bloque <output_json> sigue faltando o malformado. "
        "Escribe ÚNICAMENTE el bloque JSON, sin texto antes ni después:\n\n"
        "<output_json>\n"
        '{"site_id": "...", "project_name": "...", "summary": "...", '
        '"applicable_articles": [...], "community_rights": [...], '
        '"red_flags": [...], "required_procedures": [...], '
        '"data_gaps": [...], "queries_made": [...]}\n'
        "</output_json>"
    ),
]


async def _analyze_site(
    runner: InMemoryRunner,
    site_input: SiteInput,
) -> tuple[SiteAnalysis | None, float]:
    user_id = f"user_{site_input.site_id}"
    session = await runner.session_service.create_session(
        app_name="tierra_clara",
        user_id=user_id,
    )
    message = types.Content(
        role="user",
        parts=[types.Part(text=site_input.model_dump_json(ensure_ascii=False))],
    )
    t0 = time.monotonic()
    raw_response = ""
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session.id,
        new_message=message,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            raw_response = event.content.parts[0].text or ""
    elapsed = time.monotonic() - t0

    analysis = extract_site_analysis(raw_response)
    if analysis is not None:
        log.info("site_analyzer completed site %s in %.1fs", site_input.site_id, elapsed)
        return analysis, elapsed

    # Two corrective retries with progressively more explicit prompts
    for attempt, corrective_text in enumerate(_CORRECTIVE_PROMPTS, start=1):
        log.warning(
            "site_analyzer: attempt %d parse failed for site %s — sending corrective retry %d",
            attempt,
            site_input.site_id,
            attempt,
        )
        corrective = types.Content(
            role="user",
            parts=[types.Part(text=corrective_text)],
        )
        raw_response = ""
        async for event in runner.run_async(
            user_id=user_id,
            session_id=session.id,
            new_message=corrective,
        ):
            if event.is_final_response() and event.content and event.content.parts:
                raw_response = event.content.parts[0].text or ""

        analysis = extract_site_analysis(raw_response)
        if analysis is not None:
            log.info(
                "site_analyzer: corrective retry %d succeeded for site %s (total %.1fs)",
                attempt,
                site_input.site_id,
                time.monotonic() - t0,
            )
            return analysis, time.monotonic() - t0

    log.error(
        "site_analyzer: all attempts failed for site %s (%.1fs elapsed)",
        site_input.site_id,
        time.monotonic() - t0,
    )
    return None, time.monotonic() - t0


# ── Analogous query construction (step 1b) ───────────────────────────────────


def _build_analogous_query(site: SiteInput) -> str:
    # Solo campos estructurados deterministas (technology/capacity/municipality/state).
    # Se omite community_context (texto libre): su no-determinismo residual a
    # temperature=0 cascadeaba al embedding → al vector search → al precedente #1.
    return (
        f"proyecto de energía {site.technology} de {site.capacity_mw} MW "
        f"en {site.municipality}, {site.state}"
    )


# ── Comparative reasoning (step 2) ───────────────────────────────────────────


def _extract_comparative_output(text: str) -> ComparativeOutput | None:
    match = _OUTPUT_RE.search(text)
    if match:
        raw = match.group(1).strip()
    else:
        log.warning("comparator: no <output_json> tag in step-2 — attempting direct JSON extraction")
        data = _try_extract_json_fallback(text)
        if data is None:
            log.warning("comparator: no JSON object found in step-2 response (len=%d)", len(text))
            return None
        try:
            return ComparativeOutput.model_validate(data)
        except ValidationError as exc:
            log.warning("comparator: step-2 fallback Pydantic validation failed — %s", exc)
            return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        log.warning("comparator: JSON parse error in step-2 — %s", exc)
        return None
    try:
        return ComparativeOutput.model_validate(data)
    except ValidationError as exc:
        log.warning("comparator: Pydantic validation failed for step-2 — %s", exc)
        return None


async def _run_comparative_reasoning(
    genai_client: genai.Client,
    site_analysis: SiteAnalysis,
    analogous_projects: list[dict],
) -> ComparativeOutput | None:
    site_json = site_analysis.model_dump_json(ensure_ascii=False, indent=2)
    analogous_json = json.dumps(analogous_projects, ensure_ascii=False, indent=2)
    prompt = build_comparative_prompt(site_json, analogous_json)

    _step2_config = genai_types.GenerateContentConfig(temperature=0, seed=42)
    _step2_corrective_prompts = [
        (
            "El JSON producido no es válido o falta el bloque <output_json>.\n"
            f"Tu respuesta anterior fue:\n{{prev_text}}\n\n"
            "Corrige el JSON y responde SOLO con el bloque <output_json>...</output_json> "
            "corregido. Debe incluir: comparative_summary, cross_cutting_risks, "
            "relative_ranking, recommendations_to_user, executive_summary."
        ),
        (
            "Sigue faltando el bloque requerido. Escribe ÚNICAMENTE:\n\n"
            "<output_json>\n"
            '{"executive_summary": "...", "comparative_summary": "...", '
            '"cross_cutting_risks": [...], "relative_ranking": [...], '
            '"recommendations_to_user": "..."}\n'
            "</output_json>"
        ),
    ]

    prev_text = ""
    for attempt in range(3):
        if attempt == 0:
            current_prompt = prompt
        else:
            template = _step2_corrective_prompts[min(attempt - 1, 1)]
            current_prompt = template.replace("{prev_text}", prev_text[:500])
            log.warning("comparator: step-2 attempt %d failed — sending corrective retry %d", attempt, attempt)

        response = await genai_client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=current_prompt,
            config=_step2_config,
        )
        prev_text = response.text or ""
        result = _extract_comparative_output(prev_text)
        if result is not None:
            if attempt > 0:
                log.info("comparator: step-2 corrective retry %d succeeded", attempt)
            return result

    log.error("comparator: step-2 failed after 3 attempts")
    return None


# ── Main entry point ─────────────────────────────────────────────────────────


async def run_analysis(
    site_input: SiteInput,
    embedding_port: EmbeddingPort,
    regulation_port: RegulationSearchPort,
    analogous_port: AnalogousProjectsSearchPort,
    regulation_audit_path: Path,
    analogous_audit_path: Path,
    comparator_audit_path: Path,
    genai_client: genai.Client,
) -> AnalysisReport:
    """Analyze one site: parallel legal analysis + analogous search, then comparative reasoning.

    Raises RuntimeError if site_analyzer fails (no legal analysis = no report).
    If analogous search fails, continues with empty list (non-fatal).
    If step-2 LLM fails after retry, returns report with empty comparative fields
    and metadata.comparative_reasoning_succeeded=False.
    """
    report_id = _generate_report_id(comparator_audit_path)
    t0 = time.monotonic()
    log.info("Analysis %s started for site %s", report_id, site_input.site_id)

    analogous_query = _build_analogous_query(site_input)
    analogous_projects: list[dict] = []
    comparative_reasoning_succeeded = False

    try:
        # ── Step 1: parallel ─────────────────────────────────────────────────
        agent = make_site_analyzer_agent(
            embedding_port=embedding_port,
            regulation_port=regulation_port,
            audit_path=regulation_audit_path,
        )
        runner = InMemoryRunner(agent=agent, app_name="tierra_clara")

        search_analogous = make_search_analogous_projects_tool(
            embedding_port=embedding_port,
            analogous_port=analogous_port,
            audit_path=analogous_audit_path,
        )

        raw_results = await asyncio.gather(
            _analyze_site(runner, site_input),
            search_analogous(analogous_query, max_results=5),
            return_exceptions=True,
        )
        site_result, analogous_result = raw_results

        # Site analysis failure is fatal
        if isinstance(site_result, Exception):
            raise RuntimeError(f"site_analyzer raised an exception: {site_result}") from site_result
        site_analysis, site_elapsed = site_result
        if site_analysis is None:
            raise RuntimeError("site_analyzer did not produce a valid <output_json> block")

        # Analogous search failure is non-fatal
        if isinstance(analogous_result, Exception):
            log.warning("search_analogous_projects failed: %s — proceeding with []", analogous_result)
        else:
            analogous_projects = analogous_result

        log.info(
            "Step 1 done — site_analyzer: %.1fs, analogous retrieved: %d",
            site_elapsed,
            len(analogous_projects),
        )

        # ── Step 2: comparative reasoning ────────────────────────────────────
        comparative_output = await _run_comparative_reasoning(
            genai_client=genai_client,
            site_analysis=site_analysis,
            analogous_projects=analogous_projects,
        )
        comparative_reasoning_succeeded = comparative_output is not None

        elapsed = time.monotonic() - t0
        metadata = AnalysisMetadata(
            site_id=site_input.site_id,
            num_analogous_retrieved=len(analogous_projects),
            comparative_reasoning_succeeded=comparative_reasoning_succeeded,
            elapsed_seconds=round(elapsed, 1),
        )

        if comparative_output is not None:
            report = AnalysisReport(
                report_id=report_id,
                site_analysis=site_analysis,
                analogous_projects=analogous_projects,
                executive_summary=comparative_output.executive_summary,
                comparative_summary=comparative_output.comparative_summary,
                cross_cutting_risks=comparative_output.cross_cutting_risks,
                relative_ranking=comparative_output.relative_ranking,
                recommendations_to_user=comparative_output.recommendations_to_user,
                metadata=metadata,
            )
        else:
            report = AnalysisReport(
                report_id=report_id,
                site_analysis=site_analysis,
                analogous_projects=analogous_projects,
                metadata=metadata,
            )

        log.info(
            "Analysis %s complete — %.1fs, step-2 succeeded: %s",
            report_id,
            elapsed,
            comparative_reasoning_succeeded,
        )
        return report

    finally:
        _log_run(
            audit_path=comparator_audit_path,
            report_id=report_id,
            site_id=site_input.site_id,
            analogous_query=analogous_query,
            analogous_projects=analogous_projects,
            comparative_reasoning_succeeded=comparative_reasoning_succeeded,
            elapsed_seconds=round(time.monotonic() - t0, 1),
        )
