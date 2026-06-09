from dataclasses import dataclass


@dataclass(frozen=True)
class SolarResource:
    """Solar irradiance climatology for a geographic point (NASA POWER)."""

    latitude: float
    longitude: float
    ghi_annual_kwh_m2_day: float
    ghi_monthly_kwh_m2_day: dict[str, float]


@dataclass(frozen=True)
class RegulationResult:
    """One article chunk returned by a regulation vector search."""

    law_code: str
    article_number: int
    article_variant: str
    article_label: str
    text: str
    topics: tuple[str, ...]
    relevance: float


@dataclass(frozen=True)
class AnalogousProjectResult:
    """One project returned by an analogous-projects vector search."""

    citation_id: str          # "geocomunes:{source_id}"
    name: str
    developer: str | None
    state: str
    municipality: str
    project_type: str
    regulatory_status: str
    capacity_mw: float | None
    area_hectares: float | None
    ejidal_land_hectares: float | None
    permiso_mia: str | None
    permiso_cre: str | None
    subasta_electrica: str | None
    description: str
    key_factors: tuple[str, ...]
    is_emblematic: bool
    relevance: float
