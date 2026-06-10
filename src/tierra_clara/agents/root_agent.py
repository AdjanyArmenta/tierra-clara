import json
import logging
from datetime import datetime, timezone

import google.genai as genai
from google.genai import types
from pydantic import ValidationError

from tierra_clara.domain.schemas import ExtractedSiteInfo, SiteInput
from tierra_clara.prompts.extraction import EXTRACTION_INSTRUCTION

log = logging.getLogger(__name__)

# Fixed seed + temperature=0 to make extraction/transcription reproducible
# (la extracción alimenta TODO el pipeline; su variabilidad cascadea al ranking).
_SEED = 42

_OUTPUT_RE = __import__("re").compile(r"\{.*\}", __import__("re").DOTALL)

TRANSCRIPTION_PROMPT = (
    "Transcribe este audio en español verbatim. "
    "Si menciona números o cantidades específicas, transcríbelos como números (180, no 'ciento ochenta'). "
    "No agregues comentarios ni interpretaciones. "
    "Devuelve solo la transcripción."
)

_CRITICAL_FIELDS = ["project_name", "technology", "municipality", "state", "capacity_mw"]


# ── Transcription ─────────────────────────────────────────────────────────────


async def transcribe_audio(
    audio_bytes: bytes,
    genai_client: genai.Client,
    mime_type: str = "audio/mpeg",
) -> str:
    """Transcribe audio bytes to text using Gemini multimodal."""
    response = await genai_client.aio.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
            types.Part(text=TRANSCRIPTION_PROMPT),
        ],
        config=types.GenerateContentConfig(temperature=0, seed=_SEED),
    )
    text = (response.text or "").strip()
    log.info("transcribe_audio: %d bytes → %d chars", len(audio_bytes), len(text))
    return text


# ── Extraction ────────────────────────────────────────────────────────────────


def _parse_extraction_response(text: str) -> ExtractedSiteInfo | None:
    match = _OUTPUT_RE.search(text)
    if not match:
        log.warning("root_agent: no JSON object found in extraction response")
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        log.warning("root_agent: JSON parse error in extraction — %s", exc)
        return None
    try:
        return ExtractedSiteInfo.model_validate(data)
    except ValidationError as exc:
        log.warning("root_agent: Pydantic validation failed for extraction — %s", exc)
        return None


async def extract_site_input(
    text: str,
    genai_client: genai.Client,
) -> ExtractedSiteInfo:
    """Extract structured SiteInput fields from free-form text.

    Returns ExtractedSiteInfo with missing_fields populated for any critical
    fields not found in the text. On double parse failure, returns
    ExtractedSiteInfo(missing_fields=["error_parsing"]).
    """
    prompt = f"{EXTRACTION_INSTRUCTION.strip()}\n\n## Input text\n{text}"

    for attempt in range(2):
        response = await genai_client.aio.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0, seed=_SEED),
        )
        raw = response.text or ""
        result = _parse_extraction_response(raw)
        if result is not None:
            log.info(
                "root_agent: extraction succeeded (attempt %d), missing=%s",
                attempt + 1,
                result.missing_fields,
            )
            return result
        if attempt == 0:
            log.warning("root_agent: extraction attempt 1 failed — sending corrective prompt")
            prompt = (
                "El JSON producido no es válido o falta algún campo requerido.\n"
                f"Tu respuesta anterior fue:\n{raw}\n\n"
                "Responde SOLO con el JSON corregido (sin markdown, sin texto extra). "
                "Todos los campos deben estar presentes. "
                "Usa null para critical fields que no puedas determinar del texto original."
            )

    log.error("root_agent: extraction failed after 2 attempts")
    return ExtractedSiteInfo(missing_fields=["error_parsing"])


# ── SiteInput builder ─────────────────────────────────────────────────────────


def build_site_input(extracted: ExtractedSiteInfo) -> SiteInput:
    """Build SiteInput from a fully-populated ExtractedSiteInfo.

    Caller must verify extracted.missing_fields is empty before calling.
    """
    site_id = f"site_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    return SiteInput(
        site_id=site_id,
        project_name=extracted.project_name,  # type: ignore[arg-type]
        technology=extracted.technology,       # type: ignore[arg-type]
        capacity_mw=extracted.capacity_mw,    # type: ignore[arg-type]
        municipality=extracted.municipality,   # type: ignore[arg-type]
        state=extracted.state,                 # type: ignore[arg-type]
        community_context=extracted.community_context,
        proposal_excerpt=extracted.proposal_excerpt,
    )
