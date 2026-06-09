#!/usr/bin/env python3.11
"""
Seed the regulation_corpus MongoDB collection from cleaned law text files.

Pipeline per law:
  1. Parse    — detect article boundaries; truncate reform-decree appendices at
                the first bare "TRANSITORIOS" line (applied to all laws; no-op
                if the marker is absent, e.g. Convenio 169 OIT).
  2. Chunk    — split articles exceeding 400 estimated tokens at Roman-numeral
                fraction boundaries; never mid-paragraph; no overlap.
  3. Classify — one call to gemini-2.5-flash-lite per chunk; Pydantic-validated
                JSON; up to 3 topics from the locked 20-topic taxonomy.
                reasoning logged to data/audit/regulation_classification.jsonl,
                NOT persisted to MongoDB.
  4. Embed    — text-embedding-004 in batches of 100 (batchEmbedContents limit;
                see ai.google.dev/api/embeddings). 768-dimensional vectors.
  5. Upsert   — update_one(upsert=True) keyed on the idempotency tuple.

Idempotency key: (law_code, article_number, article_variant, article_section, chunk_index)

article_variant: "" for base articles, "bis" | "bis_1" | "bis_2" etc. for
    BIS articles added by legislative reform.  BIS articles are complete
    independent articles, NOT subdivisions of the base article.  They are
    NOT encoded in article_section.
article_section: always "" here — reserved for future fraction-level chunking.

Run once per corpus update:
    GOOGLE_API_KEY=... MONGODB_URI=... python3.11 scripts/seed_regulation.py
"""

import json
import logging
import os
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import certifi
import google.genai as genai
import pymongo
import pymongo.collection
from pydantic import BaseModel, Field, ValidationError

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    stream=sys.stderr,
)
log = logging.getLogger(__name__)

# ── Paths ─────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).parent.parent
TXT_DIR = ROOT / "data" / "raw_laws" / "txt"
AUDIT_DIR = ROOT / "data" / "audit"

# ── Constants ─────────────────────────────────────────────────────────────────

# batchEmbedContents API limit for text-embedding-004 (ai.google.dev/api/embeddings).
# On Vertex AI text-embedding-004 uses the predict endpoint which supports up to 250.
EMBED_BATCH_SIZE = 30

# Token estimate: len(text) // 4 (approximation for Spanish)
TOKEN_THRESHOLD = 400

# Progress log line every N chunks (classify + embed + upsert per batch)
LOG_INTERVAL = 50

# Classify retries: exponential backoff 1s, 2s, 4s
_MAX_CLASSIFY_RETRIES = 3

LAW_FILES: dict[str, str] = {
    "convenio_169_oit": "convenio_169_oit.txt",
    "ley_agraria": "ley_agraria.txt",
    "ley_industria_electrica": "ley_industria_electrica.txt",
    "reglamento_ley_industria_electrica": "reglamento_ley_industria_electrica.txt",
    "lgeepa": "lgeepa.txt",
}

# ── Topic taxonomy (locked — see CLAUDE.md) ───────────────────────────────────

TopicCode = Literal[
    "consulta_previa_indigena",
    "asamblea_ejidal",
    "participacion_comunitaria",
    "tierras_ejidales",
    "arriendo_uso_tierras",
    "propiedad_colectiva",
    "permisos_cre",
    "manifestacion_impacto_ambiental",
    "cambio_uso_suelo",
    "areas_naturales_protegidas",
    "biodiversidad",
    "agua",
    "generacion_electrica",
    "interconexion_red",
    "energias_renovables",
    "derechos_humanos_pueblos_indigenas",
    "derechos_colectivos",
    "acceso_informacion_publica",
    "sanciones_responsabilidad",
    "vias_impugnacion",
]

_VALID_TOPIC_CODES = (
    "consulta_previa_indigena, asamblea_ejidal, participacion_comunitaria, "
    "tierras_ejidales, arriendo_uso_tierras, propiedad_colectiva, "
    "permisos_cre, manifestacion_impacto_ambiental, cambio_uso_suelo, "
    "areas_naturales_protegidas, biodiversidad, agua, "
    "generacion_electrica, interconexion_red, energias_renovables, "
    "derechos_humanos_pueblos_indigenas, derechos_colectivos, acceso_informacion_publica, "
    "sanciones_responsabilidad, vias_impugnacion"
)

