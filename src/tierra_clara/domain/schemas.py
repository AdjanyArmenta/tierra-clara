from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# ── Controlled vocabularies ───────────────────────────────────────────────────

REGULATORY_STATUS = Literal[
    "en_operacion",  # construido y operando
    "aprobado",      # autorizado pero no necesariamente operando
    "en_proceso",    # sin MIA o permisos en trámite
    "suspendido",    # operación suspendida por resolución legal
    "negado",        # permiso denegado en algún punto del proceso
    "cancelado",     # proyecto cancelado por el proponente u otro motivo
    "impugnado",     # bajo impugnación legal activa
    "desconocido",   # sin información suficiente
]

PROJECT_TYPE = Literal["solar", "eólico", "solar_eólico", "biomasa", "desconocido"]


class SiteInput(BaseModel):
    site_id: str
    project_name: str
    technology: str  # "solar" | "eólico" | "solar_eólico"
    capacity_mw: float
    municipality: str
    state: str
    latitude: float | None = None
    longitude: float | None = None
    community_context: str
    proposal_excerpt: str


class ArticleAnalysis(BaseModel):
    citation_id: str
    law_name: str
    article_label: str
    relevance_to_site: str


class SiteAnalysis(BaseModel):
    site_id: str
    project_name: str
    summary: str
    applicable_articles: list[ArticleAnalysis]
    community_rights: list[str]
    red_flags: list[str]
    required_procedures: list[str]
    data_gaps: list[str]
    queries_made: list[str]


class RankedAnalog(BaseModel):
    citation_id: str    # "geocomunes:gc_036"
    rank: int           # 1 = most similar to current site
    rationale: str      # why this analog is relevant (Spanish)


class ComparativeOutput(BaseModel):
    """Validates the JSON produced by the step-2 Gemini call. Not exposed externally."""
    executive_summary: str
    comparative_summary: str
    cross_cutting_risks: list[str]
    relative_ranking: list[RankedAnalog]
    recommendations_to_user: str


class ExtractedSiteInfo(BaseModel):
    """Intermediate result from the LLM extraction step before building SiteInput."""
    project_name: str | None = None
    technology: str | None = None
    capacity_mw: float | None = None
    municipality: str | None = None
    state: str | None = None
    community_context: str = ""
    proposal_excerpt: str = ""
    missing_fields: list[str] = Field(default_factory=list)


class AnalysisMetadata(BaseModel):
    site_id: str
    num_analogous_retrieved: int
    comparative_reasoning_succeeded: bool
    elapsed_seconds: float


# ── Analogous projects ────────────────────────────────────────────────────────


class GeoPoint(BaseModel):
    type: Literal["Point"] = "Point"
    coordinates: list[float]  # [longitude, latitude] — GeoJSON order


class AnalogousProject(BaseModel):
    # Identity
    source: str                              # "geocomunes_2019"
    source_id: str                           # unique id within the source dataset
    # Core descriptors
    name: str
    location: GeoPoint | None = None
    state: str
    municipality: str
    project_type: str                        # PROJECT_TYPE vocabulary
    capacity_mw: float | None = None
    area_hectares: float | None = None
    land_use_change_hectares: float | None = None
    ejidal_land_hectares: float | None = None
    # Regulatory
    regulatory_status: str                   # REGULATORY_STATUS vocabulary
    status_year: int | None = None
    developer: str | None = None
    subasta_electrica: str | None = None     # raw permit field from GeoComunes
    permiso_mia: str | None = None
    permiso_cre: str | None = None
    # Curated content (rich for emblematic, empty for basic projects)
    description: str = ""
    key_factors: list[str] = Field(default_factory=list)
    # Vector search
    embedding: list[float] = Field(default_factory=list)
    # Timestamps
    created_at: datetime
    updated_at: datetime


class AnalysisReport(BaseModel):
    report_id: str
    site_analysis: SiteAnalysis
    analogous_projects: list[dict]          # raw tool output; all fields preserved for frontend
    executive_summary: str = ""
    comparative_summary: str = ""
    cross_cutting_risks: list[str] = Field(default_factory=list)
    relative_ranking: list[RankedAnalog] = Field(default_factory=list)
    recommendations_to_user: str = ""
    metadata: AnalysisMetadata
