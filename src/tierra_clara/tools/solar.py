from collections.abc import Callable

from tierra_clara.domain.ports.solar import SolarPort


def make_solar_tool(solar_port: SolarPort) -> Callable:
    """Factory that returns a solar resource ADK tool bound to solar_port."""

    async def get_solar_resource(latitude: float, longitude: float) -> dict:
        """Fetches annual and monthly solar irradiance (GHI) for a project site.

        Queries the NASA POWER climatology API (multi-year averages, not
        real-time). Use this to assess long-term solar energy potential before
        a feasibility study.

        Args:
            latitude: Latitude in decimal degrees (WGS84). Positive is north.
            longitude: Longitude in decimal degrees (WGS84). Positive is east.

        Returns:
            dict with keys:
              - latitude: echoed back for traceability
              - longitude: echoed back for traceability
              - ghi_annual_kwh_m2_day: annual average GHI (float)
              - ghi_monthly_kwh_m2_day: month code → GHI dict (e.g. "JAN": 4.93)
        """
        resource = await solar_port.get_solar_resource(latitude, longitude)
        return {
            "latitude": resource.latitude,
            "longitude": resource.longitude,
            "ghi_annual_kwh_m2_day": resource.ghi_annual_kwh_m2_day,
            "ghi_monthly_kwh_m2_day": resource.ghi_monthly_kwh_m2_day,
        }

    return get_solar_resource
