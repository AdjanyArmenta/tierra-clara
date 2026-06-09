"""Smoke test: pipeline completo audio → transcripción → extracción → análisis.

Run desde la raíz del proyecto:
    python3.11 scripts/test_root_agent.py

Usa data/demo/demo_audio.mp3 (40s, caso Hopelchén).

Resultados esperados:
- Fase 1: transcripción captura números, lugares, cláusulas (~200-400 chars)
- Fase 2: missing_fields == [] (audio tiene todos los campos críticos)
- Fase 3: AnalysisReport con executive_summary, ≥7 red_flags,
          comparative_reasoning_succeeded=True
- Tiempo total: ~95s
"""

import asyncio
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import certifi
import pymongo
from dotenv import load_dotenv
import google.genai as genai

load_dotenv()

from tierra_clara.agents.comparator import run_analysis
from tierra_clara.agents.root_agent import build_site_input, extract_site_input, transcribe_audio
from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_analogous_projects import MongoAnalogousProjectsClient
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient

AUDIO_PATH = Path(__file__).parent.parent / "data" / "demo" / "demo_audio.mp3"
AUDIO_DURATION_SECONDS = 40.0

REGULATION_AUDIT = Path(__file__).parent.parent / "data" / "audit" / "regulation_queries.jsonl"
ANALOGOUS_AUDIT  = Path(__file__).parent.parent / "data" / "audit" / "analogous_queries.jsonl"
COMPARATOR_AUDIT = Path(__file__).parent.parent / "data" / "audit" / "comparator_runs.jsonl"


def _ok(label: str, passed: bool, detail: str = "") -> None:
    tag = "OK    " if passed else "REVISAR"
    note = f"  ({detail})" if detail else ""
    print(f"  [{tag}] {label}{note}")


