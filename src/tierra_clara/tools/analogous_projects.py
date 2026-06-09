import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from tierra_clara.domain.models import AnalogousProjectResult
from tierra_clara.domain.ports.analogous_projects import AnalogousProjectsSearchPort
from tierra_clara.domain.ports.embedding import EmbeddingPort

log = logging.getLogger(__name__)


def _result_to_dict(r: AnalogousProjectResult) -> dict:
    return {
        "citation_id": r.citation_id,
        "name": r.name,
        "developer": r.developer,
        "state": r.state,
        "municipality": r.municipality,
        "project_type": r.project_type,
        "regulatory_status": r.regulatory_status,
        "capacity_mw": r.capacity_mw,
        "area_hectares": r.area_hectares,
        "ejidal_land_hectares": r.ejidal_land_hectares,
        "permiso_mia": r.permiso_mia,
        "permiso_cre": r.permiso_cre,
        "subasta_electrica": r.subasta_electrica,
        "description": r.description,
        "key_factors": list(r.key_factors),
        "is_emblematic": r.is_emblematic,
        "relevance": round(r.relevance, 4),
    }


def _log_query(audit_path: Path, query: str, results: list[dict]) -> None:
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "query": query,
        "results_count": len(results),
        "top_citation_ids": [r["citation_id"] for r in results[:3]],
        "top_relevance": results[0]["relevance"] if results else None,
        "emblematic_count": sum(1 for r in results if r["is_emblematic"]),
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def make_search_analogous_projects_tool(
    embedding_port: EmbeddingPort,
    analogous_port: AnalogousProjectsSearchPort,
    audit_path: Path,
) -> Callable:
    """Factory that returns the search_analogous_projects ADK tool."""

    async def search_analogous_projects(query: str, max_results: int = 5) -> list[dict]:
        """Searches historical analogous renewable energy projects in the Yucatán Peninsula.

        Performs semantic vector search over 38 projects from the GeoComunes 2019
        dataset, including 4 emblematic cases with detailed descriptions and legal
        factors (Ticul A, Yucatán Solar, Dzilam Bravo, Cansahcab).

        Use this tool when you need to identify precedents, recurring risks, or
        patterns from past projects similar to the one being evaluated.

        Args:
            query: Natural language description of the project characteristics or
                   risks to look for.
                   Example: "proyecto solar con tierras ejidales sin consulta previa
                   y denuncia de despojo agrario"
            max_results: Number of projects to return (1–10, default 5).

        Returns:
            List of dicts, each with:
              - citation_id: "geocomunes:{source_id}" identifier
              - name: Project name
              - developer: Developer company (may be None)
              - state, municipality: Location
              - project_type: "solar" | "eólico" | "solar_eólico" | "biomasa" | "desconocido"
              - regulatory_status: Current status (e.g. "aprobado", "negado", "suspendido")
              - capacity_mw, area_hectares, ejidal_land_hectares: Scale indicators (may be None)
              - permiso_mia, permiso_cre, subasta_electrica: Permit identifiers (may be None)
              - description: Rich contextual description (detailed for emblematic projects)
              - key_factors: List of key legal/social factors (detailed for emblematic projects)
              - is_emblematic: True for the 4 well-documented emblematic cases
              - relevance: Cosine similarity score (0–1, higher is more similar)
            Empty list if no projects found.
        """
        embedding = await embedding_port.embed(query)
        results = await analogous_port.search(embedding, max_results)
        output = [_result_to_dict(r) for r in results]
        _log_query(audit_path, query, output)
        log.info("search_analogous_projects: query=%r results=%d", query[:60], len(output))
        return output

    return search_analogous_projects
