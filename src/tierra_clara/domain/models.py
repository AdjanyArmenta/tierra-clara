from dataclasses import dataclass


@dataclass(frozen=True)
class SolarResource:
    """Solar irradiance climatology for a geographic point (NASA POWER)."""

    latitude: float
    longitude: float
    ghi_annual_kwh_m2_day: float
    ghi_monthly_kwh_m2_day: dict[str, float]
