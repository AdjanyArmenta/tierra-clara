# Tierra Clara

**An AI agent that helps technical advisors (NGO lawyers, academics, journalists) evaluate renewable-energy project proposals brought to rural communities in the Yucatán Peninsula, Mexico.**

It analyzes a proposal against the applicable federal regulation and against similar past projects, then produces a plain-language briefing the advisor can take to a community assembly. The user is the advisor accompanying the community — the tool democratizes access to analysis, not the use of the technology itself.

> Built for the **Google Cloud Rapid Agent Hackathon 2026**.

## Required hackathon stack

All three mandatory components are imported and invoked at runtime:

- **Gemini** — `gemini-2.5-flash` for extraction, analysis and comparative reasoning; `text-embedding-004` for vector-search embeddings. Served through Vertex AI.
- **Google Agent Builder (ADK)** — the agents (`site_analyzer`, `db_explorer`) are built with the Agent Development Kit (`google-adk`): `LlmAgent`, `McpToolset`, `InMemoryRunner`.
- **MongoDB MCP Server** (partner: **MongoDB**) — the `db_explorer` agent queries MongoDB Atlas through the official [MongoDB MCP Server](https://github.com/mongodb-js/mongodb-mcp-server), mounted as an ADK `McpToolset` (`--readOnly`).

No competing AI or cloud services: all LLM/embedding calls go to Google (Vertex AI); the database is MongoDB Atlas.

> Note: the product UI and the agent's output are in **Spanish** by design — the end user is a Spanish-speaking advisor in Mexico. Code, docs and identifiers are in English.

## Architecture

Ports & adapters (lightweight hexagonal). External dependencies (Vertex/Gemini, MongoDB, NASA POWER, OSM) are accessed through `Protocol`s in `domain/ports/`, with concrete implementations in `infrastructure/`. Dependency injection is manual. See `docs/architecture.md` for the full ADRs.

```
src/tierra_clara/
├── domain/          # models, schemas (Pydantic) and ports (Protocol)
├── infrastructure/  # adapters: mongo, gemini embeddings, nasa power
├── tools/           # ADK tools (regulation, analogous_projects, solar)
├── agents/          # site_analyzer, comparator, db_explorer, root_agent
├── prompts/         # long instruction strings
app/main.py          # FastAPI API (/api/analyze, /api/transcribe, /api/explore)
frontend/            # landing + chat (HTML + CSS + ES modules, no build step)
scripts/             # ingestion and seeding (regulation corpus, projects)
```

**Data:**
- `regulation_corpus` — 955 chunks from 5 Mexican federal laws (Ley Agraria, ILO Convention 169, Electricity Industry Law and its regulation, LGEEPA), classified and embedded, served via Atlas Vector Search.
- `analogous_projects` — 38 renewable projects in the Peninsula (GeoComunes 2019); 4 enriched with documented case histories.

## Requirements

- Python 3.11+
- Node.js (for the MongoDB MCP Server, run via `npx`)
- A MongoDB Atlas cluster with Vector Search
- A Google Cloud project with Vertex AI enabled

## Setup

1. Create and activate a virtual environment, then install the package:

   ```bash
   python3.11 -m venv .venv
   source .venv/bin/activate
   pip install -e .
   ```

2. Create a `.env` file at the repo root (gitignored):

   ```bash
   MONGODB_URI="mongodb+srv://..."
   GOOGLE_GENAI_USE_VERTEXAI=TRUE
   GOOGLE_CLOUD_PROJECT="your-project"
   GOOGLE_CLOUD_LOCATION="us-central1"
   GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account.json"
   ```

3. (First time only) Seed the collections and create the Vector Search indexes in Atlas:

   ```bash
   pip install -e ".[scripts]"
   python scripts/extract_laws.py     # source PDFs → clean text
   python scripts/seed_regulation.py  # parse, classify, embed, load
   python scripts/seed_projects.py    # load analogous projects
   ```

## Running locally

Two processes, each in its own terminal, from the repo root:

```bash
# 1) Backend (API)
.venv/bin/uvicorn app.main:app --port 8000 --reload

# 2) Frontend (static)
python3 -m http.server 3000 --directory frontend
```

Open **http://localhost:3000/index.html**.

> The frontend uses ES modules, so it must be served over HTTP (do not open the `.html` via `file://`).

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
