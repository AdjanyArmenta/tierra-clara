import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from tierra_clara.domain.models import RegulationResult
from tierra_clara.domain.ports.embedding import EmbeddingPort
from tierra_clara.domain.ports.regulation import RegulationSearchPort

log = logging.getLogger(__name__)

_LAW_NAMES: dict[str, str] = {
    "convenio_169_oit": "Convenio 169 OIT",
    "ley_agraria": "Ley Agraria",
    "ley_industria_electrica": "Ley de la Industria Eléctrica",
    "reglamento_ley_industria_electrica": "Reglamento de la Ley de la Industria Eléctrica",
    "lgeepa": "LGEEPA",
}


def _citation_id(r: RegulationResult) -> str:
    return f"{r.law_code}:{r.article_number}:{r.article_variant}"


def _result_to_dict(r: RegulationResult) -> dict:
    return {
        "citation_id": _citation_id(r),
        "law_name": _LAW_NAMES.get(r.law_code, r.law_code),
        "article_label": r.article_label,
        "law_code": r.law_code,
        "text": r.text,
        "topics": list(r.topics),
        "relevance": round(r.relevance, 4),
    }


def _log_query(audit_path: Path, query: str, results: list[dict]) -> None:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "query": query,
        "results_count": len(results),
        "top_citation_ids": [r["citation_id"] for r in results[:3]],
        "top_relevance": results[0]["relevance"] if results else None,
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def make_search_regulation_tool(
    embedding_port: EmbeddingPort,
    regulation_port: RegulationSearchPort,
    audit_path: Path,
) -> Callable:
    """Factory that returns the search_regulation ADK tool."""

    async def search_regulation(query: str, max_results: int = 5) -> list[dict]:
        """Searches the Mexican federal regulatory corpus for articles relevant to a query.

        Performs semantic vector search over 955 pre-embedded article chunks from
        5 laws: Convenio 169 OIT, Ley Agraria, Ley de la Industria Eléctrica,
        Reglamento de la LIE, and LGEEPA.

        Use this tool when you need to identify legal obligations, rights, or
        procedures applicable to a renewable energy project site in Mexico.

        Args:
            query: Natural language description of the legal question or topic.
                   Example: "obligaciones de consulta previa a comunidades indígenas
                   antes de autorizar proyectos de energía renovable"
            max_results: Number of articles to return (1–10, default 5).

        Returns:
            List of dicts, each with:
              - citation_id: "{law_code}:{article_number}:{article_variant}" identifier
              - law_name: Human-readable law name in Spanish
              - article_label: Verbatim article label (e.g. "Artículo 6")
              - law_code: Machine-readable law identifier
              - text: Full article text
              - topics: List of topic codes (controlled vocabulary)
              - relevance: Cosine similarity score (0–1, higher is more relevant)
            Empty list if no articles found.
        """
        embedding = await embedding_port.embed(query)
        results = await regulation_port.search(embedding, max_results)
        output = [_result_to_dict(r) for r in results]
        _log_query(audit_path, query, output)
        log.info("search_regulation: query=%r results=%d", query[:60], len(output))
        return output

    return search_regulation
