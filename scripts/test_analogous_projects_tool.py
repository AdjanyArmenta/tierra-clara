"""Manual smoke test for the analogous projects search tool.

Run from the project root:
    python3.11 scripts/test_analogous_projects_tool.py

Requires env vars: GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT,
GOOGLE_APPLICATION_CREDENTIALS, MONGODB_URI (or .env file).

Atlas Vector Search index must exist:
    Collection : tierra_clara.analogous_projects
    Index name : analogous_projects_vector_index
"""

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import certifi
import pymongo
from dotenv import load_dotenv
import google.genai as genai

load_dotenv()

from tierra_clara.infrastructure.gemini_embedding import GeminiEmbeddingClient
from tierra_clara.infrastructure.mongo_analogous_projects import MongoAnalogousProjectsClient
from tierra_clara.tools.analogous_projects import make_search_analogous_projects_tool

QUERIES = [
    # 1. Espera: Ticul A (gc_002) — despojo ejidal, denuncia CIDH
    "proyecto solar en tierras ejidales con denuncia comunitaria",
    # 2. Espera: Cansahcab (gc_036) y otros negados por SEMARNAT/CRE
    "parque eólico negado por SEMARNAT",
    # 3. Espera: Yucatán Solar (gc_015) — cenote ceremonial (más sutil que "amparo")
    "proyecto con afectación a sitio sagrado o ceremonial",
    # 4. Espera: Dzilam Bravo (gc_020) — autoabastecimiento corporativo Cinépolis/Mars
    "energía solar para autoabastecimiento corporativo",
    # 5. CONTROL: NO debería traer emblemáticos arriba; espera proyectos básicos
    #    (Yuumilik, San Ignacio, Sucilá, Telchac, etc.)
    "proyecto pequeño en operación con permisos completos",
]

AUDIT_PATH = Path(__file__).parent.parent / "data" / "audit" / "analogous_queries.jsonl"


async def main() -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    collection = mongo_client["tierra_clara"]["analogous_projects"]

    tool = make_search_analogous_projects_tool(
        embedding_port=GeminiEmbeddingClient(genai_client),
        analogous_port=MongoAnalogousProjectsClient(collection),
        audit_path=AUDIT_PATH,
    )

    all_ok = True

    for i, query in enumerate(QUERIES, 1):
        is_control = i == 5
        label = "CONTROL" if is_control else f"Query {i}"
        print(f"\n{'='*70}")
        print(f"{label}: {query}")
        print("=" * 70)

        results = await tool(query, max_results=5)

        if not results:
            print("  (sin resultados) *** FALLA: se esperaban resultados ***")
            all_ok = False
            continue

        for rank, r in enumerate(results, 1):
            flag = " [EMBLEMÁTICO]" if r["is_emblematic"] else ""
            print(
                f"  #{rank} [{r['citation_id']}] {r['name']}"
                f"  — {r['regulatory_status']}  relevance={r['relevance']}{flag}"
            )
            if r["developer"]:
                print(f"       developer: {r['developer']}")
            if r["capacity_mw"]:
                print(f"       {r['capacity_mw']} MW | {r['area_hectares']} ha")
            if r["ejidal_land_hectares"]:
                print(f"       ejidal: {r['ejidal_land_hectares']} ha")
            if r["key_factors"]:
                for kf in r["key_factors"][:3]:
                    print(f"       • {kf}")

        # Validation
        if r["relevance"] <= 0:
            print("  *** FALLA: relevance <= 0 ***")
            all_ok = False

        if is_control:
            top = results[0]
            if top["is_emblematic"]:
                print(
                    f"\n  *** BANDERA: top-1 es emblemático ({top['citation_id']}) "
                    f"— posible sesgo por volumen de texto ***"
                )
            else:
                print(f"\n  OK CONTROL: top-1 no es emblemático ({top['citation_id']})")

    mongo_client.close()
    print(f"\n\nAudit log: {AUDIT_PATH}")
    print("Resultado general:", "OK" if all_ok else "HAY FALLOS — revisar arriba")


if __name__ == "__main__":
    asyncio.run(main())