_TAXONOMY_BLOCK = """
Consultation and participation:
- consulta_previa_indigena: Prior consultation of indigenous/tribal peoples (ILO C169, CPLI); \
government duty to consult before authorizing projects on indigenous territories
- asamblea_ejidal: Ejidal general assembly powers, quorum, convocation, voting, resolutions, \
extraordinary sessions
- participacion_comunitaria: Community participation in environmental or administrative \
proceedings (non-indigenous-specific); public comment periods; citizen notice requirements

Land tenure and use:
- tierras_ejidales: Ejidal land categories (parcelas, uso común, asentamiento humano); \
ejidatario rights; Registro Agrario Nacional; ejido formation and dissolution
- arriendo_uso_tierras: Leases, usufruct, surface rights, occupancy agreements for ejidal/\
communal land; contracts with private parties for land use
- propiedad_colectiva: Collective ownership; bienes comunales; agrarian community rights; \
indigenous collective territorial rights

Permits and authorizations:
- permisos_cre: CRE permits, registrations, authorizations and certificates for electricity \
generation, transmission, distribution, and supply
- manifestacion_impacto_ambiental: EIA/MIA procedure; SEMARNAT authorization; content \
requirements; public consultation; scope of evaluation
- cambio_uso_suelo: Land-use change for forestry land (CUSTF); SEMARNAT authorization; \
technical justification study; compensatory measures

Environmental substantive:
- areas_naturales_protegidas: Federal/state/municipal ANPs; categories (reservas, parques, \
santuarios); buffer zones; management programs; prohibited activities
- biodiversidad: Biodiversity conservation; species and ecosystem protection; endemic/\
endangered species; ecological connectivity; sustainable use
- agua: Water resources; aquifer recharge protection; hydrological impact; CONAGUA water \
concessions; wetlands; groundwater (especially Yucatán karst)

Energy:
- generacion_electrica: Electricity generation; generator types under LIE; generation \
permits; installed capacity; SENER and CRE roles
- interconexion_red: Grid interconnection; contracts with CFE as transmission/distribution \
operator; access to national transmission and distribution networks; wheeling
- energias_renovables: Renewable energy sources (solar, wind, geothermal, small-hydro, \
biomass); clean energy certificates (CELs); renewable targets and obligations

Rights:
- derechos_humanos_pueblos_indigenas: Human rights of indigenous/tribal peoples; \
non-discrimination; cultural and territorial integrity; ILO C169 and UNDRIP obligations
- derechos_colectivos: Collective rights of ejidos, communities, or indigenous groups; \
group decision-making; collective resource management
- acceso_informacion_publica: Right to public information; environmental transparency; \
SEMARNAT registries; notification obligations for affected communities

Procedural:
- sanciones_responsabilidad: Administrative sanctions, fines, license revocation, \
inspection powers, environmental liability, corrective measures
- vias_impugnacion: Administrative appeals (recurso de revisión); annulment proceedings \
(juicio de nulidad); amparo; procedural remedies for affected parties
"""

_CLASSIFICATION_SYSTEM = f"""You are classifying chunks of Mexican federal regulation for a legal analysis tool focused on renewable energy projects on ejidal land.

Assign up to 3 topic codes (ordered by relevance). An empty list is valid for purely procedural or administrative text with no thematic content.

Return ONLY valid JSON in this exact format:
{{"topics": ["code1", "code2"], "reasoning": "brief explanation in English"}}

TAXONOMY:
{_TAXONOMY_BLOCK}
Valid codes: {_VALID_TOPIC_CODES}
"""

_RETRY_SUFFIX = (
    "\n\nYour previous response failed validation with error: {error}\n"
    "Return ONLY valid JSON. Each topic must be one of the valid codes listed above."
)


# ── Domain type ───────────────────────────────────────────────────────────────


@dataclass
class Chunk:
    """Parsed, chunked, classified, and embedded unit of regulation text.

    Idempotency key: (law_code, article_number, article_variant, article_section, chunk_index)

    article_variant: "" for base articles, "bis" / "bis_1" / "bis_2" etc. for
        BIS articles introduced by legislative reform.  BIS articles are complete
        standalone articles, NOT subdivisions of the base article.
    article_section: always "" — reserved for future fraction-level chunking
        (ADR-005 option A; not yet implemented).
    """

    law_code: str
    article_number: int
    article_variant: str  # "" | "bis" | "bis_1" | "bis_2" | …
    article_section: str  # always ""
    chunk_index: int
    article_label: str  # verbatim extracted label, e.g. "20 BIS 1"
    text: str
    topics: list[str] = field(default_factory=list)
    embedding: list[float] = field(default_factory=list)


