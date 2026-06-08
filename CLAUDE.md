# Tierra Clara — Project Context for Claude Code

You are helping build **Tierra Clara**, an AI agent submitted to the
Google Cloud Rapid Agent Hackathon 2026 (deadline June 11, 2026).

## What it is

An agent that helps technical advisors (NGO lawyers, academics,
journalists) evaluate renewable energy project proposals brought to
rural communities in the Yucatán Peninsula, Mexico. It analyzes proposal
PDFs against environmental constraints, similar past projects, and
applicable regulation, then produces a plain-language briefing the
advisor can take to a community assembly.

The primary user is the technical advisor accompanying communities, not
the community itself. The agent democratizes access to analysis, not
the use of the tool.

## Architecture

**Read `docs/architecture.md` for the full ADRs.** Five key decisions
are committed:

- ADR-001: Multi-agent orchestration (`comparator_agent` + parallel
  `site_analyzer_agent` sub-agents)
- ADR-002: Always-compare product philosophy (default aggressive,
  override by natural language)
- ADR-003: Heterogeneous tool implementation (Python functions for
  simple APIs, MongoDB MCP toolset for complex queries)
- ADR-004: Minimal curated regulatory corpus (5 federal Mexican laws)
- ADR-005: MongoDB collections, schemas, and Vector Search strategy
  (three collections, Gemini text-embedding-004, cosine similarity)

## Tech stack

- **Agent framework:** Google ADK 2.x (Python)
- **LLM:** Gemini 2.5 Flash (default), Gemini for embeddings
  (text-embedding-004)
- **Database:** MongoDB Atlas with Vector Search (M0 free tier)
- **MongoDB access:** official MongoDB MCP server via ADK's MCPToolset
- **External APIs:** NASA POWER (solar resource), OpenStreetMap
  Overpass (environmental data)
- **Frontend (week 3):** Next.js + Tailwind + shadcn/ui (TBD)
- **Deploy target:** Cloud Run

## Coding conventions

### Architecture style

**Ports & adapters (hexagonal architecture, light version).** External
dependencies (NASA POWER, OSM, MongoDB, Gemini) are accessed through
`Protocol`-based ports defined in `domain/ports/`, with concrete
implementations in `infrastructure/`. Tools in `tools/` depend on ports,
not implementations. Dependency injection is manual in `agent.py`.

### Folder structure

```
tierra_clara/
├── tierra_clara/
│   ├── domain/
│   │   ├── models.py             # frozen dataclasses, pure domain
│   │   └── ports/                # Protocol classes for external deps
│   ├── infrastructure/           # concrete implementations of ports
│   ├── tools/                    # ADK tool functions (factories)
│   ├── agents/
│   │   ├── comparator.py
│   │   └── site_analyzer.py
│   ├── prompts/                  # long instruction strings
│   ├── agent.py                  # root_agent + dependency wiring
│   └── __init__.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── evals/
├── docs/
│   └── architecture.md           # ADRs
├── scripts/                      # ingestion, seeding
└── README.md
```

### Naming and language

- **Code in English** (variables, functions, classes, comments,
  docstrings, log messages, controlled vocabularies in schemas).
- **Domain content in Spanish** (project names, descriptions, legal
  text — preserved verbatim as it comes from sources).
- **User-facing output in Spanish** (the agent talks to a
  Spanish-speaking user). Prompts to Gemini may be in English but must
  instruct Spanish output.

### Python style

- Python 3.11+
- Type hints everywhere
- Pydantic for structured I/O validation (especially Gemini outputs)
- `frozen=True` dataclasses for domain models
- `async`/`await` end-to-end (ADK is async, MongoDB driver is async)
- `httpx.AsyncClient` for HTTP, never `requests`

### Testing

- Unit tests for `domain/` and parsers in `infrastructure/`.
- Integration tests for external services (one happy path each).
- Evals (ADK eval framework) for agent behavior: 3–5 representative
  cases covering single-site, multi-site, edge case (no data), and
  comparison-with-analogs scenarios.
- **No** coverage targets. **No** snapshot tests of agent output.
- Test folder lives outside the main package.

## What NOT to do

- Do NOT introduce frameworks for dependency injection. Manual wiring
  in `agent.py` is the convention.
- Do NOT add abstract base classes when a `Protocol` works.
- Do NOT use `requests` (sync). Use `httpx.AsyncClient`.
- Do NOT hardcode credentials. Everything sensitive goes through
  `os.environ` and `.env` (which is gitignored).
