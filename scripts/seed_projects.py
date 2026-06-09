"""Seed analogous_projects collection from GeoComunes 2019 CSV.

Usage (from project root):
    python3.11 scripts/seed_projects.py data/geocomunes.csv

Expected CSV columns (utf-8 or utf-8-sig, comma-separated):
    source_id, name, empresa, state, municipality, project_type,
    capacity_mw, area_hectares, land_use_change_hectares, ejidal_land_hectares,
    subasta_electrica, permiso_mia, permiso_cre, regulatory_status,
    latitude, longitude
    [status_year]  — optional; defaults to 2019 if absent

Use "SD" (sin datos) for missing numeric or string values.

Requires env vars: GOOGLE_GENAI_USE_VERTEXAI, GOOGLE_CLOUD_PROJECT,
GOOGLE_APPLICATION_CREDENTIALS, MONGODB_URI (or .env file).

Atlas Vector Search index must be created manually in the Atlas UI:
    Collection : tierra_clara.analogous_projects
    Index name : analogous_projects_vector_index
    Field      : embedding (768 dims, cosine similarity)
    Filters    : regulatory_status, project_type, state
"""

import csv
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import certifi
import pymongo
from dotenv import load_dotenv

# Ensure src/ is on the path when running as a script
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import google.genai as genai

from tierra_clara.domain.schemas import AnalogousProject, GeoPoint

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

SOURCE = "geocomunes_2019"
STATUS_YEAR_DEFAULT = 2019
EMBED_BATCH_SIZE = 30  # safe limit for text-embedding-004 on Vertex AI (20K token cap)

_CURATED_PATH = Path(__file__).parent.parent / "data" / "curated" / "emblematic_projects.json"
_BASIC_DESC_PATH = Path(__file__).parent.parent / "data" / "curated" / "basic_descriptions.json"
_AUDIT_PATH = Path(__file__).parent.parent / "data" / "audit" / "projects_seed.jsonl"

# ── CSV parsing helpers ───────────────────────────────────────────────────────

_SD_VALUES = {"SD", "", "-", "N/A", "n/a", "nd", "ND"}


def _str_or_none(value: str) -> str | None:
    stripped = value.strip()
    return None if stripped in _SD_VALUES else stripped


def _float_or_none(value: str) -> float | None:
    s = _str_or_none(value)
    if s is None:
        return None
    try:
        return float(s.replace(",", "."))
    except ValueError:
        log.warning("Cannot parse float from %r", value)
        return None


def _int_or_none(value: str) -> int | None:
    s = _str_or_none(value)
    if s is None:
        return None
    try:
        return int(float(s))
    except ValueError:
        log.warning("Cannot parse int from %r", value)
        return None


def _parse_row(row: dict, enrichments: dict) -> AnalogousProject:
    source_id = row["source_id"].strip()
    enrichment = enrichments.get(source_id, {})

    lat = _float_or_none(row.get("latitude", ""))
    lon = _float_or_none(row.get("longitude", ""))
    location = GeoPoint(coordinates=[lon, lat]) if lat is not None and lon is not None else None

    status_year_raw = row.get("status_year", str(STATUS_YEAR_DEFAULT))
    now = datetime.now(timezone.utc)

    return AnalogousProject(
        source=SOURCE,
        source_id=source_id,
        name=row["name"].strip(),
        location=location,
        state=row["state"].strip(),
        municipality=row["municipality"].strip(),
        project_type=row["project_type"].strip(),
        capacity_mw=_float_or_none(row.get("capacity_mw", "")),
        area_hectares=_float_or_none(row.get("area_hectares", "")),
        land_use_change_hectares=_float_or_none(row.get("land_use_change_hectares", "")),
        ejidal_land_hectares=_float_or_none(row.get("ejidal_land_hectares", "")),
        regulatory_status=row["regulatory_status"].strip(),
        status_year=_int_or_none(status_year_raw),
        developer=_str_or_none(row.get("empresa", "")),
        subasta_electrica=_str_or_none(row.get("subasta_electrica", "")),
        permiso_mia=_str_or_none(row.get("permiso_mia", "")),
        permiso_cre=_str_or_none(row.get("permiso_cre", "")),
        description=enrichment.get("description", ""),
        key_factors=enrichment.get("key_factors", []),
        # embedding filled later by embed_projects()
        created_at=now,
        updated_at=now,
    )


# ── Embedding text construction ───────────────────────────────────────────────


def _build_embedding_text(p: AnalogousProject) -> str:
    """Build Spanish-language text for vector embedding.

    Structured fields provide baseline semantic coverage for all 38 projects.
    description + key_factors provide rich semantic depth for the 4 emblematic ones.
    """
    parts = [f"{p.name}."]
    parts.append(f"Proyecto de energía {p.project_type} en {p.municipality}, {p.state}.")

    if p.capacity_mw is not None:
        parts.append(f"Capacidad: {p.capacity_mw} MW.")
    if p.area_hectares is not None:
        parts.append(f"Superficie total: {p.area_hectares} hectáreas.")
    if p.ejidal_land_hectares is not None:
        parts.append(f"Tierras ejidales afectadas: {p.ejidal_land_hectares} hectáreas.")
    if p.developer:
        parts.append(f"Desarrollador: {p.developer}.")

    year_str = f" ({p.status_year})" if p.status_year else ""
    parts.append(f"Estado regulatorio: {p.regulatory_status}{year_str}.")

    if p.description:
        parts.append(p.description)
    if p.key_factors:
        parts.append("Factores clave: " + "; ".join(p.key_factors) + ".")

    return " ".join(parts)