# ── Pydantic model for classification output ──────────────────────────────────


class _ClassificationResult(BaseModel):
    topics: list[TopicCode] = Field(default_factory=list, max_length=3)
    reasoning: str


# ── Regex patterns ────────────────────────────────────────────────────────────

_TRANSITORIOS_RE = re.compile(r"(?m)^TRANSITORIOS\s*$")

_ARTICLE_RE = re.compile(
    r"^(ARTÍCULO|Artículo)[ \t]+"
    # Base number + optional intra-label separators use [ \t]+ (not \s+) so
    # the pattern never spans lines.  Handles:
    #   "10 3" → OCR artifact for article 103
    #   "20 BIS" / "20 BIS 1" / "17 TER"
    r"(\d+(?:[ \t]+\d+)?(?:[ \t]+(?:[Bb][Ii][Ss](?:[ \t]+\d+)?|[Tt][Ee][Rr]))?)"
    r"[o°]?\.?\s*[-–]?",
    re.MULTILINE,
)

# Roman-numeral fraction start lines (I.- II.- III: etc.)
_FRACTION_BOUNDARY_RE = re.compile(
    r"(?m)^[ \t]*(I{1,4}V?|VI{0,3}|IX|X{1,4}I{0,3})[ \t]*[.\-–)\:]"
)


# ── Phase 1: Parse ────────────────────────────────────────────────────────────


def _parse_article_variant(raw_label: str) -> tuple[int, str]:
    """Return (article_number, article_variant) from a raw label like '20 BIS 1'.

    Handles OCR-space artifacts (e.g. "10 3" extracted from "103") by
    concatenating consecutive digit tokens at the start.
    """
    parts = raw_label.strip().upper().split()
    article_number = int(parts[0])
    idx = 1

    # Merge OCR-split digit (e.g. parts = ["10", "3"] → 103)
    if idx < len(parts) and parts[idx].isdigit():
        article_number = int(parts[0] + parts[idx])
        idx += 1

    if idx >= len(parts):
        return article_number, ""

    keyword = parts[idx]
    if keyword == "BIS":
        idx += 1
        return (
            (article_number, f"bis_{parts[idx]}")
            if idx < len(parts)
            else (article_number, "bis")
        )
    if keyword == "TER":
        return article_number, "ter"

    return article_number, ""


def parse_articles(
    law_code: str, text: str
) -> list[tuple[str, int, str, str]]:
    """Return list of (article_label, article_number, article_variant, article_text).

    Truncates at the first bare TRANSITORIOS line to exclude reform-decree
    appendices that use their own article numbering.
    """
    trans = _TRANSITORIOS_RE.search(text)
    if trans:
        log.debug("%s: truncating at TRANSITORIOS (line ~%d)", law_code, text[: trans.start()].count("\n") + 1)
        text = text[: trans.start()]

    matches = list(_ARTICLE_RE.finditer(text))
    if not matches:
        log.warning("%s: no articles found", law_code)
        return []

    articles: list[tuple[str, int, str, str]] = []
    for i, m in enumerate(matches):
        raw_label = m.group(2).strip()
        article_number, article_variant = _parse_article_variant(raw_label)
        body_end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        article_text = (m.group(0) + text[m.end() : body_end]).strip()
        articles.append((raw_label, article_number, article_variant, article_text))

    return articles


# ── Phase 2: Chunk ────────────────────────────────────────────────────────────


def _estimate_tokens(text: str) -> int:
    return len(text) // 4


def _split_at_fractions(text: str) -> list[str]:
    """Split text at Roman-numeral fraction boundaries."""
    boundaries = [m.start() for m in _FRACTION_BOUNDARY_RE.finditer(text)]
    if not boundaries:
        return [text]
    segments: list[str] = []
    prev = 0
    for b in boundaries:
        if b > prev:
            segments.append(text[prev:b])
        prev = b
    segments.append(text[prev:])
    return [s for s in segments if s.strip()]


