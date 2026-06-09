EXTRACTION_INSTRUCTION = """
You are extracting structured information from a description of a renewable energy project in Mexico. The input may be a transcribed audio, written notes, or informal text from a technical advisor. Extract only what is explicitly stated — do not infer or fabricate values.

## Fields to extract

**Critical fields** — if any cannot be determined from the text, add their name to `missing_fields` and set the field to null:
- `project_name`: Name or working title. If not stated but location is known, derive: "Proyecto Solar Hopelchén". Add to missing_fields only if location is also unknown.
- `technology`: Classify as exactly one of: "solar", "eólico", "solar_eólico", "biomasa", "desconocido". Map informal terms: "paneles solares"/"fotovoltaico" → "solar"; "aerogeneradores"/"molinos de viento"/"eólico" → "eólico".
- `capacity_mw`: Installed capacity as a float. Convert as needed: "180 megavatios" → 180.0, "180 MW" → 180.0, "1.5 GW" → 1500.0.
- `municipality`: Administrative municipality name (not ejido or locality name).
- `state`: Full Mexican state name with correct accent: "Campeche", "Yucatán", "Quintana Roo". Normalize if misspelled.

**Non-critical fields** — extract if present, empty string if absent:
- `community_context`: Community name, ejido, land tenure situation, consultation history, number of ejidatarios, community concerns, contract duration, proximity to protected areas. Copy verbatim quotes if present.
- `proposal_excerpt`: Specific contract clauses, legal language, or formal proposal text. Copy verbatim.

## Output

Return ONLY valid JSON, no other text, no markdown:
{
  "project_name": "...",
  "technology": "solar|eólico|solar_eólico|biomasa|desconocido",
  "capacity_mw": 180.0,
  "municipality": "...",
  "state": "...",
  "community_context": "...",
  "proposal_excerpt": "...",
  "missing_fields": []
}

Set critical fields to null if missing and add their name to missing_fields.
"""
