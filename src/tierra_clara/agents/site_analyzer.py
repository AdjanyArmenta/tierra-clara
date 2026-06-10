import json
import logging
import re
from pathlib import Path

from google.adk.agents import LlmAgent
from google.genai import types as genai_types
from pydantic import ValidationError

from tierra_clara.domain.ports.embedding import EmbeddingPort
from tierra_clara.domain.ports.regulation import RegulationSearchPort
from tierra_clara.domain.schemas import SiteAnalysis
from tierra_clara.prompts.site_analyzer import SITE_ANALYZER_INSTRUCTION
from tierra_clara.tools.regulation import make_search_regulation_tool

log = logging.getLogger(__name__)

_OUTPUT_RE = re.compile(r"<output_json>(.*?)</output_json>", re.DOTALL)


def _try_extract_json_fallback(text: str) -> dict | None:
    """Fallback: find the JSON object in text without relying on XML tags.

    Tries the substring starting at the last '{' first (catches responses where
    Gemini produces the JSON at the end without wrapping it in tags), then falls
    back to the greedy full-text match. Returns None if nothing parses.
    """
    candidates: list[str] = []
    last_brace = text.rfind("{")
    if last_brace != -1:
        candidates.append(text[last_brace:])
    greedy = re.search(r"\{.*\}", text, re.DOTALL)
    if greedy:
        candidates.append(greedy.group(0))
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def extract_site_analysis(agent_response: str) -> SiteAnalysis | None:
    """Extract and validate the structured output from a site_analyzer response.

    Primary path: parses the <output_json>...</output_json> block.
    Fallback path: if the tag is absent, tries to locate the JSON object
    directly in the response text (handles Gemini omitting the wrapper).

    Returns None only if no valid, Pydantic-conforming JSON is found anywhere
    in the response. Caller is responsible for the corrective retry.
    """
    match = _OUTPUT_RE.search(agent_response)
    if match:
        raw = match.group(1).strip()
    else:
        log.warning("site_analyzer: no <output_json> tag — attempting direct JSON extraction")
        data = _try_extract_json_fallback(agent_response)
        if data is None:
            log.warning("site_analyzer: no JSON object found in response (len=%d)", len(agent_response))
            return None
        if "error" in data:
            log.warning("site_analyzer: agent reported error — %s", data["error"])
            return None
        try:
            return SiteAnalysis.model_validate(data)
        except ValidationError as exc:
            log.warning("site_analyzer: fallback Pydantic validation failed — %s", exc)
            return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        log.warning("site_analyzer: JSON parse error — %s", exc)
        return None
    if "error" in data:
        log.warning("site_analyzer: agent reported error — %s", data["error"])
        return None
    try:
        return SiteAnalysis.model_validate(data)
    except ValidationError as exc:
        log.warning("site_analyzer: Pydantic validation failed — %s", exc)
        return None


def make_site_analyzer_agent(
    embedding_port: EmbeddingPort,
    regulation_port: RegulationSearchPort,
    audit_path: Path,
) -> LlmAgent:
    search_regulation = make_search_regulation_tool(
        embedding_port=embedding_port,
        regulation_port=regulation_port,
        audit_path=audit_path,
    )
    return LlmAgent(
        name="site_analyzer",
        model="gemini-2.5-flash",
        instruction=SITE_ANALYZER_INSTRUCTION,
        tools=[search_regulation],
        # temperature=0 + seed fijo reducen el no-determinismo de salida.
        # The 8-call budget is enforced via the system prompt instruction.
        generate_content_config=genai_types.GenerateContentConfig(temperature=0, seed=42),
    )