def chunk_article(
    law_code: str,
    article_label: str,
    article_number: int,
    article_variant: str,
    text: str,
) -> list[Chunk]:
    """Return one or more Chunks for a single article."""
    base = dict(
        law_code=law_code,
        article_number=article_number,
        article_variant=article_variant,
        article_section="",
        article_label=article_label,
    )

    if _estimate_tokens(text) <= TOKEN_THRESHOLD:
        return [Chunk(**base, chunk_index=0, text=text)]

    segments = _split_at_fractions(text)
    chunks: list[Chunk] = []
    current_parts: list[str] = []
    current_tokens = 0

    for seg in segments:
        seg_tokens = _estimate_tokens(seg)
        if current_parts and current_tokens + seg_tokens > TOKEN_THRESHOLD:
            chunks.append(
                Chunk(**base, chunk_index=len(chunks), text="".join(current_parts).strip())
            )
            current_parts = [seg]
            current_tokens = seg_tokens
        else:
            current_parts.append(seg)
            current_tokens += seg_tokens

    if current_parts:
        chunks.append(
            Chunk(**base, chunk_index=len(chunks), text="".join(current_parts).strip())
        )

    # Fallback: unsplittable article that exceeds threshold — keep as single chunk
    return chunks if chunks else [Chunk(**base, chunk_index=0, text=text)]


# ── Phase 3: Classify ─────────────────────────────────────────────────────────


def _call_gemini(client: genai.Client, user_message: str) -> str:
    """Call Gemini with exponential backoff retry on transient failures."""
    for attempt in range(_MAX_CLASSIFY_RETRIES):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash-lite",
                contents=[{"role": "user", "parts": [{"text": user_message}]}],
                config=genai.types.GenerateContentConfig(
                    system_instruction=_CLASSIFICATION_SYSTEM,
                    response_mime_type="application/json",
                    temperature=0.0,
                    thinking_config=genai.types.ThinkingConfig(thinking_budget=0),
                    # timeout in milliseconds (HttpOptions.timeout unit per google-genai SDK)
                    http_options=genai.types.HttpOptions(timeout=30_000),
                ),
            )
            return response.text
        except Exception as exc:
            if attempt == _MAX_CLASSIFY_RETRIES - 1:
                raise
            wait = 2**attempt  # 1s, 2s, 4s
            log.warning(
                "Gemini call failed (attempt %d/%d), retrying in %ds: %s",
                attempt + 1,
                _MAX_CLASSIFY_RETRIES,
                wait,
                exc,
            )
            time.sleep(wait)
    raise AssertionError("unreachable")


def classify_chunk(
    client: genai.Client,
    chunk: Chunk,
    audit_file,
) -> list[str]:
    """Classify a chunk; retry once with corrective prompt on validation failure."""
    prompt = f"Classify this regulation chunk:\n\n{chunk.text}"
    raw = _call_gemini(client, prompt)

    try:
        result = _ClassificationResult.model_validate_json(raw)
    except (ValidationError, ValueError) as first_err:
        corrective = prompt + _RETRY_SUFFIX.format(error=str(first_err))
        raw = _call_gemini(client, corrective)
        try:
            result = _ClassificationResult.model_validate_json(raw)
        except (ValidationError, ValueError):
            log.error(
                "Classification failed twice for %s art.%s%s chunk%d — topics set to []",
                chunk.law_code,
                chunk.article_number,
                f"/{chunk.article_variant}" if chunk.article_variant else "",
                chunk.chunk_index,
            )
            result = _ClassificationResult(topics=[], reasoning="validation failed twice")

    audit_file.write(
        json.dumps(
            {
                "law_code": chunk.law_code,
                "article_label": chunk.article_label,
                "chunk_index": chunk.chunk_index,
                "topics": list(result.topics),
                "reasoning": result.reasoning,
            },
            ensure_ascii=False,
        )
        + "\n"
    )
    audit_file.flush()
    return list(result.topics)


# ── Phase 4: Embed ────────────────────────────────────────────────────────────


def embed_chunks(client: genai.Client, chunks: list[Chunk]) -> None:
    """Embed chunks in-place in batches of up to EMBED_BATCH_SIZE."""
    for start in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[start : start + EMBED_BATCH_SIZE]
        response = client.models.embed_content(
            model="text-embedding-004",
            contents=[c.text for c in batch],
        )
        for chunk, emb in zip(batch, response.embeddings):
            chunk.embedding = emb.values
        log.debug("embed API call: %d texts", len(batch))