async def main() -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    db = mongo_client["tierra_clara"]

    embedding_port = GeminiEmbeddingClient(genai_client)
    regulation_port = MongoRegulationClient(db["regulation_corpus"])
    analogous_port  = MongoAnalogousProjectsClient(db["analogous_projects"])

    t_wall = time.monotonic()

    # ── Fase 1: Transcripción ─────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print("FASE 1 — TRANSCRIPCIÓN")
    print("="*70)

    audio_bytes = AUDIO_PATH.read_bytes()
    print(f"Audio: {AUDIO_PATH.name}  ({len(audio_bytes)/1024:.1f} KB, {AUDIO_DURATION_SECONDS}s)\n")

    t0 = time.monotonic()
    transcription = await transcribe_audio(
        audio_bytes=audio_bytes,
        genai_client=genai_client,
        mime_type="audio/mpeg",
    )
    t_transcribe = time.monotonic() - t0

    print(f"Transcripción ({len(transcription)} chars, {t_transcribe:.1f}s):\n")
    print(transcription)

    print()
    _ok("Transcripción con contenido", len(transcription) > 50, f"{len(transcription)} chars")

    # ── Fase 2: Extracción ────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print("FASE 2 — EXTRACCIÓN DE CAMPOS")
    print("="*70 + "\n")

    t0 = time.monotonic()
    extracted = await extract_site_input(text=transcription, genai_client=genai_client)
    t_extract = time.monotonic() - t0

    print(f"  project_name  : {extracted.project_name}")
    print(f"  technology    : {extracted.technology}")
    print(f"  capacity_mw   : {extracted.capacity_mw}")
    print(f"  municipality  : {extracted.municipality}")
    print(f"  state         : {extracted.state}")

    ctx = extracted.community_context
    print(f"  community_context ({len(ctx)} chars): {ctx[:120]}{'...' if len(ctx) > 120 else ''}")

    exc = extracted.proposal_excerpt
    print(f"  proposal_excerpt  ({len(exc)} chars): {exc[:120]}{'...' if len(exc) > 120 else ''}")

    if extracted.missing_fields:
        print(f"\n  missing_fields: {extracted.missing_fields}  ← campos faltantes")
    else:
        print(f"\n  missing_fields: []  ✓  (todos los campos críticos presentes)")

    print(f"  (extracción en {t_extract:.1f}s)\n")

    _ok("Extracción sin campos faltantes", not extracted.missing_fields,
        f"missing={extracted.missing_fields}" if extracted.missing_fields else "")

    if extracted.missing_fields:
        print("\nFase 3 omitida — campos críticos faltantes.")
        print("En el frontend, el usuario completaría los campos que faltan.")
        mongo_client.close()
        return

    # ── Fase 3: Análisis completo ─────────────────────────────────────────────
    print(f"\n{'='*70}")
    print("FASE 3 — ANÁLISIS COMPLETO")
    print("="*70 + "\n")

    site_input = build_site_input(extracted)

    # Construir query de análogos con la misma lógica que agents/comparator.py
    analogous_query = (
        f"proyecto de energía {site_input.technology} de {site_input.capacity_mw} MW "
        f"en {site_input.municipality}, {site_input.state}. "
        f"{site_input.community_context[:300]}"
    )

    print(f"  site_id         : {site_input.site_id}")
    print(f"  analogous_query : {analogous_query[:120]}...\n")

    t0 = time.monotonic()
    report = await run_analysis(
        site_input=site_input,
        embedding_port=embedding_port,
        regulation_port=regulation_port,
        analogous_port=analogous_port,
        regulation_audit_path=REGULATION_AUDIT,
        analogous_audit_path=ANALOGOUS_AUDIT,
        comparator_audit_path=COMPARATOR_AUDIT,
        genai_client=genai_client,
    )
    t_analysis = time.monotonic() - t0

    print(f"  report_id   : {report.report_id}")
    print(f"  Tiempo      : {t_analysis:.1f}s")
    print(f"  Razonamiento: {'OK' if report.metadata.comparative_reasoning_succeeded else 'FALLÓ'}")
    print(f"  Análogos    : {report.metadata.num_analogous_retrieved}")

    print(f"\n── EXECUTIVE SUMMARY {'─'*49}")
    print(report.executive_summary or "(vacío)")

    print(f"\n── RED FLAGS ({len(report.site_analysis.red_flags)}) {'─'*56}")
    for rf in report.site_analysis.red_flags:
        print(f"  • {rf}")

    print(f"\n── ANÁLOGOS RECUPERADOS {'─'*46}")
    for p in report.analogous_projects:
        flag = "  [EMBLEMÁTICO]" if p["is_emblematic"] else ""
        print(f"  {p['citation_id']}  {p['name']}  relevance={p['relevance']}{flag}")

    print(f"\n── COMPARATIVE SUMMARY (primeros 500 chars) {'─'*26}")
    print(report.comparative_summary[:500] or "(vacío)")

    print(f"\n── CROSS-CUTTING RISKS ({len(report.cross_cutting_risks)}) {'─'*46}")
    for r in report.cross_cutting_risks:
        print(f"  • {r}")

    print(f"\n── RELATIVE RANKING {'─'*50}")
    for r in report.relative_ranking:
        print(f"  #{r.rank} [{r.citation_id}]")
        print(f"     {r.rationale[:120]}{'...' if len(r.rationale) > 120 else ''}")

    print(f"\n── RECOMENDACIONES (primeros 600 chars) {'─'*31}")
    print(report.recommendations_to_user[:600] or "(vacío)")

    # ── Veredicto final ───────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print("VEREDICTO")
    print("="*70)

    _ok("Transcripción con contenido",     len(transcription) > 50,
        f"{len(transcription)} chars")
    _ok("Extracción sin campos faltantes", not extracted.missing_fields)
    _ok("executive_summary presente",      len(report.executive_summary) > 0)
    _ok("Red flags ≥ 7",                   len(report.site_analysis.red_flags) >= 7,
        f"{len(report.site_analysis.red_flags)} encontrados")
    _ok("Razonamiento comparativo",         report.metadata.comparative_reasoning_succeeded)

    t_total = time.monotonic() - t_wall
    print(f"\n  Tiempo total : {t_total:.1f}s")
    print(f"    transcripción : {t_transcribe:.1f}s")
    print(f"    extracción    : {t_extract:.1f}s")
    print(f"    análisis      : {t_analysis:.1f}s")

    print(f"\nAudit: {COMPARATOR_AUDIT}")
    mongo_client.close()


if __name__ == "__main__":
    asyncio.run(main())
