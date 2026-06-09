"""Smoke test for the site_analyzer agent.

Run from the project root:
    python3.11 scripts/test_site_analyzer.py

Requires env vars: GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT,
GOOGLE_APPLICATION_CREDENTIALS, MONGODB_URI (or .env file).
"""

import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import certifi
import pymongo
from dotenv import load_dotenv
import google.genai as genai
from google.adk.runners import InMemoryRunner
from google.genai import types

load_dotenv()

from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient
from tierra_clara.agents.site_analyzer import make_site_analyzer_agent, extract_site_analysis

AUDIT_PATH = Path(__file__).parent.parent / "data" / "audit" / "regulation_queries.jsonl"

TEST_INPUT = {
    "site_id": "test_sitio_001",
    "project_name": "Parque Solar San Francisco de Campeche",
    "technology": "solar",
    "capacity_mw": 180.0,
    "municipality": "Hopelchén",
    "state": "Campeche",
    "latitude": 19.7458,
    "longitude": -89.8419,
    "community_context": (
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
    "proposal_excerpt": (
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
}


async def main() -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    collection = mongo_client["tierra_clara"]["regulation_corpus"]

    agent = make_site_analyzer_agent(
        embedding_port=GeminiEmbeddingClient(genai_client),
        regulation_port=MongoRegulationClient(collection),
        audit_path=AUDIT_PATH,
    )

    runner = InMemoryRunner(agent=agent, app_name="tierra_clara_test")
    session = await runner.session_service.create_session(
        app_name="tierra_clara_test", user_id="test_user"
    )

    user_message = types.Content(
        role="user",
        parts=[types.Part(text=json.dumps(TEST_INPUT, ensure_ascii=False))],
    )

    print("Iniciando análisis del sitio…\n")
    t0 = time.monotonic()
    raw_response = ""

    async for event in runner.run_async(
        user_id="test_user",
        session_id=session.id,
        new_message=user_message,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            raw_response = event.content.parts[0].text or ""

    elapsed = time.monotonic() - t0

    print(f"Tiempo total: {elapsed:.1f}s\n")
    print("=" * 70)

    analysis = extract_site_analysis(raw_response)

    if analysis is None:
        print("ERROR: no se pudo extraer un SiteAnalysis válido.")
        print("\nRespuesta cruda del agente:")
        print(raw_response[:3000])
    else:
        print(f"QUERIES EJECUTADAS ({len(analysis.queries_made)}):")
        for i, q in enumerate(analysis.queries_made, 1):
            print(f"  {i}. {q}")

        print(f"\nARTÍCULOS APLICABLES ({len(analysis.applicable_articles)}):")
        for a in analysis.applicable_articles:
            print(f"  [{a.citation_id}] {a.law_name} — {a.article_label}")
            print(f"    {a.relevance_to_site[:120]}...")

        print(f"\nDERECHOS DE LA COMUNIDAD ({len(analysis.community_rights)}):")
        for r in analysis.community_rights:
            print(f"  • {r}")

        print(f"\nBANDERAS ROJAS ({len(analysis.red_flags)}):")
        for r in analysis.red_flags:
            print(f"  ⚑ {r}")

        print(f"\nPROCEDIMIENTOS REQUERIDOS ({len(analysis.required_procedures)}):")
        for p in analysis.required_procedures:
            print(f"  → {p}")

        print(f"\nBRECHAS DE INFORMACIÓN ({len(analysis.data_gaps)}):")
        for g in analysis.data_gaps:
            print(f"  ? {g}")

        print(f"\nSUMARIO:\n{analysis.summary}")

        print("\n" + "=" * 70)
        print("OUTPUT JSON COMPLETO:")
        print(json.dumps(analysis.model_dump(), ensure_ascii=False, indent=2))

    mongo_client.close()


if __name__ == "__main__":
    asyncio.run(main())
