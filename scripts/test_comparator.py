"""Smoke test for the full analysis pipeline (site_analyzer + analogous + comparative reasoning).

Run from the project root:
    python3.11 scripts/test_comparator.py

Requires env vars: GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT,
GOOGLE_APPLICATION_CREDENTIALS, MONGODB_URI (or .env file).

Expected results:
- site_analysis: 7+ red_flags (same as validated site_analyzer smoke test)
- analogous_projects: Cansahcab (gc_036) and/or Ticul A (gc_002) in top 3
- comparative_summary: connects Hopelchén red_flags to historical outcomes, cites citation_ids
- relative_ranking: 5 projects ranked with rationale
- recommendations_to_user: actionable steps before the assembly
- Total time: ~50-70s
"""

import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import certifi
import pymongo
from dotenv import load_dotenv
import google.genai as genai

load_dotenv()

from tierra_clara.agents.comparator import run_analysis
from tierra_clara.domain.schemas import SiteInput
from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_analogous_projects import MongoAnalogousProjectsClient
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient

REGULATION_AUDIT = Path(__file__).parent.parent / "data" / "audit" / "regulation_queries.jsonl"
ANALOGOUS_AUDIT = Path(__file__).parent.parent / "data" / "audit" / "analogous_queries.jsonl"
COMPARATOR_AUDIT = Path(__file__).parent.parent / "data" / "audit" / "comparator_runs.jsonl"

SITE = SiteInput(
    site_id="test_sitio_001",
    project_name="Parque Solar San Francisco de Campeche",
    technology="solar",
    capacity_mw=180.0,
    municipality="Hopelchén",
    state="Campeche",
    latitude=19.7458,
    longitude=-89.8419,
    community_context=(
        "El polígono propuesto se ubica sobre tierras ejidales del ejido "
        "San Francisco, comunidad maya con aproximadamente 320 ejidatarios. "
        "La propuesta del desarrollador (Energía Renovable del Sureste S.A. "
        "de C.V.) plantea un contrato de arrendamiento por 30 años con "
        "opción a prórroga de 30 años adicionales, por una superficie de "
        "420 hectáreas. La asamblea ejidal se realizó el 15 de marzo de "
        "2026; según el acta, asistieron 87 ejidatarios y la propuesta se "
        "aprobó por mayoría simple. No se documenta que se haya realizado "
        "consulta libre, previa e informada en los términos del Convenio "
        "169 OIT. La comunidad recibió la propuesta en español, no en "
        "maya. El sitio se ubica a aproximadamente 8 km de la Reserva de "
        "la Biósfera Los Petenes, pero la propuesta no presenta análisis "
        "de impacto sobre corredores biológicos. El desarrollador menciona "
        "haber iniciado trámite de Manifestación de Impacto Ambiental "
        "modalidad regional ante SEMARNAT, pero no se incluye copia ni "
        "número de expediente. No se menciona si se ha solicitado permiso "
        "de generación ante la CRE."
    ),
    proposal_excerpt=(
        "Cláusula 7.2: El Arrendatario tendrá derecho exclusivo de uso, "
        "goce y explotación de la superficie arrendada para los fines del "
        "Proyecto, así como para cualquier otra actividad accesoria que "
        "el Arrendatario considere necesaria. El Arrendador (Ejido) se "
        "obliga a no interferir con las operaciones del Arrendatario y a "
        "garantizar el acceso permanente al predio durante la vigencia "
        "del presente contrato.\n\n"
        "Cláusula 12.1: Las controversias derivadas del presente contrato "
        "serán resueltas mediante arbitraje en la Ciudad de México conforme "
        "a las reglas de la CANACO, renunciando expresamente las partes a "
        "cualquier otra jurisdicción que pudiera corresponderles."
    ),
)


async def main() -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())

    embedding_port = GeminiEmbeddingClient(genai_client)
    regulation_port = MongoRegulationClient(mongo_client["tierra_clara"]["regulation_corpus"])
    analogous_port = MongoAnalogousProjectsClient(mongo_client["tierra_clara"]["analogous_projects"])

    print("Lanzando análisis completo (site_analyzer + análogos + razonamiento comparativo)…\n")

    report = await run_analysis(
        site_input=SITE,
        embedding_port=embedding_port,
        regulation_port=regulation_port,
        analogous_port=analogous_port,
        regulation_audit_path=REGULATION_AUDIT,
        analogous_audit_path=ANALOGOUS_AUDIT,
        comparator_audit_path=COMPARATOR_AUDIT,
        genai_client=genai_client,
    )

    print(f"report_id  : {report.report_id}")
    print(f"Tiempo total: {report.metadata.elapsed_seconds}s")
    print(f"Análogos recuperados: {report.metadata.num_analogous_retrieved}")
    print(f"Razonamiento comparativo: {'OK' if report.metadata.comparative_reasoning_succeeded else 'FALLÓ'}")

    sa = report.site_analysis
    print(f"\n── SITE ANALYSIS ──────────────────────────────────────────────────────")
    print(f"Red flags  ({len(sa.red_flags)}): {'OK (≥7)' if len(sa.red_flags) >= 7 else f'REVISAR ({len(sa.red_flags)} < 7)'}")
    for rf in sa.red_flags:
        print(f"  • {rf}")
    print(f"Artículos  ({len(sa.applicable_articles)})")
    print(f"Queries    ({len(sa.queries_made)}): {sa.queries_made[0][:70]}...")

    print(f"\n── ANÁLOGOS RECUPERADOS ───────────────────────────────────────────────")
    for p in report.analogous_projects:
        flag = " [EMBLEMÁTICO]" if p["is_emblematic"] else ""
        print(f"  {p['citation_id']}  {p['name']}  relevance={p['relevance']}{flag}")

    print(f"\n── COMPARATIVE SUMMARY ────────────────────────────────────────────────")
    print(report.comparative_summary or "(vacío — step 2 falló)")

    print(f"\n── CROSS-CUTTING RISKS ({len(report.cross_cutting_risks)}) ─────────────────────────────")
    for r in report.cross_cutting_risks:
        print(f"  • {r}")

    print(f"\n── RELATIVE RANKING ───────────────────────────────────────────────────")
    for r in report.relative_ranking:
        print(f"  #{r.rank} [{r.citation_id}]")
        print(f"     {r.rationale[:120]}...")

    print(f"\n── RECOMMENDATIONS TO USER ────────────────────────────────────────────")
    print(report.recommendations_to_user or "(vacío — step 2 falló)")

    print(f"\nAudit log: {COMPARATOR_AUDIT}")
    print("\nOUTPUT JSON COMPLETO:")
    print(json.dumps(report.model_dump(), ensure_ascii=False, indent=2))

    mongo_client.close()


if __name__ == "__main__":
    asyncio.run(main())
