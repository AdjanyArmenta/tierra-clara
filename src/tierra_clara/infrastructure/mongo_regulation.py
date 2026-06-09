import asyncio

import pymongo.collection

from tierra_clara.domain.models import RegulationResult

_VECTOR_INDEX = "regulation_vector_index"


class MongoRegulationClient:
    def __init__(self, collection: pymongo.collection.Collection) -> None:
        self._collection = collection

    async def search(self, embedding: list[float], max_results: int) -> list[RegulationResult]:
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
                    "law_code": 1,
                    "article_number": 1,
                    "article_variant": 1,
                    "article_label": 1,
                    "text": 1,
                    "topics": 1,
                    "relevance": {"$meta": "vectorSearchScore"},
                }
            },
        ]
        docs = await asyncio.to_thread(lambda: list(self._collection.aggregate(pipeline)))
        return [
            RegulationResult(
                law_code=doc["law_code"],
                article_number=doc["article_number"],
                article_variant=doc["article_variant"],
                article_label=doc["article_label"],
                text=doc["text"],
                topics=tuple(doc.get("topics", [])),
                relevance=doc["relevance"],
            )
            for doc in docs
        ]
