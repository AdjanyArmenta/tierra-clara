# Tierra Clara — Architecture Decision Records

This document tracks the key architectural decisions made for Tierra Clara
during the Google Cloud Rapid Agent Hackathon (May–June 2026). Each ADR
captures the context, the decision, the alternatives considered, and the
trade-offs accepted. ADRs are immutable once written; if a decision is
revisited, a new ADR supersedes it.

---

## ADR-001: Multi-agent orchestration with parallel sub-agents

**Status:** Accepted
**Date:** 2026-05-31

### Context

Tierra Clara's core value proposition is multi-site comparison: a user
(typically a technical advisor accompanying a rural community) submits one
or more renewable-energy project sites, and the agent produces a
comparative analysis spanning four dimensions (solar resource,
environmental constraints, analogous past projects, applicable regulation).

A monolithic single-agent design would force each tool call to run
sequentially, scaling linearly with the number of sites analyzed. For a
3-site comparison this means roughly 12 sequential tool calls, which
degrades both demo experience and product usability.

### Decision

Use a multi-agent architecture built on Google ADK:

- **`comparator_agent`** (root orchestrator): receives the user request,
  fans out to N parallel sub-agents (one per site), and synthesizes the
  comparative reasoning across their outputs.
- **`site_analyzer_agent`** (sub-agent): analyzes a single site by
  invoking the four analysis tools.

Sub-agents are dispatched in parallel via ADK's parallel-agent
primitives.

### Alternatives considered

1. **Single agent with four tools.** Simpler but no parallelism;
   degraded UX for any multi-site comparison.
2. **Specialist agents per domain** (e.g., one regulation expert, one
   geospatial expert). Over-engineered for a 4-week prototype with four
   tools total.

### Consequences

- ✅ Parallel execution: comparing N sites takes roughly the same time as
  analyzing one.
- ✅ Architecture mirrors the product narrative ("the agent compares").
- ✅ Clear separation of concerns: orchestration vs. per-site analysis.
- ⚠️ Higher token consumption (each sub-agent runs its own reasoning
  loop). Acceptable for a prototype scale.
- ⚠️ Partial-failure handling required: if 1 of N sub-agents fails, the
  comparator must degrade gracefully rather than abort.

---

## ADR-002: Always-compare product philosophy

**Status:** Accepted
**Date:** 2026-05-31

### Context

A user may submit one site or many. The system must decide whether to ask
the user what kind of analysis they want, or to choose a sensible default.

The primary user persona (a technical advisor with limited time, working
on behalf of communities facing information asymmetry) benefits from
reduced cognitive load and immediate value. Asking "what kind of analysis
do you want?" reintroduces the friction the product is designed to
remove.

### Decision

The comparator always compares.

- If the user submits N ≥ 2 sites: compare them against each other.
- If the user submits 1 site: compare it against the most relevant
  analogous projects retrieved from the MongoDB Atlas knowledge base via
  Vector Search.
- The agent never returns an isolated single-site analysis as its default
  output. Comparison is the product.

