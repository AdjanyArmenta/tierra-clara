import asyncio

import pymongo.collection

from tierra_clara.domain.models import AnalogousProjectResult

_VECTOR_INDEX = "analogous_projects_vector_index"

# Hardcoded to the 4 deeply-documented emblematic cases. Not derived from description
# length because basic projects will also have non-empty descriptions after enrichment.
_EMBLEMATIC_SOURCE_IDS: frozenset[str] = frozenset({"gc_002", "gc_015", "gc_020", "gc_036"})


class MongoAnalogousProjectsClient:
    def __init__(self, collection: pymongo.collection.Collection) -> None:
        self._collection = collection

    async def search(self, embedding: list[float], max_results: int) -> list[AnalogousProjectResult]:
        pipeline = [
            {
                "$vectorSearch": {
                    "index": _VECTOR_INDEX,
                    "path": "embedding",
                    "queryVector": embedding,
                    "numCandidates": max(100, max_results * 20),
                    "limit": max_results,
                }
            },
            {
                "$project": {
                    "_id": 0,
                    "source_id": 1,
                    "name": 1,
                    "developer": 1,
                    "state": 1,
                    "municipality": 1,
                    "project_type": 1,
                    "regulatory_status": 1,
                    "capacity_mw": 1,
                    "area_hectares": 1,
                    "ejidal_land_hectares": 1,
                    "permiso_mia": 1,
                    "permiso_cre": 1,
                    "subasta_electrica": 1,
                    "description": 1,
                    "key_factors": 1,
                    "relevance": {"$meta": "vectorSearchScore"},
                }
            },
            # Orden determinista: por score desc y, en caso de empate exacto,
            # por source_id asc — para que el conjunto que se pasa al ranking
            # de Gemini sea idéntico entre corridas con el mismo input.
            {"$sort": {"relevance": -1, "source_id": 1}},
        ]
        docs = await asyncio.to_thread(lambda: list(self._collection.aggregate(pipeline)))
        return [
            AnalogousProjectResult(
                citation_id=f"geocomunes:{doc['source_id']}",
                name=doc["name"],
                developer=doc.get("developer"),
                state=doc["state"],
                municipality=doc["municipality"],
                project_type=doc["project_type"],
                regulatory_status=doc["regulatory_status"],
                capacity_mw=doc.get("capacity_mw"),
                area_hectares=doc.get("area_hectares"),
                ejidal_land_hectares=doc.get("ejidal_land_hectares"),
                permiso_mia=doc.get("permiso_mia"),
                permiso_cre=doc.get("permiso_cre"),
                subasta_electrica=doc.get("subasta_electrica"),
                description=doc.get("description", ""),
                key_factors=tuple(doc.get("key_factors", [])),
                is_emblematic=doc.get("source_id") in _EMBLEMATIC_SOURCE_IDS,
                relevance=doc["relevance"],
            )
            for doc in docs
        ]
