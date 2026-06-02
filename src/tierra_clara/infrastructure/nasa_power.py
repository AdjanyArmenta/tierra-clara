import httpx

from tierra_clara.domain.models import SolarResource

_BASE_URL = "https://power.larc.nasa.gov/api/temporal/climatology/point"
_PARAMETER = "ALLSKY_SFC_SW_DWN"
_FILL_VALUE = -999.0


class NasaPowerClient:
    def __init__(self, http_client: httpx.AsyncClient) -> None:
        self._http = http_client

    async def get_solar_resource(self, latitude: float, longitude: float) -> SolarResource:
        response = await self._http.get(
            _BASE_URL,
            params={
                "parameters": _PARAMETER,
                "community": "RE",
                "longitude": longitude,
                "latitude": latitude,
                "format": "JSON",
                "header": "false",
            },
        )
        response.raise_for_status()
        return _parse_response(response.json(), latitude, longitude)


def _parse_response(payload: dict, latitude: float, longitude: float) -> SolarResource:
    values: dict[str, float] = payload["properties"]["parameter"][_PARAMETER]
    annual = values.get("ANN", _FILL_VALUE)
    if annual == _FILL_VALUE:
        raise ValueError(
            f"NASA POWER returned no annual GHI data for ({latitude}, {longitude})"
        )
    monthly = {k: v for k, v in values.items() if k != "ANN" and v != _FILL_VALUE}
    return SolarResource(
        latitude=latitude,
        longitude=longitude,
        ghi_annual_kwh_m2_day=annual,
        ghi_monthly_kwh_m2_day=monthly,
    )