Override is possible via natural language ("just analyze this site, don't
compare") — Gemini handles the interpretation. The agent does not ask
proactively.

### Alternatives considered

1. **Ask the user what they want.** Adds turns, adds friction, assumes
   the user knows the difference between analysis modes.
2. **Comparator as an opt-in feature.** Demotes the core value
   proposition to an optional add-on.

### Consequences

- ✅ MongoDB Vector Search is invoked on virtually every request: it is
  load-bearing, not decorative.
- ✅ Demo flow is uninterrupted: input → comparative output, no
  intermediate prompts.
- ⚠️ Edge case: if the database has too few analogous projects to draw a
  comparison for a single-site query, the agent must communicate that
  honestly rather than fabricate analogies.

---

## ADR-003: Heterogeneous tool implementation

**Status:** Accepted
**Date:** 2026-05-31

### Context

The site analyzer invokes four tools (solar resource, environmental
constraints, analogous projects, applicable regulation). Each tool
queries a different kind of data source with different access patterns.

A uniform implementation (e.g., everything as an MCP toolset, or
everything as plain Python functions) would be aesthetically consistent
but force inappropriate abstractions on at least some of the tools.

### Decision

Each tool uses the implementation best suited to its data source:

- **Solar resource:** Python function calling the NASA POWER REST API
  directly. The API is simple HTTP; MCP would be ceremony.
- **Environmental constraints:** Python function querying OpenStreetMap
  (Overpass API) for protected-area polygons. OSM (ODbL-licensed) is used
  in place of CONABIO shapefiles (CC BY-NC) to avoid licensing friction
  in the hackathon submission. CONABIO is documented as the preferred
  production source in the README.
- **Analogous projects:** uses the official MongoDB MCP Server toolset,
  invoked via ADK's `MCPToolset` over stdio. This is where MCP's value
  is highest: semantic-similarity queries against the curated project
  registry.
- **Applicable regulation:** Python function performing Atlas Vector
  Search on the curated legal corpus (see ADR-004).

### Alternatives considered

1. **All tools as Python functions.** Loses MongoDB MCP entirely, which
   weakens the MongoDB track narrative.
2. **All tools as MCP servers.** No official MCP servers exist for NASA
   POWER, OSM, or arbitrary legal corpora. Building them would be
   over-engineering with no product benefit.

### Consequences

- ✅ MongoDB Atlas is the central knowledge repository: two of the four
  tools (analogous projects and regulation) touch it. This makes the
  MongoDB track justification structural, not decorative.
- ✅ Each tool's implementation matches the nature of its source.
- ⚠️ Three implementation patterns coexist (HTTP client, MCP toolset,
  Vector Search). The README must document the rationale clearly so the
  heterogeneity reads as deliberate, not accidental.

---

## ADR-004: Minimal curated regulatory corpus

**Status:** Accepted
**Date:** 2026-05-31

### Context

The "applicable regulation" tool needs a corpus of legal texts to ground
the agent's reasoning. Mexican regulation relevant to renewable-energy
projects on ejidal land spans federal law, federal regulation, state
regulation, NOMs, international treaties, and SCJN jurisprudence. A
naive approach (ingest everything) is intractable in a four-week
timeline and degrades retrieval quality by introducing noise.

The agent's value depends on the quality of contrast it can draw between
a developer's proposal and the legal framework, not on the breadth of
the corpus.

### Decision

Curate a minimal initial corpus of five federal-level texts:

1. ILO Convention 169 (prior consultation of Indigenous peoples)
2. Ley Agraria (ejidal land and assembly governance)
3. Ley de la Industria Eléctrica (electric industry, permits, generation)
4. Ley General del Equilibrio Ecológico y la Protección al Ambiente
   (environmental impact assessment framework)
5. Reglamento de la Ley de la Industria Eléctrica (operational detail of
   permits and authorizations)

Each document is chunked by article (the natural unit of Mexican
legislation), embedded, and indexed in MongoDB Atlas Vector Search.

The agent's analysis combines (a) dynamic extraction of key terms from
the developer's proposal PDF using Gemini multimodal, with (b) semantic
retrieval against the curated corpus. The depth comes from the
contrast, not the corpus size.

### Alternatives considered

1. **Exhaustive corpus** (full DOF, all NOMs, state regulation). Weeks
   of curation work; degrades retrieval quality through noise.
2. **Single emblematic law as proof-of-concept.** Honest but too thin
   for credible demos.
3. **Include SCJN jurisprudence in MVP.** High value but requires a
   distinct data model (cases have factual context, not articles).
   Deferred to roadmap.

### Consequences

- ✅ Corpus is tractable to curate within the hackathon timeline.
- ✅ Agent's reasoning can be inspected and verified: the corpus fits in
  one's head.
- ✅ Roadmap is honest about scope: README documents the SCJN
  jurisprudence layer as the natural next extension, with a separate
  collection and data model.
- ⚠️ Topics outside the five documents (e.g., state-level rules
  specific to Yucatán or Campeche) will not be covered. The agent must
  surface this limitation rather than hallucinate coverage.

---


## ADR-005: MongoDB collection design and Vector Search strategy

**Status:** Accepted
**Date:** 2026-05-31

### Context

MongoDB Atlas is the central knowledge repository for Tierra Clara
(established in ADR-003). The system must store and retrieve three
distinct kinds of knowledge: a curated registry of analogous past
projects, a corpus of regulatory texts, and the accumulated analyses
produced by the agent itself. Each kind has different access patterns,
different lifecycle, and different relationships to the agent's
reasoning loop.

Naive choices (a single polymorphic collection, generic embeddings,
default indexes) would degrade retrieval quality and compromise the
MongoDB track narrative. The collection design and Vector Search
configuration are load-bearing decisions for both product quality and
hackathon evaluation.

### Decision

#### Collections (three, one per knowledge concept)

1. **`analogous_projects`** — curated registry of past renewable-energy
   projects in the Yucatán Peninsula, seeded from the GeoComunes 2019
   dataset (37 projects). Each document captures identity, geographic
   location (GeoJSON Point), project characteristics, regulatory status
   (controlled vocabulary: `approved` | `denied` | `in_process`),
   narrative description, curated key factors, and a vector embedding.

2. **`regulation_corpus`** — chunked regulatory texts from five federal
   sources (ADR-004). Each document represents one chunk, identified by
   `law_code` (controlled vocabulary), article and section numbers, and
   chunk index when articles exceed token limits. Topics are
   auto-classified at ingestion using Gemini against a curated
   taxonomy. Each chunk preserves the original Spanish text verbatim
   for verbatim citation to the user.

3. **`analyses`** — the agent's own outputs, persisted at the end of
   every analysis. Each document captures the structured input, the
   synthesized summary and key findings, full traceability of which
   analogous projects and regulation chunks were retrieved, tools
   invoked, model and agent versions, processing time, and a vector
   embedding. Designed for future Vector Search activation once
   sufficient cases accumulate (roadmap, not MVP).

#### Embedding model

Google's `text-embedding-004` (768 dimensions). Multilingual by default,
coherent with the all-Google stack, low-friction integration with the
existing API key. OpenAI embeddings explicitly avoided per hackathon
rules on competing services. Open-source local models avoided for
quality and operational reasons in a four-week timeline.

#### What gets embedded per collection

- **`analogous_projects`:** concatenated context string combining name,
  type, municipality, state, status (translated to Spanish),
  description, and key factors. This ensures structured fields enter
  the semantic space alongside narrative content.
- **`regulation_corpus`:** the verbatim article text. Law name
  intentionally excluded from the embedding to prevent artificial
  clustering of articles by source.
- **`analyses`:** concatenation of summary plus all findings strings,
  to capture both high-level synthesis and specific hallmarks.

#### Vector Search index configuration

Three independent Atlas Vector Search indexes, one per collection:

- **Index type:** `vectorSearch` (modern aggregation pipeline stage),
  not the deprecated `knnBeta`.
- **Similarity:** `cosine` (standard for normalized text embeddings).
- **Dimensions:** 768.
- **Filter fields per collection:**
  - `analogous_projects`: `regulatory_status`, `project_type`, `state`
  - `regulation_corpus`: `law_code`, `jurisdiction`, `topics`
  - `analyses`: `created_at`, `agent_version`

Filter fields are declared in the index definition so they can be used
inside `$vectorSearch` queries without post-filtering performance
penalties.

#### Default query parameters

Following MongoDB's recommendation of `numCandidates ≈ 10–20× limit`:

- `analogous_projects`: `limit=5`, `numCandidates=50`
- `regulation_corpus`: `limit=8`, `numCandidates=80`
- `analyses` (when activated): `limit=3`, `numCandidates=30`

The agent's prompts may override these defaults per query when context
warrants.

#### Embedding generation timing

- **Corpus and projects:** embeddings generated once at ingestion time
  via a one-shot script. Never regenerated at query time.
- **Analyses:** embedding generated synchronously at persistence time,
  as part of the comparator's write path.

#### Write path responsibilities

The `comparator_agent` is the sole writer to `analyses`. Sub-agents do
not write — they only produce their per-site analyses, which the
comparator synthesizes into the final document. This centralization
ensures that every persisted analysis is comparative and complete, not
fragmentary.

Gemini produces the semantic content (`summary`, `key_findings`) as
structured output validated against a Pydantic schema. Python code
injects structural and operational fields (`case_id`, `input`,
traceability arrays, embedding, timestamps, model and agent versions,
processing time). Gemini is the semantic brain; the code is the
structural skeleton.

### Alternatives considered

1. **Single polymorphic collection with a `type` discriminator.**
   Forces null-heavy documents, complicates Vector Search filtering by
   type, weakens the semantic homogeneity required for high-quality
   embeddings.
2. **Open-source embedding models (`sentence-transformers`).** Quality
   inferior on Spanish technical and legal text; introduces heavyweight
   dependencies and infrastructure overhead inappropriate for a
   four-week timeline.
3. **OpenAI embeddings (`text-embedding-3-small`).** Explicitly avoided
   per hackathon rule against competing services with the partner
   platform.
4. **Default `knnBeta` index type.** Deprecated; modern `$vectorSearch`
   stage is the correct primitive.
5. **Embedding generation at query time.** Catastrophic latency cost;
   embeddings must be precomputed and stored alongside documents.

### Consequences

- ✅ MongoDB Atlas is structurally central to the product: two of the
  four analysis tools (`analogous_projects` and `regulation`) execute
  Vector Search queries against this database. The MongoDB track
  justification is architectural, not decorative.
- ✅ Citations are precise and traceable: the agent can quote
  `"Artículo 6, fracción 1.a, Convenio 169 OIT"` because the schema
  preserves that granularity.
- ✅ The system is designed to accumulate knowledge: every analysis is
  persisted with traceability, embeddings, and version metadata,
  enabling cross-case pattern detection as the corpus grows.
- ✅ Bilingual data handling is consistent: schema fields and
  controlled vocabularies in English; domain content (names,
  descriptions, legal text) preserved in Spanish; embeddings
  multilingual.
- ⚠️ Three indexes to configure in Atlas at setup time. One-time cost,
  no ongoing maintenance burden.
- ⚠️ Two collections have empty Vector Search at the start of demos
  unless seeded. `analogous_projects` is seeded from GeoComunes 2019;
  `regulation_corpus` is seeded from the five-document ingestion
  pipeline; `analyses` may be pre-populated with demo cases.
- ⚠️ Embedding model coupling: switching LLM providers in the future
  would require regenerating all embeddings. Acceptable trade-off for
  hackathon timeline and all-Google narrative coherence.

## Open decisions (not yet committed)

These will be addressed in subsequent ADRs as the implementation
progresses:

- **PDF processing strategy** for developer proposals (Gemini multimodal
  vs. preprocessing pipeline).
- **Frontend → backend integration** (Next.js client, Cloud Run hosting,
  Vertex AI Agent Engine deployment), including animation strategy
  (GSAP vs. Framer Motion, scope limited to 3–4 flow moments).
- **SCJN jurisprudence layer** as a separate corpus with case-based
  data model (deferred from ADR-004, candidate for post-MVP).