# ── Phase 5: Upsert ───────────────────────────────────────────────────────────


def ensure_unique_index(collection: pymongo.collection.Collection) -> None:
    collection.create_index(
        [
            ("law_code", 1),
            ("article_number", 1),
            ("article_variant", 1),
            ("article_section", 1),
            ("chunk_index", 1),
        ],
        unique=True,
        name="regulation_chunk_unique_key",
    )


def upsert_chunk(
    collection: pymongo.collection.Collection, chunk: Chunk
) -> None:
    key = {
        "law_code": chunk.law_code,
        "article_number": chunk.article_number,
        "article_variant": chunk.article_variant,
        "article_section": chunk.article_section,
        "chunk_index": chunk.chunk_index,
    }
    collection.update_one(
        key,
        {
            "$set": {
                **key,
                "article_label": chunk.article_label,
                "text": chunk.text,
                "topics": chunk.topics,
                "embedding": chunk.embedding,
            }
        },
        upsert=True,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────


def _fmt_elapsed(seconds: float) -> str:
    m, s = divmod(int(seconds), 60)
    return f"{m}m {s:02d}s" if m else f"{s}s"


# ── Main ──────────────────────────────────────────────────────────────────────


def main() -> None:
    mongodb_uri = os.environ.get("MONGODB_URI")
    mongodb_db = os.environ.get("MONGODB_DB", "tierra_clara")

    if not mongodb_uri:
        sys.exit("Error: MONGODB_URI not set")

    # Client auto-configures from environment — no api_key needed:
    #   Vertex AI: GOOGLE_GENAI_USE_VERTEXAI=TRUE + GOOGLE_CLOUD_PROJECT + GOOGLE_APPLICATION_CREDENTIALS
    #   AI Studio fallback: GOOGLE_API_KEY
    genai_client = genai.Client()
    # tlsCAFile=certifi.where() required on macOS (Python.org 3.11 lacks system CA store)
    mongo_client = pymongo.MongoClient(mongodb_uri, tlsCAFile=certifi.where())
    collection: pymongo.collection.Collection = mongo_client[mongodb_db]["regulation_corpus"]

    log.info("Ensuring unique index on regulation_corpus")
    ensure_unique_index(collection)

    # ── Phase 1 + 2: Parse and chunk all laws ─────────────────────────────────
    all_chunks: list[Chunk] = []
    for law_code, filename in LAW_FILES.items():
        txt_path = TXT_DIR / filename
        if not txt_path.exists():
            log.warning("Missing file: %s — skipping", txt_path)
            continue
        text = txt_path.read_text(encoding="utf-8")
        articles = parse_articles(law_code, text)
        law_chunks: list[Chunk] = []
        for label, number, variant, article_text in articles:
            law_chunks.extend(chunk_article(law_code, label, number, variant, article_text))
        log.info("%s: %d articles → %d chunks", law_code, len(articles), len(law_chunks))
        all_chunks.extend(law_chunks)

    total = len(all_chunks)
    log.info("Total: %d chunks across %d laws", total, len(LAW_FILES))

    # ── Phases 3–5: classify → embed → upsert, one mini-batch at a time ───────
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    audit_path = AUDIT_DIR / "regulation_classification.jsonl"
    log.info("Starting classify/embed/upsert — audit log: %s", audit_path)

    t0 = time.monotonic()
    processed = 0

    with audit_path.open("a", encoding="utf-8") as audit_file:
        for batch_start in range(0, total, LOG_INTERVAL):
            batch = all_chunks[batch_start : batch_start + LOG_INTERVAL]

            for chunk in batch:
                chunk.topics = classify_chunk(genai_client, chunk, audit_file)

            embed_chunks(genai_client, batch)

            for chunk in batch:
                upsert_chunk(collection, chunk)

            processed += len(batch)
            elapsed = time.monotonic() - t0
            law = batch[-1].law_code
            print(
                f"[chunk {processed}/{total}] {law} — "
                f"classified, embedded, upserted (elapsed {_fmt_elapsed(elapsed)})",
                flush=True,
            )

    elapsed = time.monotonic() - t0
    print(
        f"Seed complete: {total} chunks upserted across {len(LAW_FILES)} laws "
        f"(total time: {_fmt_elapsed(elapsed)})",
        flush=True,
    )
    mongo_client.close()


if __name__ == "__main__":
    main()
