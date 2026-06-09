import json
import logging
import re
from pathlib import Path

from google.adk.agents import LlmAgent
from pydantic import ValidationError

from tierra_clara.domain.ports.embedding import EmbeddingPort
from tierra_clara.domain.ports.regulation import RegulationSearchPort
from tierra_clara.domain.schemas import SiteAnalysis
from tierra_clara.prompts.site_analyzer import SITE_ANALYZER_INSTRUCTION
from tierra_clara.tools.regulation import make_search_regulation_tool

log = logging.getLogger(__name__)

_OUTPUT_RE = re.compile(r"<output_json>(.*?)</output_json>", re.DOTALL)


def extract_site_analysis(agent_response: str) -> SiteAnalysis | None:
    """Extract and validate the structured output from a site_analyzer response.

    Returns None if the tag is missing, JSON is malformed, the agent reported
    an error, or the payload fails Pydantic validation. Caller is responsible
    for the corrective retry.
    """
    match = _OUTPUT_RE.search(agent_response)
    if not match:
        log.warning("site_analyzer: no <output_json> tag in response")
        return None
    raw = match.group(1).strip()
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
        # ADK 2.1.0 has no max_iterations on LlmAgent.
        # The 8-call budget is enforced via the system prompt instruction.
    )
