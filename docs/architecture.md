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

## ADR-005a: Introducing `article_variant` for BIS/TER articles

**Status:** Accepted
**Date:** 2026-06-07
**Supersedes:** Partial revision of ADR-005 (regulation_corpus schema)

### Context

While implementing `seed_regulation.py`, validation against the real
corpus revealed that Mexican federal laws frequently include articles
labeled `BIS`, `BIS 1`, `BIS 2`, and `TER`. These are inserted by
subsequent legislative reforms between two existing articles (e.g.,
`Artículo 20 Bis` sits between `Artículo 20` and `Artículo 21`).

These are not subdivisions of the base article — they are independent,
complete articles. Treating them as fractions would be semantically
incorrect and would have prevented disambiguation in the upsert
composite key, since `Artículo 20` and `Artículo 20 Bis` share the
same `article_number`.

LGEEPA alone contains 64 BIS-family articles and 2 TER articles. Ley
Agraria contains one. Other corpora likely contain more.

### Decision

Introduce a new field `article_variant` in the `regulation_corpus`
schema and in the composite idempotency key.

**Field semantics:**

- `article_variant: ""` — base article (no BIS/TER suffix)
- `article_variant: "bis"` — `Artículo N Bis`
- `article_variant: "bis_1"` — `Artículo N Bis 1`
- `article_variant: "bis_2"` — `Artículo N Bis 2`
- `article_variant: "ter"` — `Artículo N Ter`
- Reserved for future: `"quater"`, `"quinquies"`, etc., if encountered.

**Updated composite idempotency key:**

```
(law_code, article_number, article_variant, article_section, chunk_index)
```

`article_section` retains its original semantics from ADR-005:
reserved for future fraction-level granularity (e.g., `"1.a"` for
article fractions). It remains `""` for all current documents.

### Alternatives considered

1. **Reuse `article_section` for both BIS and fractions.** Rejected:
   conflates two distinct concepts (independent articles vs.
   subdivisions of an article), introduces semantic ambiguity from day
   one, and forecloses future fraction-level granularity without a
   data migration.

2. **Encode the variant in `article_label` only (the verbatim string)
   and use just `article_number` in the key.** Rejected: causes
   composite key collisions between base and BIS articles sharing the
   same number.

3. **Use article_number with a string type to allow `"20bis"`.**
   Rejected: loses numeric ordering and filtering capabilities; makes
   article_number harder to use as a filter.

### Consequences

- ✅ Conceptual cleanliness: each field has a single meaning.
  `article_number` is a number, `article_variant` is the reform-added
  suffix, `article_section` is the (future) intra-article granularity.
- ✅ Citation precision preserved: the agent can cite "Artículo 20 Bis
  de la Ley Agraria" with full fidelity using `article_label` (verbatim
  string) for display, and the structured fields for filtering.
- ✅ Forward-compatible: TER, QUÁTER, and any future suffixes fit the
  same field without schema changes.
- ⚠️ `regulation_corpus` Vector Search index in Atlas does not declare
  `article_variant` as a filter field. This is intentional —
  `article_variant` is used in the idempotency key (a traditional
  query), not in vector search filtering. No change to the existing
  index is required.
- ⚠️ Existing documentation in CLAUDE.md showing the older composite
  key (without `article_variant`) is superseded by this ADR.

### Implementation note

A unique compound traditional index is created idempotently by the
seed script at startup over the full composite key. This both
accelerates upserts and prevents silent duplication if the seed script
has a bug.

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