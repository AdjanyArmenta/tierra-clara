from typing import Protocol

from tierra_clara.domain.models import SolarResource


class SolarPort(Protocol):
    async def get_solar_resource(self, latitude: float, longitude: float) -> SolarResource:
        ...
