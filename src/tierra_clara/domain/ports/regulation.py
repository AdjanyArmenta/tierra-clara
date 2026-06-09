from typing import Protocol

from tierra_clara.domain.models import RegulationResult


class RegulationSearchPort(Protocol):
    async def search(self, embedding: list[float], max_results: int) -> list[RegulationResult]: ...
