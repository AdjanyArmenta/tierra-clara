"""Manual smoke test for the regulation search tool.

Run from the project root:
    python3.11 scripts/test_regulation_tool.py

Requires env vars: GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT,
GOOGLE_APPLICATION_CREDENTIALS, MONGODB_URI (or .env file).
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
from tierra_clara.infrastructure.mongo_regulation import MongoRegulationClient
from tierra_clara.tools.regulation import make_search_regulation_tool

QUERIES = [
    "obligaciones de consulta previa a comunidades indígenas antes de proyectos de energía renovable",
    "derechos de ejidatarios sobre tierras cuando se pretende instalar parques eólicos o solares",
    "manifestación de impacto ambiental para proyectos de generación eléctrica",
    "permisos de la CRE para generación de energía eléctrica",
    "áreas naturales protegidas y restricciones para proyectos industriales",
]

AUDIT_PATH = Path(__file__).parent.parent / "data" / "audit" / "regulation_queries.jsonl"


async def main() -> None:
    genai_client = genai.Client()
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    collection = mongo_client["tierra_clara"]["regulation_corpus"]

    tool = make_search_regulation_tool(
        embedding_port=GeminiEmbeddingClient(genai_client),
        regulation_port=MongoRegulationClient(collection),
        audit_path=AUDIT_PATH,
    )

    for query in QUERIES:
        print(f"\n{'='*70}")
        print(f"QUERY: {query}")
        print("=" * 70)
        results = await tool(query, max_results=3)
        if not results:
            print("  (sin resultados)")
            continue
        for r in results:
            print(f"\n  [{r['citation_id']}] {r['law_name']} — {r['article_label']}  relevance={r['relevance']}")
            print(f"  topics: {', '.join(r['topics']) or '(ninguno)'}")
            print(f"  {r['text'][:300].strip()}...")

    mongo_client.close()
    print(f"\n\nAudit log: {AUDIT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
