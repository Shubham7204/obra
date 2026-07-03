# Carousel Studio

A production-ready web app for turning long-form content into polished social carousels (X, LinkedIn, Instagram). Server-rendered FastAPI + Jinja2 + HTMX. SQLite for dev, Postgres-ready.

## Quick start

```bash
# 1. Create a venv and install
python -m venv .venv
. .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 2. Configure
cp .env.example .env
# Optional: set GEMINI_API_KEY for AI structuring. Without it, the app uses
# deterministic heuristics — everything else still works.

# 3. Run
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000.

## Project layout

```
app/
  main.py              # FastAPI app factory + startup
  settings.py          # pydantic-settings (env loading)
  db.py                # engine factory, get_session
  models/              # SQLModel tables
  schemas/             # Pydantic + platform constraints
  routers/             # HTTP routes (pages, stories, source, export)
  services/
    structuring/       # heuristic text → cards
    rendering/         # Jinja2 card templates, Playwright PNG, WeasyPrint PDF
    seeding.py         # first-run example story
  llm/
    provider.py        # LLMProvider Protocol + StructuredCarousel shape
    gemini.py          # GeminiProvider (gemini-3.1-flash-lite)
    registry.py        # name → provider
    errors.py          # LLMError hierarchy
  prompts/             # versioned prompt templates
templates/             # page templates
static/                # CSS, JS, fonts
tests/                 # pytest
data/                  # sqlite db + export outputs (gitignored)
```

## Architecture choices

- **SQLite for dev, Postgres-ready** — `DATABASE_URL` is the only thing that
  changes. The engine factory in `app/db.py` reads it; models never touch
  the URL. No `sqlite`-specific types in model code.
- **Server-side card render** — Jinja2 templates + Playwright (PNG) and
  WeasyPrint (PDF). No html2canvas. Same HTML drives the live preview and
  the exported images.
- **LLM behind `LLMProvider` Protocol** — `app/llm/gemini.py` is the v1
  implementation. Adding OpenAI / Anthropic / Ollama later is one new file
  in `app/llm/`.
- **AI failure never blocks the editor** — auth errors, rate limits, and
  provider downtime all fall back to the deterministic heuristic in
  `app/services/structuring/heuristic.py`.
- **HTMX + vanilla JS** — server-rendered pages; HTMX for autosave partial
  updates; contenteditable for the card text itself. No React.

## Development

```bash
# Tests
pytest

# Lint
ruff check app tests

# Add a migration path before going to Postgres
# alembic init migrations
```
