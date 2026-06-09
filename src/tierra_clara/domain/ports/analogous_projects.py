from typing import Protocol

from tierra_clara.domain.models import AnalogousProjectResult


class AnalogousProjectsSearchPort(Protocol):
    async def search(self, embedding: list[float], max_results: int) -> list[AnalogousProjectResult]: ...
