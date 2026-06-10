"""End-to-end consistency check for the analysis pipeline.

Transcribes the demo audio ONCE, then runs the full text → extract → analyze
flow N times (default 10) and reports how stable the "precedente #1"
(relative_ranking[0]) is across runs.

Usage:
    .venv/bin/python scripts/validate_consistency.py [N]

Reports:
  - most frequent precedente #1 (citation_id + name)
  - % of successful runs that produced that same top-1
  - % of runs that completed successfully overall
"""

import asyncio
import os
import sys
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")
sys.path.insert(0, str(_ROOT / "src"))

import certifi
import google.genai as genai
import pymongo

from tierra_clara.agents.comparator import run_analysis
from tierra_clara.agents.root_agent import build_site_input, extract_site_input, transcribe_audio
from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_analogous_projects import MongoAnalogousProjectsClient
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient

_DEMO_AUDIO = _ROOT / "data" / "demo" / "demo_audio.mp3"
_AUDIT = _ROOT / "data" / "audit"


async def main(n_runs: int, delay_s: int) -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    db = mongo_client["tierra_clara"]
    embedding_port = GeminiEmbeddingClient(genai_client)
    regulation_port = MongoRegulationClient(db["regulation_corpus"])
    analogous_port = MongoAnalogousProjectsClient(db["analogous_projects"])

    # Transcribe the demo audio ONCE — we test analysis stability, not transcription.
    print(f"Transcribing demo audio: {_DEMO_AUDIO} ...")
    audio_bytes = _DEMO_AUDIO.read_bytes()
    text = await transcribe_audio(audio_bytes, genai_client, mime_type="audio/mpeg")
    print(f"Transcription ({len(text)} chars):\n  {text[:200]}...\n")

    # El audio del demo menciona "Hopelchén" pero no el estado, así que en el
    # flujo real el usuario lo completa en el paso de "campos faltantes".
    # Reproducimos ese texto ya completado, que es lo que el pipeline analiza.
    text = text + " El proyecto está en el estado de Campeche."
    print("(estado completado: 'Campeche', como tras el paso de campos faltantes)\n")
    print(f"Running the full pipeline {n_runs} times (con delay anti-429)...\n")

    top1_ids: list[str] = []
    top1_names: dict[str, str] = {}
    successes = 0

    for i in range(1, n_runs + 1):
        if i > 1:
            await asyncio.sleep(delay_s)  # espacia las llamadas para evitar 429 de Vertex
        try:
            extracted = await extract_site_input(text, genai_client)
            if extracted.missing_fields:
                print(f"run {i:>2}: INCOMPLETE — missing {extracted.missing_fields}")
                continue
            site_input = build_site_input(extracted)
            report = await run_analysis(
                site_input=site_input,
                embedding_port=embedding_port,
                regulation_port=regulation_port,
                analogous_port=analogous_port,
                regulation_audit_path=_AUDIT / "regulation_queries.jsonl",
                analogous_audit_path=_AUDIT / "analogous_queries.jsonl",
                comparator_audit_path=_AUDIT / "comparator_runs.jsonl",
                genai_client=genai_client,
            )
            ok = report.metadata.comparative_reasoning_succeeded and bool(report.relative_ranking)
            if not ok:
                print(f"run {i:>2}: NO RANKING — comparative_reasoning_succeeded="
                      f"{report.metadata.comparative_reasoning_succeeded}")
                continue
            top = report.relative_ranking[0]
            analog = next(
                (a for a in report.analogous_projects if a["citation_id"] == top.citation_id),
                None,
            )
            name = analog["name"] if analog else "?"
            top1_ids.append(top.citation_id)
            top1_names[top.citation_id] = name
            successes += 1
            print(f"run {i:>2}: top-1 = {top.citation_id} ({name})  [{report.metadata.elapsed_seconds}s]")
        except Exception as exc:  # noqa: BLE001 — queremos contar fallos, no abortar
            print(f"run {i:>2}: ERROR — {type(exc).__name__}: {exc}")

    mongo_client.close()

    # ── Report ──────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("CONSISTENCY REPORT")
    print("=" * 60)
    print(f"Total runs:            {n_runs}")
    print(f"Successful runs:       {successes}  ({100*successes/n_runs:.0f}%)")
    if not top1_ids:
        print("No successful runs produced a ranking — nothing to compare.")
        return
    counts = Counter(top1_ids)
    top_id, top_count = counts.most_common(1)[0]
    print(f"Most frequent top-1:   {top_id} ({top1_names[top_id]})")
    print(f"  → appeared in {top_count}/{successes} successful runs "
          f"({100*top_count/successes:.0f}% consistency)")
    print("\nDistribution of precedente #1 across successful runs:")
    for cid, c in counts.most_common():
        print(f"  {c:>2}×  {cid}  ({top1_names[cid]})")


if __name__ == "__main__":
    # Uso: validate_consistency.py [N_runs] [delay_segundos]
    # Si topas 429 de Vertex, sube el delay (p. ej. 60) y baja N (p. ej. 5).
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    delay = int(sys.argv[2]) if len(sys.argv) > 2 else 15
    asyncio.run(main(n, delay))