- Do NOT recycle code from previous projects (hackathon rule: project
  must be created during the Contest Period).
- Do NOT use OpenAI, Anthropic, or any non-Google LLM/embedding APIs
  (hackathon rule: don't use competing services with the partner).
- Do NOT use Mapbox for the frontend (competes with Google Maps).
  Prefer Leaflet with OSM tiles, or Google Maps JS API.
- Do NOT introduce Google Earth Engine or BigQuery (per project
  out-of-scope).
- Do NOT add `<form>` HTML tags or browser storage APIs in any frontend
  artifacts (use React state).

## Open decisions (not yet committed)

- PDF processing strategy for developer proposals (Gemini multimodal
  direct vs. preprocessing pipeline)
- Frontend → backend integration details
- Animation library for frontend (GSAP vs. Framer Motion, scope:
  3–4 flow moments)
- SCJN jurisprudence layer (deferred to post-MVP)

## Working style

- This project belongs to Adjany. She is a software engineer (Infosys
  intern, ex-banking, ex-civic tech) with Python/ADK background. She
  values clean architecture, honest trade-offs, and avoiding
  over-engineering.
- Prefer minimal, focused changes. Don't refactor unrelated code.
- When uncertain about an architectural decision not covered in
  `docs/architecture.md`, ask before deciding. New decisions should be
  documented as a new ADR.
- Spanish for conversation is welcome; English for code.

## Regulation corpus pipeline

The regulatory corpus (`regulation_corpus` collection) is built by two
separate scripts that run once each. Both live in `scripts/`. They are
operational, not part of the agent runtime.

### Step 1: `scripts/extract_laws.py`

Converts source PDFs to clean text files.

- Reads: `data/raw_laws/pdf/{law_code}.pdf` (5 files, native PDFs)
- Library: `pypdf` (or `pdfplumber` if needed for layout)
- Cleans: page headers, footers, page numbers, repeated boilerplate
- Writes: `data/raw_laws/txt/{law_code}.txt` (one per law)

The five `law_code` values are:
`convenio_169_oit`, `ley_agraria`, `ley_industria_electrica`,
`reglamento_ley_industria_electrica`, `lgeepa`.

This is an explicit, versioned step. The seed script never reads PDFs
directly; it consumes `.txt` files only.

### Step 2: `scripts/seed_regulation.py`

Parses laws into articles, chunks, classifies, embeds, and loads to
MongoDB.

**Parsing:** detect article boundaries with regex on patterns like
`Artículo N.-` or `Artículo N bis.-`. Capture each article's full text
(including its fractions) as a single unit. Do NOT split fractions into
separate documents. Optionally extract `title` if the article has one.

**Chunking:** minimum unit is the full article.

- Token estimation: `len(text) // 4` (approximation for Spanish).
- Threshold: 400 tokens.
- If article fits within 400 tokens: one chunk, `chunk_index=0`.
- If exceeds: split respecting fraction boundaries (between I/II/III),
  never mid-paragraph. No overlap between chunks. Increment
  `chunk_index` starting at 0.

**Topic classification:** per chunk, one call to `gemini-2.5-flash-lite`.

- System prompt includes the full taxonomy verbatim (20 topics with
  descriptions, listed below).
- Output structure: `{"topics": [...], "reasoning": "..."}`.
- Validation: Pydantic with `Literal` type for topic codes.
- Up to 3 topics per chunk, ordered by relevance.
- Empty list is allowed (procedural text without thematic content).
- `reasoning` is logged to a local audit file
  (`data/audit/regulation_classification.jsonl`) for human review.
  NOT persisted to MongoDB.
- On Pydantic validation failure: retry once with a corrective prompt.
  On second failure: log and skip.

**Embedding:** per chunk, one call to `text-embedding-004`.

- Input: the chunk's `text` field verbatim (not the title or law name).
- Output: 768-dimensional vector, stored in `embedding` field.

**Loading:** upsert to MongoDB by composite key
`(law_code, article_number, article_section, chunk_index)` for
idempotency. Re-running the script should not create duplicates.

### Actual article counts per law (validated 2026-06-07)

| Law code | Articles | Notes |
|---|---|---|
| `convenio_169_oit` | 40 | DOF publication ends at art. 40; original ILO arts. 41–44 (entry into force, denunciation, revision) not in Mexican publication. Article header format: `Artículo 1` (no dash, no ordinal). |
| `ley_agraria` | 201 | Includes one `Artículo 20 Bis`. |
| `ley_industria_electrica` | 169 | One transitional written as "ARTÍCULO PRIMERO" (in letters, not numbered) is intentionally excluded by the parser. |
| `reglamento_ley_industria_electrica` | 134 | Plus transitorios. |
| `lgeepa` | 270 | 204 base articles + 64 BIS/BIS-1/BIS-2 + 2 TER. Requires truncation at first `TRANSITORIOS` line to avoid 15 reform decrees polluting the count. |

**Total chunks expected from seed:** ~955 (validated by dry-run on 2026-06-07).

**Article header parsing supports:** `Artículo N`, `Artículo N Bis`, `Artículo N Bis K`, `Artículo N Ter`, in both uppercase (`ARTÍCULO`) and capitalized (`Artículo`) forms. Case-insensitive for the BIS/TER modifier.

**Whitespace rule:** the parser uses `[ \t]+` (not `\s+`) to avoid newline matches that would erroneously merge consecutive articles in laws with terse formatting like Convenio 169 OIT.

### Topic taxonomy (locked)

The 20-topic controlled vocabulary used for classification:

```python
REGULATION_TOPICS = [
    # Consultation and participation
    "consulta_previa_indigena",
    "asamblea_ejidal",
    "participacion_comunitaria",
    # Land tenure and use
    "tierras_ejidales",
    "arriendo_uso_tierras",
    "propiedad_colectiva",
    # Permits and authorization
    "permisos_cre",
    "manifestacion_impacto_ambiental",
    "cambio_uso_suelo",
    # Environmental substantive
    "areas_naturales_protegidas",
    "biodiversidad",
    "agua",
    # Energy
    "generacion_electrica",
    "interconexion_red",
    "energias_renovables",
    # Rights
    "derechos_humanos_pueblos_indigenas",
    "derechos_colectivos",
    "acceso_informacion_publica",
    # Procedural
    "sanciones_responsabilidad",
    "vias_impugnacion",
]
```

Each topic has a human-readable description that goes into the
classification prompt. The taxonomy is locked for the hackathon;
expanding it later requires re-classifying the entire corpus.

## Projects registry pipeline

The analogous projects collection is seeded from GeoComunes 2019
(37 projects in the Yucatán Peninsula). Curation is hybrid:

- **7 emblematic projects**: enriched with curated `description` and
  `key_factors` based on public reports from CEMDA, Articulación
  Yucatán, and press coverage. Selected for their relevance to the
  agent's analogical reasoning.
- **30 remaining projects**: structured data from GeoComunes only.
  No `description` or `key_factors` beyond what the dataset provides.

This is documented in the README as deliberate scope, with progressive
enrichment listed as roadmap.

The seed script (`scripts/seed_projects.py`) is pending design — to be
implemented after `seed_regulation.py`.

## Current status

**Spike validated:** ADK 2.1.0 + MongoDB MCP + Atlas integration working end-to-end via stdio.

**Infrastructure migration (2026-06-07):** Migrated from Google AI Studio API keys (free tier) to Vertex AI with service account authentication. Service account `tierra-clara@tierra-clara-498611.iam.gserviceaccount.com` has roles `AI Platform Developer` + `Vertex AI User`. Project `tierra-clara-498611` linked to hackathon billing account ($1,743 credits). Environment uses `GOOGLE_GENAI_USE_VERTEXAI=TRUE` + `GOOGLE_APPLICATION_CREDENTIALS` pointing to local JSON.

**Regulation pipeline complete:**

- `scripts/extract_laws.py` — 5 source PDFs converted to clean UTF-8 text in `data/raw_laws/txt/` (34K–408K chars each).
- `scripts/seed_regulation.py` — 955 chunks upserted to `regulation_corpus` in 23m24s (total time on third run). Articles parsed with regex supporting BIS/TER variants, truncation at TRANSITORIOS applied to all five laws, chunking with 400-token threshold respecting fraction boundaries. Each chunk classified with `gemini-2.5-flash-lite` (≤3 topics from controlled taxonomy of 20) and embedded with `text-embedding-004` (768 dims). Idempotent upserts via compound unique index on `(law_code, article_number, article_variant, article_section, chunk_index)`.
- Atlas Vector Search index `regulation_vector_index` active over `embedding` field with filter paths on `law_code`, `jurisdiction`, `topics`.

**Article counts validated (2026-06-07):**

| Law code | Articles |
|---|---|
| `convenio_169_oit` | 40 |
| `ley_agraria` | 201 |
| `ley_industria_electrica` | 169 |
| `reglamento_ley_industria_electrica` | 134 |
| `lgeepa` | 270 (204 base + 64 BIS + 2 TER) |
| **Total chunks in corpus** | **955** |

**Regulation tool validated (2026-06-07):**

- `tools/regulation.py` — `search_regulation(query, max_results=5)` exposes Vector Search to the agent. Returns `list[dict]` with `citation_id` (`{law_code}:{article_number}:{article_variant}`), `law_name`, `article_label`, `law_code`, `text`, `topics`, `relevance`. Audit log appended to `data/audit/regulation_queries.jsonl` per query.
- Smoke test (5 domain-representative queries) produced top-result cosine similarity in the **0.84–0.89 range**, with all retrieved articles topically correct. No off-topic results in any of the 5 queries.

**Site analyzer validated (2026-06-07):**

- `agents/site_analyzer.py` — `LlmAgent` with `search_regulation` as sole tool (v1). System prompt instructs 5 search angles, evidence-based reasoning, verbatim `citation_id` usage, structured JSON output inside `<output_json>...</output_json>` tags.
- Output schema (`domain/schemas.py`): `SiteAnalysis` with `summary`, `applicable_articles` (each with `citation_id`, `law_name`, `article_label`, `relevance_to_site`), `red_flags`, `community_rights`, `required_procedures`, `data_gaps`, `queries_made`.
- Smoke test with synthetic site (Parque Solar San Francisco de Campeche, Hopelchén): 5 queries executed, 23 articles cited (no hallucinations), 7 red flags, 7 community rights, 4 data gaps, JSON validated by Pydantic without retry. Total time 53.6s.
- Robustness pattern: JSON wrapped in `<output_json>...</output_json>` XML-style tags (more reliable than markdown code blocks). On Pydantic validation failure, one corrective retry permitted.

**Comparator step 1 validated (2026-06-07):**

- `agents/comparator.py` — `run_comparison(site_inputs)` is a pure async function (not an `LlmAgent`) that fans out N `site_analyzer` invocations via `asyncio.gather` with `return_exceptions=True`. Each sub-analyzer runs in its own ADK session for isolation.
- Defensive constraints: `MAX_SITES_PER_COMPARISON = 5`, validates `1 <= len(site_inputs) <= 5`. Failed sub-analyses go to `failed_sites` without aborting successful ones.
- Output (`domain/schemas.py`): `ComparisonResult` with `analyses`, `failed_sites`, `metadata` (`comparison_id`, `num_sites_requested`, `num_sites_succeeded`, `total_elapsed_seconds`). Four optional fields reserved for step 2: `comparative_summary`, `cross_cutting_risks`, `relative_ranking`, `recommendations_to_user`.
- Smoke test with 2 contrasting sites (San Francisco de Campeche problematic vs Yokdzonot well-managed): both succeeded, total elapsed 43.1s (vs ~107s if serial, **2.47x parallel speedup**). Contrast was rich (8 red flags vs 2). Audit log appended to `data/audit/comparisons.jsonl`.

**Next milestone:** Comparator step 2 — comparative reasoning over the N produced `SiteAnalysis` objects. Single additional Gemini call (not an ADK agent) fills the four reserved fields. Requires prompt file `prompts/comparator.py`.

**Atlas Vector Search index created:**

- Database: `tierra_clara`
- Collection: `regulation_corpus`
- Index name: `regulation_vector_index`
- Type: Vector Search, "Bring your own embeddings"
- Configuration: 768 dimensions, cosine similarity, filter fields on
  `law_code`, `jurisdiction`, and `topics`.
- Status: Ready.

Index name is referenced from `tools/regulation.py` when executing
`$vectorSearch` aggregation. Two more indexes pending creation
(`analogous_projects_vector_index`, `analyses_vector_index`).

**Analogous projects pipeline complete (2026-06-08):**

- `data/raw_projects/geocomunes.csv` — 38 projects from GeoComunes 2019 (20 wind + 18 solar). Manual transcription with structured columns: `source_id, name, empresa, state, capacity_mw, area_hectares, land_use_change_hectares, ejidal_land_hectares, subasta_electrica, permiso_mia, permiso_cre, project_type, regulatory_status, municipality, latitude, longitude`. Vocabulary normalization applied at transcription time (regulatory_status mapped from PDF color coding).
- `data/curated/emblematic_projects.json` — 4 curated cases with rich `description` (3-5 sentences) and `key_factors` (6-8 strings): Ticul A (denuncia CIDH), Yucatán Solar (suspendido por amparo), Dzilam Bravo (autoabastecimiento corporativo), Cansahcab (negado SEMARNAT). Sources cited: GeoComunes 2019, ONU Special Rapporteur 2018 (Tauli-Corpuz), expedientes TUA 34-1590/2018 and IV-171/2019.
- `scripts/seed_projects.py` — 38 projects upserted to `analogous_projects` collection in 17 seconds. Embeddings via `text-embedding-004` (768 dims, batches of 30). Idempotent upserts via compound unique index on `(source, source_id)`. Audit log in `data/audit/projects_seed.jsonl`.
- Atlas Vector Search index `analogous_projects_vector_index` active over `embedding` field with filter paths on `state`, `project_type`, `regulatory_status`.
- Schema decision: `is_emblematic` derived in the infrastructure layer (`bool(description) or len(key_factors) > 0`), not stored in MongoDB — semantically exact, no schema migration needed if future enrichments are added.

**Comparator step 2 validated (2026-06-08, end-of-day):**

- `agents/comparator.py` — `run_analysis(site_input)` orchestrates site_analyzer + analogous_projects search in parallel, then a single Gemini 2.5 Flash call produces comparative reasoning. Output is `AnalysisReport` with all components.
- First end-to-end test with synthetic Hopelchén site: 87.5s total, 21 articles cited (no hallucinations), 7 red flags, 5 analogous projects retrieved with relevances 0.88-0.91, 3 cross-cutting risks identified, 7 actionable recommendations citing specific articles and analogous projects, JSON validated by Pydantic on first try, `comparative_reasoning_succeeded: true`.
- Schema replaced: `ComparisonResult`, `FailedSiteInfo`, `ComparisonMetadata` removed; new schemas `AnalysisReport`, `RankedAnalog`, `AnalysisMetadata`, `ComparativeOutput`.
- Old `data/audit/comparisons.jsonl` replaced by `data/audit/comparator_runs.jsonl` with `analogous_query_used` for retrieval quality auditing.
- Citation pattern in `comparative_summary` and `recommendations_to_user`: `citation_id` verbatim in parentheses (e.g., `Cansahcab (geocomunes:gc_036)`), enables simple regex-based highlighting in frontend.
- Robustness pattern reused: `<output_json>...</output_json>` XML-style tags, Pydantic validation, one corrective retry on failure, fallback to `comparative_reasoning_succeeded=false` with empty fields if retry also fails.

**Root agent + FastAPI backend implemented (2026-06-09, late night session, not yet tested):**

- `agents/root_agent.py` — pure async functions: `transcribe_audio(audio_bytes)`, `extract_site_input(text)`, `build_site_input(extracted, text_input)`. No LlmAgent — flujo lineal y determinista.
- `prompts/extraction.py` — prompt for Gemini to extract structured `ExtractedSiteInfo` from free text, with `missing_fields` list when critical fields absent.
- `domain/schemas.py` — added `ExtractedSiteInfo` and `executive_summary: str` field to both `ComparativeOutput` and `AnalysisReport`.
- `app/main.py` — FastAPI app with lifespan-managed shared clients (genai, mongo, ports), two endpoints: `POST /api/transcribe` (multipart audio → transcription) and `POST /api/analyze` (text → AnalyzeResponse with status="incomplete" + missing_fields OR status="complete" + AnalysisReport). CORS habilitado, audit logging a `data/audit/root_agent_runs.jsonl`.
- Demo audio at `data/demo/demo_audio.mp3` (35s, validated against Gemini multimodal — perfect transcription).
- Dependencies added: fastapi, uvicorn[standard], python-multipart.

**Next milestone:** smoke test of root agent end-to-end pipeline (audio → transcription → extraction → analysis → report). Expected ~95s total. Frontend (HTML/Tailwind/JS) skeleton ready to wire to backend.