# ── Embedding ─────────────────────────────────────────────────────────────────


def embed_projects(
    client: genai.Client, projects: list[AnalogousProject], texts: list[str]
) -> None:
    """Embed all projects in-place, batched to stay under the 20K token limit."""
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch_texts = texts[start : start + EMBED_BATCH_SIZE]
        batch_projects = projects[start : start + EMBED_BATCH_SIZE]
        response = client.models.embed_content(
            model="text-embedding-004",
            contents=batch_texts,
        )
        for project, emb in zip(batch_projects, response.embeddings):
            project.embedding = list(emb.values)
        log.info("Embedded batch %d–%d", start + 1, start + len(batch_texts))


# ── Upsert ────────────────────────────────────────────────────────────────────


def upsert_project(
    collection: pymongo.collection.Collection,
    project: AnalogousProject,
    is_emblematic: bool,
    audit_file,
) -> None:
    now = datetime.now(timezone.utc)
    doc = project.model_dump(exclude={"created_at"})
    doc["updated_at"] = now
    # Store GeoJSON location as plain dict (model_dump already does this)

    collection.update_one(
        {"source": project.source, "source_id": project.source_id},
        {
            "$set": doc,
            "$setOnInsert": {"created_at": project.created_at},
        },
        upsert=True,
    )

    audit_file.write(
        json.dumps(
            {
                "timestamp": now.isoformat(),
                "source_id": project.source_id,
                "name": project.name,
                "status": "upserted",
                "is_emblematic": is_emblematic,
                "num_key_factors": len(project.key_factors),
                "embedding_length": len(project.embedding),
            },
            ensure_ascii=False,
        )
        + "\n"
    )
    audit_file.flush()


# ── Main ─────────────────────────────────────────────────────────────────────


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3.11 scripts/seed_projects.py data/geocomunes.csv")
        sys.exit(1)

    csv_path = Path(sys.argv[1])
    if not csv_path.exists():
        log.error("CSV not found: %s", csv_path)
        sys.exit(1)

    emblematic_raw = json.loads(_CURATED_PATH.read_text(encoding="utf-8"))
    basic_raw = json.loads(_BASIC_DESC_PATH.read_text(encoding="utf-8"))

    # Basic descriptions as baseline; emblematic entries take priority on overlap
    enrichments: dict = {k: v for k, v in basic_raw.items() if not k.startswith("_")}
    enrichments.update({k: v for k, v in emblematic_raw.items() if not k.startswith("_")})

    # Only the 4 emblematic projects — used for audit log flag
    emblematic_ids = {k for k in emblematic_raw if not k.startswith("_")}
    log.info(
        "Loaded enrichments: %d emblematic, %d basic",
        len(emblematic_ids),
        len(enrichments) - len(emblematic_ids),
    )

    # ── Parse CSV ──────────────────────────────────────────────────────────────
    projects: list[AnalogousProject] = []
    parse_errors: list[str] = []

    with csv_path.open(encoding="utf-8-sig") as f:  # utf-8-sig handles Excel BOM
        reader = csv.DictReader(f)
        for row in reader:
            source_id = row.get("source_id", "?").strip()
            try:
                projects.append(_parse_row(row, enrichments))
            except Exception as exc:
                log.warning("Skipping source_id=%r — parse error: %s", source_id, exc)
                parse_errors.append(source_id)

    log.info(
        "Parsed %d projects (%d emblematic), %d parse errors",
        len(projects),
        sum(1 for p in projects if p.source_id in emblematic_ids),
        len(parse_errors),
    )
    if parse_errors:
        log.warning("Parse errors on: %s", parse_errors)

    if not projects:
        log.error("No projects parsed — check CSV path and format")
        sys.exit(1)

    # ── Embed ──────────────────────────────────────────────────────────────────
    genai_client = genai.Client()
    texts = [_build_embedding_text(p) for p in projects]
    log.info("Building embeddings for %d projects...", len(projects))
    t_embed = time.monotonic()
    embed_projects(genai_client, projects, texts)
    log.info("Embeddings done in %.1fs", time.monotonic() - t_embed)

    # ── Upsert ─────────────────────────────────────────────────────────────────
    mongo_client = pymongo.MongoClient(os.environ["MONGODB_URI"], tlsCAFile=certifi.where())
    collection = mongo_client["tierra_clara"]["analogous_projects"]

    collection.create_index(
        [("source", 1), ("source_id", 1)],
        unique=True,
        name="analogous_project_unique_key",
    )
    log.info("Unique index ensured on analogous_projects")

    _AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    upserted = 0
    errors = 0

    with _AUDIT_PATH.open("a", encoding="utf-8") as audit_file:
        for project in projects:
            try:
                upsert_project(collection, project, project.source_id in emblematic_ids, audit_file)
                upserted += 1
            except Exception as exc:
                log.error("Upsert failed for %s: %s", project.source_id, exc)
                errors += 1
                audit_file.write(
                    json.dumps(
                        {
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "source_id": project.source_id,
                            "name": project.name,
                            "status": "error",
                            "error": str(exc),
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                audit_file.flush()

    log.info(
        "Seed complete: %d upserted, %d errors (audit: %s)",
        upserted,
        errors,
        _AUDIT_PATH,
    )
    mongo_client.close()


if __name__ == "__main__":
    main()
