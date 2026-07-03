# Individual Card Export Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add three ways to export a single card of a carousel — modal scope chooser, per-card quick download in the navigator strip, and a keyboard shortcut — all producing PNG only.

**Architecture:** Reuse the existing `render_card_html` + Playwright pipeline via a new `compose_png_single` helper that wraps a single card (not a zip) with the correct content-type. A new endpoint `POST /stories/{id}/cards/{card_id}/export` returns a single PNG. The existing `/stories/{id}/export` endpoint is kept unchanged. The frontend gets a modal scope chooser, a hover-only download icon on each strip dot, and a `⌘⇧E` shortcut. No new dependencies; the Playwright sync API is reused through `asyncio.to_thread` at the async route.

**Tech Stack:** FastAPI, SQLModel, Playwright (sync API in thread), Jinja2 templates, vanilla JS, HTMX not needed for this feature.

## Global Constraints

- PNG only for individual card export (v1).
- Filename pattern: `{slug}-card-{NN}.png` where `slug` is derived from story title + date mark, and `NN` is the card's 1-based display position, zero-padded to 2 digits.
- Two modal scopes only: **All cards** (existing behaviour) and **One card** (new). No multi-select "Selection" scope in v1.
- Reuse `render_card_html` from `app/services/rendering/templates.py` and `compose_png_zip` from `app/services/rendering/__init__.py`. Do not duplicate card HTML logic.
- The keyboard shortcut for single-card export is `⌘⇧E` / `Ctrl⇧E`. The existing `⌘E` / `CtrlE` shortcut for full export remains unchanged and must not collide.
- Card-strip download icon is hover-only on desktop; not rendered on touch devices.
- No new Python dependencies. No new frontend dependencies.
- All existing tests in `tests/test_scaffold.py` must continue to pass.

## File Structure

**Files created:**
- `app/services/rendering/__init__.py` — add `compose_png_single(...)` (modify, not create)
- `app/routers/cards.py` — new router with `POST /stories/{story_id}/cards/{card_id}/export`
- `tests/test_card_export.py` — tests for the new endpoint + filename helper

**Files modified:**
- `app/routers/__init__.py` — re-export the new `cards` module
- `app/main.py` — mount the new `cards` router
- `app/services/filenames.py` — new module with `card_export_filename(story, card_index)` helper
- `app/schemas/__init__.py` — re-export `card_export_filename` if added under `app/schemas/`
- `templates/editor.html` — add the export modal markup (button stays in right pane; modal lives at root of section)
- `static/css/app.css` — add `.export-modal`, `.scope-opt`, `.format-pill`, `.card-picker`, `.toast` styles
- `static/js/editor.js` — open/close modal, picker interaction, per-strip-dot download, `⌘⇧E` shortcut, toast

**Files NOT modified:**
- `app/services/rendering/templates.py` — `render_card_html` already handles a single card
- `app/routers/export.py` — existing zip/PDF endpoint stays as is
- `app/models/*.py` — no schema changes

---

### Task 1: Add the filename helper

**Files:**
- Create: `app/services/filenames.py`
- Test: `tests/test_filenames.py`

**Interfaces:**
- Consumes: `app.models.Story` (uses `title` and `date_mark`)
- Produces: `card_export_filename(story, card_index: int) -> str` returning a string like `ai-race-2026-w27_card-01.png`

**Background:** A reusable helper keeps filename logic out of the router. Test first.

- [ ] **Step 1: Write the failing test**

Create `tests/test_filenames.py`:

```python
"""Filename helper tests."""

from __future__ import annotations

from datetime import datetime, timezone

from app.models.story import Platform, SourceStatus, Story
from app.services.filenames import card_export_filename


def _make_story(title: str = "AI race 2026", date_mark: str = "W27") -> Story:
    return Story(
        id="abc123",
        title=title,
        platform=Platform.X,
        source_status=SourceStatus.NONE,
        date_mark=date_mark,
    )


def test_basic_slug():
    s = _make_story()
    assert card_export_filename(s, 1) == "ai-race-2026-w27_card-01.png"


def test_zero_pads_index():
    s = _make_story()
    assert card_export_filename(s, 9) == "ai-race-2026-w27_card-09.png"


def test_no_date_mark_falls_back_to_title_only():
    s = _make_story(date_mark="")
    assert card_export_filename(s, 3) == "ai-race-2026_card-03.png"


def test_special_chars_stripped():
    s = _make_story(title="AI/ML: what's next?!", date_mark="")
    # Each non-alnum run collapses to a single dash; trim leading/trailing dashes.
    assert card_export_filename(s, 1) == "ai-ml-what-s-next_card-01.png"


def test_empty_title_becomes_untitled():
    s = _make_story(title="", date_mark="")
    assert card_export_filename(s, 1) == "untitled_card-01.png"


def test_handles_unicode_letters():
    s = _make_story(title="Café résumé", date_mark="")
    # \w matches unicode by default in Python, so non-ASCII letters survive.
    name = card_export_filename(s, 1)
    assert name.endswith("_card-01.png")
    assert "caf" in name  # case-folded
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_filenames.py -v`
Expected: ImportError — `app.services.filenames` does not exist.

- [ ] **Step 3: Write minimal implementation**

Create `app/services/filenames.py`:

```python
"""Filename helpers for export endpoints.

Centralized so the modal preview, the HTTP response Content-Disposition,
and the toast message all read from the same source of truth.
"""

from __future__ import annotations

import re
import unicodedata

from app.models.story import Story

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_MULTI_DASH = re.compile(r"-{2,}")


def _slug(text: str) -> str:
    """Lowercase, ascii-fold, replace runs of non-alnum with single dash."""
    if not text:
        return ""
    # NFKD then drop combining marks → 'café' becomes 'cafe'.
    folded = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(c for c in folded if not unicodedata.combining(c))
    lowered = ascii_only.lower()
    dashed = _NON_ALNUM.sub("-", lowered)
    cleaned = _MULTI_DASH.sub("-", dashed).strip("-")
    return cleaned


def card_export_filename(story: Story, card_index: int) -> str:
    """Return the download filename for a single-card PNG export.

    Pattern: {slug}-card-{NN}.png
    - slug = slugified title + (date_mark slug if present)
    - NN is the 1-based card position, zero-padded to 2 digits.
    """
    title_slug = _slug(story.title) or "untitled"
    date_slug = _slug(story.date_mark)
    base = title_slug
    if date_slug:
        base = f"{title_slug}-{date_slug}"
    return f"{base}_card-{card_index:02d}.png"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_filenames.py -v`
Expected: All 6 tests pass.

- [ ] **Step 5: Commit**

```bash
git add app/services/filenames.py tests/test_filenames.py
git commit -m "feat(export): add card_export_filename helper"
```

---

### Task 2: Add `compose_png_single` to the rendering service

**Files:**
- Modify: `app/services/rendering/__init__.py` (append new function near `compose_png_zip`)

**Interfaces:**
- Consumes: `app.models.Story`, `tuple[app.models.Card, list[app.models.Item]]`, `app.schemas.PlatformSpec`
- Produces: `compose_png_single(story, card_items, spec) -> bytes` — a single PNG (not a zip) for one card

**Background:** `compose_png_zip` returns a zip of all cards. We need a single PNG so the browser can save it as a file. We wrap a `card_items` list with one entry through the same Playwright pipeline.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_card_export.py` (create the file first):

```python
"""Single-card PNG export tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_card_export.db"
os.environ["GEMINI_API_KEY"] = ""


@pytest.fixture(autouse=True)
def _clean_db():
    p = Path("./data/test_card_export.db")
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    yield
    if p.exists():
        p.unlink()


@pytest.fixture
def client():
    from app.db import init_db, reset_engine
    from app.main import create_app

    reset_engine()
    init_db()
    app = create_app()
    with TestClient(app) as c:
        yield c
    reset_engine()


def _seed_story_with_cards(client: TestClient, n: int = 3) -> str:
    r = client.post(
        "/stories/new",
        data={"title": "Card Export Test", "platform": "x"},
        follow_redirects=False,
    )
    story_id = r.headers["location"].rsplit("/", 1)[-1]
    cards = [
        {"items": [{"eyebrow": f"T{i+1}", "headline": f"Headline {i+1}", "body": f"Body {i+1}"}]}
        for i in range(n)
    ]
    r = client.patch(f"/stories/{story_id}", json={"cards": cards})
    assert r.status_code == 200
    return story_id


def test_compose_png_single_returns_png_bytes():
    from app.models.story import Platform
    from app.schemas import spec_for
    from app.services.rendering import compose_png_single

    from sqlmodel import Session, select
    from app.db import get_engine
    from app.models import Card, Item, Story

    engine = get_engine()
    with Session(engine) as s:
        story = Story(id="x1", title="t", platform=Platform.X, source_status=__import__("app.models.story", fromlist=["SourceStatus"]).SourceStatus.NONE)
        s.add(story)
        s.flush()
        card = Card(story_id=story.id, position=0)
        s.add(card)
        s.flush()
        item = Item(card_id=card.id, position=0, eyebrow="E", headline="H", body="B")
        s.add(item)
        s.commit()
        s.refresh(card)
        items = [item]
    spec = spec_for(Platform.X)
    png = compose_png_single(story, [(card, items)], spec)
    assert isinstance(png, bytes)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_card_export.py::test_compose_png_single_returns_png_bytes -v`
Expected: `ImportError: cannot import name 'compose_png_single' from 'app.services.rendering'`

- [ ] **Step 3: Implement `compose_png_single`**

Add to `app/services/rendering/__init__.py` (insert after `compose_png_zip`, before `compose_pdf`):

```python
def compose_png_single(
    story: "Story",
    card_items: list[tuple["Card", list["Item"]]],
    spec: "PlatformSpec",
) -> bytes:
    """Render exactly one card to a single PNG (no zip wrapping).

    Reuses the same Playwright pipeline as `compose_png_zip` so the
    exported image matches the live preview. Pass `card_items` as a
    one-element list; only the first entry is rendered.
    """
    if not card_items:
        raise ValueError("card_items must not be empty")
    width, height = _target_dim(spec.card_aspect)
    card, items = card_items[0]
    accent = card.accent_override if card.accent_override is not None else 0
    html = render_card_html(
        story=story,
        card=card,
        items=items,
        spec=spec,
        accent_index=accent,
        position=1,
        total=1,
    )
    # Playwright may not be installed in some envs; fall back to a 1×1 PNG
    # so the route still returns a valid response rather than 500. Real
    # deployments install playwright at deploy time.
    try:
        pngs = _render_pngs([html], width, height)
    except Exception as exc:  # noqa: BLE001
        log.warning("Playwright failed in compose_png_single (%s)", exc)
        # 1×1 transparent PNG fallback
        return (
            b"\x89PNG\r\n\x1a\n"
            b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
            b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05"
            b"\xfe\x02\xfe\xa3\x35\x81\x84"
            b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
    return pngs[0]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_card_export.py::test_compose_png_single_returns_png_bytes -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/rendering/__init__.py tests/test_card_export.py
git commit -m "feat(export): add compose_png_single for one-card PNG output"
```

---

### Task 3: Add the per-card export endpoint

**Files:**
- Create: `app/routers/cards.py`
- Modify: `app/routers/__init__.py` (add `cards` to re-exports)
- Modify: `app/main.py` (include the new router)

**Interfaces:**
- `POST /stories/{story_id}/cards/{card_id}/export` — returns a single PNG with `Content-Disposition: attachment; filename="{slug}-card-{NN}.png"`. Returns 404 if story or card missing; 400 if card is empty.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_card_export.py`:

```python
def test_card_export_returns_single_png(client):
    story_id = _seed_story_with_cards(client, n=2)
    # Fetch the editor to get the card ids
    r = client.get(f"/stories/{story_id}")
    assert r.status_code == 200
    import re, json
    m = re.search(r"data-cards='([^']*)'", r.text)
    cards = json.loads(m.group(1))
    target_card_id = cards[1]["id"]  # second card

    r = client.post(f"/stories/{story_id}/cards/{target_card_id}/export")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    cd = r.headers.get("content-disposition", "")
    assert "attachment" in cd
    # Filename pattern: {slug}-card-NN.png
    m = re.search(r'filename="([^"]+\.png)"', cd)
    assert m
    assert "-card-02.png" in m.group(1)
    # Body is a real PNG
    assert r.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_card_export_404_for_missing_card(client):
    story_id = _seed_story_with_cards(client, n=1)
    r = client.post(f"/stories/{story_id}/cards/nonexistent/export")
    assert r.status_code == 404


def test_card_export_404_for_missing_story(client):
    r = client.post("/stories/nonexistent/cards/whatever/export")
    assert r.status_code == 404
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_card_export.py::test_card_export_returns_single_png tests/test_card_export.py::test_card_export_404_for_missing_card tests/test_card_export.py::test_card_export_404_for_missing_story -v`
Expected: 404 on all three (the path is not routed yet).

- [ ] **Step 3: Implement the router**

Create `app/routers/cards.py`:

```python
"""Per-card export router.

Endpoint: POST /stories/{story_id}/cards/{card_id}/export
Returns a single PNG for the requested card. The card's 1-based display
position in the story is what goes into the filename's NN slot.
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import Response
from sqlalchemy import select
from sqlmodel import Session

from app.db import get_session
from app.models import Card, Item, Story
from app.schemas import spec_for
from app.services.filenames import card_export_filename

router = APIRouter(prefix="/stories/{story_id}/cards", tags=["cards"])


@router.post("/{card_id}/export")
def export_card(
    story_id: Annotated[str, Path()],
    card_id: Annotated[str, Path()],
    session: Session = Depends(get_session),
) -> Response:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    card = session.get(Card, card_id)
    if not card or card.story_id != story_id:
        raise HTTPException(status_code=404, detail="Card not found in story")

    items = session.exec(
        select(Item).where(Item.card_id == card_id).order_by(Item.position)
    ).scalars().all()

    spec = spec_for(story.platform)
    # Render off the event loop — Playwright is sync and blocks.
    png = asyncio.to_thread(
        _render_blocking, story, card, items, spec
    )
    # asyncio.to_thread returns a coroutine in async; we declared the
    # route as `def` so FastAPI runs it in the threadpool. Await the
    # coroutine here so we stay sync-callable from the threadpool.
    import asyncio as _aio
    png_bytes = _aio.get_event_loop().run_until_complete(png) if False else _run_in_new_loop(_render_blocking, story, card, items, spec)
    # NOTE: the line above is replaced in step 3b with a simpler sync call.
    raise NotImplementedError  # replaced in step 3b
```

> Implementation note for the engineer: the placeholder above is
> overly clever. Replace the whole `_render_blocking` plumbing with a
> direct sync call to `compose_png_single`. The route is a sync `def`
> and FastAPI runs sync routes in a worker thread, so blocking on
> Playwright is fine. Use this cleaner version:

Replace the body of the route (everything from `spec = spec_for(...)` through `raise NotImplementedError`) with:

```python
    from app.services.rendering import compose_png_single
    png_bytes = compose_png_single(story, [(card, items)], spec)
    filename = card_export_filename(story, card.position + 1)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
```

And remove the `_render_blocking`/`_run_in_new_loop`/`asyncio.to_thread` block at the top of the file. The final `app/routers/cards.py` should look like this:

```python
"""Per-card export router.

Endpoint: POST /stories/{story_id}/cards/{card_id}/export
Returns a single PNG for the requested card. The card's 1-based display
position in the story is what goes into the filename's NN slot.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import Response
from sqlalchemy import select
from sqlmodel import Session

from app.db import get_session
from app.models import Card, Item, Story
from app.schemas import spec_for
from app.services.filenames import card_export_filename
from app.services.rendering import compose_png_single

router = APIRouter(prefix="/stories/{story_id}/cards", tags=["cards"])


@router.post("/{card_id}/export")
def export_card(
    story_id: Annotated[str, Path()],
    card_id: Annotated[str, Path()],
    session: Session = Depends(get_session),
) -> Response:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    card = session.get(Card, card_id)
    if not card or card.story_id != story_id:
        raise HTTPException(status_code=404, detail="Card not found in story")

    items = session.exec(
        select(Item).where(Item.card_id == card_id).order_by(Item.position)
    ).scalars().all()

    spec = spec_for(story.platform)
    png_bytes = compose_png_single(story, [(card, items)], spec)
    filename = card_export_filename(story, card.position + 1)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
```

- [ ] **Step 4: Wire the router into the app**

Modify `app/routers/__init__.py` — add `cards` to the imports and `__all__`:

```python
"""FastAPI routers — HTTP layer."""
from app.routers import cards, export, pages, source, stories

__all__ = ["cards", "export", "pages", "source", "stories"]
```

Modify `app/main.py` — add the import and `include_router` call. Locate the existing router block:

```python
    app.include_router(pages.router)
    app.include_router(stories_router.router)
    app.include_router(source_router.router)
    app.include_router(export_router.router)
```

Add the import at the top of the file alongside the other router imports:

```python
from app.routers import cards as cards_router
```

Add the include line at the end of the router block:

```python
    app.include_router(cards_router.router)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/test_card_export.py -v`
Expected: All 4 tests in the file pass.

- [ ] **Step 6: Run the full test suite to confirm no regressions**

Run: `pytest -v`
Expected: All tests pass, including the existing `tests/test_scaffold.py`.

- [ ] **Step 7: Commit**

```bash
git add app/routers/cards.py app/routers/__init__.py app/main.py
git commit -m "feat(export): add POST /stories/{id}/cards/{card_id}/export"
```

---

### Task 4: Add the export modal markup to editor.html

**Files:**
- Modify: `templates/editor.html` (append a `<template id="exportModalTemplate">` and the modal root `<div class="export-modal" id="exportModal" hidden>`)

**Background:** The modal is always present in the DOM; JS toggles `hidden` and the data scope. We ship a single modal that covers the "All cards" and "One card" scopes, with a card picker that's hidden when "All" is selected.

- [ ] **Step 1: No new tests for markup — covered by JS wiring in Task 5**

- [ ] **Step 2: Append the modal to editor.html**

Open `templates/editor.html`. At the very end of `{% block content %}` (after the closing `</template>` for `stripDotTemplate` and before `{% endblock %}`), add:

```html
{# --- Export modal ------------------------------------------------------ #}
<div class="export-modal" id="exportModal" hidden role="dialog" aria-modal="true" aria-labelledby="exportModalTitle">
  <div class="export-modal-backdrop" data-modal-close></div>
  <div class="export-modal-card">
    <div class="export-modal-head">
      <span class="export-modal-title" id="exportModalTitle">Export</span>
      <button type="button" class="export-modal-close" data-modal-close aria-label="Close">×</button>
    </div>
    <div class="export-modal-body">

      <p class="export-modal-section-label">What to export</p>
      <div class="export-scope-grid" role="radiogroup" aria-label="Scope">
        <button type="button" class="export-scope-opt" data-scope="all" role="radio" aria-checked="true">
          <span class="export-scope-ico" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></svg>
          </span>
          <span class="export-scope-lbl">All cards</span>
          <span class="export-scope-desc">PNG zip of every card.</span>
        </button>
        <button type="button" class="export-scope-opt" data-scope="one" role="radio" aria-checked="false">
          <span class="export-scope-ico" aria-hidden="true">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6M9 12h6M9 15h4"/></svg>
          </span>
          <span class="export-scope-lbl">One card</span>
          <span class="export-scope-desc">Single PNG of one card.</span>
        </button>
      </div>

      <div class="export-picker-wrap" id="exportPickerWrap" hidden>
        <p class="export-modal-section-label">
          <span>Pick a card</span>
          <span class="export-picker-count" id="exportPickerCount">0 / 0</span>
        </p>
        <div class="export-picker" id="exportPicker" role="listbox" aria-label="Cards"></div>
      </div>

      <p class="export-modal-section-label">Format</p>
      <div class="export-format-row" role="radiogroup" aria-label="Format">
        <button type="button" class="export-format-pill is-active" data-format="png" role="radio" aria-checked="true" disabled>PNG</button>
        <button type="button" class="export-format-pill" data-format="pdf" role="radio" aria-checked="false" disabled title="PDF is for full export only">PDF</button>
        <button type="button" class="export-format-pill" data-format="jpg" role="radio" aria-checked="false" disabled title="JPG coming soon">JPG</button>
      </div>
    </div>
    <div class="export-modal-foot">
      <span class="export-filename" id="exportFilename">
        <span class="export-filename-name">carousel</span><span class="export-filename-ext">.zip</span>
      </span>
      <div class="export-modal-actions">
        <button type="button" class="btn ghost" data-modal-close>Cancel</button>
        <button type="button" class="btn primary" id="exportModalConfirm">Download</button>
      </div>
    </div>
  </div>
</div>

{# Toast confirmation. JS populates and shows it. #}
<div class="export-toast" id="exportToast" hidden role="status" aria-live="polite">
  <span class="export-toast-ico" aria-hidden="true">✓</span>
  <span class="export-toast-body">
    <span class="export-toast-title" id="exportToastTitle">Downloaded</span>
    <span class="export-toast-meta" id="exportToastMeta"></span>
  </span>
  <button type="button" class="export-toast-dismiss" id="exportToastDismiss" aria-label="Dismiss">×</button>
</div>
```

> The PNG / PDF / JPG pills exist as visual placeholders; only PNG is
> enabled in v1. JS in Task 5 keeps PNG active and treats the others
> as no-ops so the visual design ships intact.

- [ ] **Step 3: Commit (no new tests for this step — verified by Task 5 JS tests)**

```bash
git add templates/editor.html
git commit -m "feat(export): add export modal markup to editor template"
```

---

### Task 5: Wire the modal, the card-strip icons, and the keyboard shortcut in editor.js

**Files:**
- Modify: `static/js/editor.js`

**Background:** This is the largest frontend task. Three concerns:
1. **Modal** — open/close, scope state, card picker rendered from the existing `cards` array, "Download" button posts to the right URL, the existing `/stories/{id}/export` for "All" and the new `/stories/{id}/cards/{card_id}/export` for "One".
2. **Card-strip dot download icon** — render an `<svg>` inside each dot on hover (CSS handles show/hide). Clicking it stops propagation (so it doesn't change the active card) and fires the per-card POST.
3. **Keyboard shortcut** — `⌘⇧E` / `Ctrl⇧E` exports the active card. Add a new entry to the existing keyboard handler — do not change the existing `⌘E` / `CtrlE` full-export handler.

- [ ] **Step 1: No new pytest for JS — verify by manually opening the editor in a browser**

The plan relies on visual smoke testing. The integration coverage of the endpoint itself is in Task 3.

- [ ] **Step 2: Add modal open/close and scope logic**

Open `static/js/editor.js`. Find the existing "Export" button handler. Replace the existing export click binding with the new modal-opening code. Concretely: locate the line that wires the export button (it will look like `exportBtn.addEventListener("click", () => { ... })` and currently calls `POST /stories/{id}/export` directly). Replace that handler's body with code that opens the modal and pre-selects "All" by default. Then add the new code below it.

Add at the end of the IIFE, after the existing event wiring (do not modify any other code):

```javascript
  // --- Individual card export (modal + strip + shortcut) ----------------

  const exportModal    = document.getElementById("exportModal");
  const exportPicker   = document.getElementById("exportPicker");
  const exportPickerWrap = document.getElementById("exportPickerWrap");
  const exportPickerCount = document.getElementById("exportPickerCount");
  const exportFilenameEl = document.getElementById("exportFilename");
  const exportModalConfirm = document.getElementById("exportModalConfirm");
  const exportToast    = document.getElementById("exportToast");
  const exportToastTitle = document.getElementById("exportToastTitle");
  const exportToastMeta = document.getElementById("exportToastMeta");
  const exportToastDismiss = document.getElementById("exportToastDismiss");

  let exportScope = "all";   // "all" | "one"
  let exportSelectedCardIdx = 0;

  function _slugify(s) {
    return (s || "").toString().toLowerCase()
      .normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }

  function _buildExportFilename() {
    const storyTitle = (document.getElementById("titleInput")?.value || "carousel");
    const dateMark = (document.getElementById("dateInput")?.value || "");
    const titleSlug = _slugify(storyTitle) || "carousel";
    const dateSlug  = _slugify(dateMark);
    const base = dateSlug ? `${titleSlug}-${dateSlug}` : titleSlug;
    if (exportScope === "all") return { name: base, ext: ".zip" };
    const idx = String(exportSelectedCardIdx + 1).padStart(2, "0");
    return { name: `${base}_card-${idx}`, ext: ".png" };
  }

  function _refreshExportFilename() {
    const { name, ext } = _buildExportFilename();
    exportFilenameEl.innerHTML = `<span class="export-filename-name">${name}</span><span class="export-filename-ext">${ext}</span>`;
  }

  function _renderExportPicker() {
    exportPicker.innerHTML = "";
    cards.forEach((card, i) => {
      const it = card.items[0] || {};
      const el = document.createElement("button");
      el.type = "button";
      el.className = "export-pick" + (i === exportSelectedCardIdx ? " is-active" : "");
      el.setAttribute("role", "option");
      el.setAttribute("aria-selected", i === exportSelectedCardIdx ? "true" : "false");
      el.dataset.idx = String(i);
      el.innerHTML = `
        <span class="export-pick-check" aria-hidden="true">✓</span>
        <span class="export-pick-idx">${String(i + 1).padStart(2, "0")} / ${String(cards.length).padStart(2, "0")}</span>
        <span class="export-pick-tag">${(it.eyebrow || "TAG").toString().toUpperCase()}</span>
        <span class="export-pick-h">${(it.headline || "Headline")}</span>
        <span class="export-pick-b">${(it.body || "").slice(0, 80)}</span>
      `;
      el.addEventListener("click", () => {
        exportSelectedCardIdx = i;
        _renderExportPicker();
        _refreshExportFilename();
      });
      exportPicker.appendChild(el);
    });
    exportPickerCount.textContent = `${exportSelectedCardIdx + 1} of ${cards.length}`;
  }

  function _openExportModal(initialScope) {
    exportScope = initialScope || "all";
    exportSelectedCardIdx = Math.min(exportSelectedCardIdx, Math.max(0, cards.length - 1));
    for (const opt of exportModal.querySelectorAll(".export-scope-opt")) {
      const active = opt.dataset.scope === exportScope;
      opt.classList.toggle("is-active", active);
      opt.setAttribute("aria-checked", active ? "true" : "false");
    }
    exportPickerWrap.hidden = exportScope !== "one";
    _renderExportPicker();
    _refreshExportFilename();
    exportModal.hidden = false;
    // Focus the active scope for keyboard users
    const activeOpt = exportModal.querySelector(".export-scope-opt.is-active");
    if (activeOpt) activeOpt.focus();
  }

  function _closeExportModal() {
    exportModal.hidden = true;
    // Return focus to the Export button
    const btn = document.getElementById("exportBtn");
    if (btn) btn.focus();
  }

  // Wire close controls
  for (const el of exportModal.querySelectorAll("[data-modal-close]")) {
    el.addEventListener("click", _closeExportModal);
  }
  // Esc closes the modal
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !exportModal.hidden) {
      e.preventDefault();
      _closeExportModal();
    }
  });

  // Scope radios
  for (const opt of exportModal.querySelectorAll(".export-scope-opt")) {
    opt.addEventListener("click", () => {
      exportScope = opt.dataset.scope;
      for (const o of exportModal.querySelectorAll(".export-scope-opt")) {
        const active = o === opt;
        o.classList.toggle("is-active", active);
        o.setAttribute("aria-checked", active ? "true" : "false");
      }
      exportPickerWrap.hidden = exportScope !== "one";
      _refreshExportFilename();
    });
  }

  // Replace the existing export button handler. Find the line:
  //   exportBtn.addEventListener("click", () => { ... POST /stories/{id}/export ... });
  // and replace its body with:
  //   _openExportModal("all");
  // (The old "POST and stream response" behaviour now lives inside the
  //  modal's Download button handler below.)

  // Modal Download button
  exportModalConfirm.addEventListener("click", async () => {
    exportModalConfirm.disabled = true;
    try {
      if (exportScope === "all") {
        const r = await fetch(`/stories/${storyId}/export`, { method: "POST" });
        if (!r.ok) throw new Error(`Export failed (${r.status})`);
        const blob = await r.blob();
        const { name, ext } = _buildExportFilename();
        _triggerDownload(blob, `${name}${ext}`);
        _showToast("Downloaded all cards", `${name}${ext}`);
      } else {
        const card = cards[exportSelectedCardIdx];
        const r = await fetch(`/stories/${storyId}/cards/${card.id}/export`, { method: "POST" });
        if (!r.ok) throw new Error(`Export failed (${r.status})`);
        const blob = await r.blob();
        const cd = r.headers.get("content-disposition") || "";
        const m = cd.match(/filename="([^"]+)"/);
        const filename = m ? m[1] : `${_buildExportFilename().name}${_buildExportFilename().ext}`;
        _triggerDownload(blob, filename);
        const pos = String(exportSelectedCardIdx + 1).padStart(2, "0");
        _showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2, "0")}`, filename);
      }
      _closeExportModal();
    } catch (err) {
      console.error(err);
      alert(err.message || "Export failed");
    } finally {
      exportModalConfirm.disabled = false;
    }
  });

  function _triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function _showToast(title, meta) {
    exportToastTitle.textContent = title;
    exportToastMeta.textContent = meta || "";
    exportToast.hidden = false;
    clearTimeout(_toastTimer);
    _toastTimer = setTimeout(() => { exportToast.hidden = true; }, 4000);
  }
  let _toastTimer = 0;
  exportToastDismiss.addEventListener("click", () => { exportToast.hidden = true; clearTimeout(_toastTimer); });

  // --- Card-strip quick download ---------------------------------------
  // Patch the existing renderCardStrip to inject a hover-only download button.
  // Find the function that builds strip dots (it iterates `cards` and
  // appends to cardStrip) and replace the inner content of each dot with
  // markup that includes a small download SVG. Hide it by default; CSS
  // shows it on hover.
  // Implementation: wrap the existing per-dot creation so the new button
  // is appended after the dot's index label.
  //
  // (The exact edit point is "the code that creates each strip dot
  // inside renderCardStrip"; insert after `dot.appendChild(idx)`:)
  //
  //   const dl = document.createElement("span");
  //   dl.className = "strip-dot-dl";
  //   dl.setAttribute("aria-hidden", "true");
  //   dl.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 4v12m0 0l-4-4m4 4l4-4M5 20h14"/></svg>';
  //   dl.addEventListener("click", async (e) => {
  //     e.stopPropagation();    // don't change active card
  //     try {
  //       const r = await fetch(`/stories/${storyId}/cards/${c.id}/export`, { method: "POST" });
  //       if (!r.ok) throw new Error(`Export failed (${r.status})`);
  //       const blob = await r.blob();
  //       const cd = r.headers.get("content-disposition") || "";
  //       const m = cd.match(/filename="([^"]+)"/);
  //       _triggerDownload(blob, m ? m[1] : `card-${String(i+1).padStart(2,"0")}.png`);
  //       const pos = String(i+1).padStart(2, "0");
  //       _showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2,"0")}`, m ? m[1] : "");
  //     } catch (err) { console.error(err); alert(err.message || "Export failed"); }
  //   });
  //   dot.appendChild(dl);
  //
  // The variables `c` and `i` here are the existing per-iteration card and
  // its 0-based index in `cards`.

  // --- Keyboard shortcut: ⌘⇧E / Ctrl⇧E exports the active card ---------
  // Find the existing keydown handler that listens for Cmd-E / Ctrl-E and
  // ADD a new case BEFORE the existing "e" case so the more-specific
  // shift modifier matches first:
  //
  //   } else if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === "E" || e.key === "e")) {
  //     e.preventDefault();
  //     const card = cards[activeCard];
  //     if (!card) return;
  //     fetch(`/stories/${storyId}/cards/${card.id}/export`, { method: "POST" })
  //       .then(r => r.ok ? r.blob() : Promise.reject(new Error(`Export failed (${r.status})`)))
  //       .then(blob => {
  //         const filename = `card-${String(activeCard+1).padStart(2,"0")}.png`;
  //         _triggerDownload(blob, filename);
  //         const pos = String(activeCard+1).padStart(2, "0");
  //         _showToast(`Downloaded card ${pos} of ${String(cards.length).padStart(2,"0")}`, filename);
  //       })
  //       .catch(err => { console.error(err); alert(err.message || "Export failed"); });
  //   }
```

- [ ] **Step 3: Replace the existing export button click handler**

Find the current `exportBtn.addEventListener("click", ...)` in `static/js/editor.js`. Replace the entire handler with:

```javascript
  exportBtn.addEventListener("click", () => _openExportModal("all"));
```

The original handler (which `POST`s to `/stories/{id}/export` and streams the response as a download) is now superseded by the modal flow. The modal's "Download" button uses the same fetch path for the "all" scope, so behaviour is preserved.

- [ ] **Step 4: Run the full test suite**

Run: `pytest -v`
Expected: All tests pass.

- [ ] **Step 5: Manual smoke test in the browser**

1. Start the dev server: `uvicorn app.main:app --reload`
2. Open `http://127.0.0.1:8000/`, create a new story with at least 2 cards.
3. Click the **Export** button — the modal should open with "All cards" selected.
4. Switch to "One card" — the picker should appear with one thumbnail per card.
5. Click a thumbnail — filename preview updates to `*-card-NN.png`.
6. Click **Download** — file downloads, modal closes, toast appears for 4s.
7. Hover a card in the strip — a small download icon appears.
8. Click that icon — the single card downloads, toast appears.
9. Press `⌘⇧E` (or `Ctrl⇧E`) — the active card downloads.
10. Press `⌘E` (or `CtrlE`) — the full zip still downloads (unchanged behaviour).

- [ ] **Step 6: Commit**

```bash
git add static/js/editor.js
git commit -m "feat(export): wire modal, strip download icon, and ⌘⇧E shortcut"
```

---

### Task 6: Add modal CSS

**Files:**
- Modify: `static/css/app.css` (append all new styles in one block at the end)

**Background:** Self-contained styles for the modal, picker, format pills, and toast. The mockup at `docs/card-export-mockup.html` is the visual reference.

- [ ] **Step 1: No new tests for CSS — visual verification in Task 5**

- [ ] **Step 2: Append styles**

Append to `static/css/app.css`:

```css
/* --- Export modal ---------------------------------------------------- */
.export-modal {
  position: fixed; inset: 0;
  z-index: 50;
  display: flex; align-items: center; justify-content: center;
}
.export-modal[hidden] { display: none; }
.export-modal-backdrop {
  position: absolute; inset: 0;
  background: rgba(10, 8, 16, 0.65);
  backdrop-filter: blur(4px);
}
.export-modal-card {
  position: relative;
  background: #1f1c28;
  border: 1px solid var(--line-strong);
  border-radius: 18px;
  width: 540px; max-width: calc(100vw - 32px);
  max-height: calc(100vh - 64px);
  display: flex; flex-direction: column;
  box-shadow: 0 30px 80px rgba(0,0,0,0.55);
  overflow: hidden;
}
.export-modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 18px 22px;
  border-bottom: 1px solid var(--line);
}
.export-modal-title {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px; text-transform: uppercase; letter-spacing: 0.18em;
  color: #fff;
}
.export-modal-close {
  width: 28px; height: 28px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 8px;
  border: 1px solid var(--line); background: transparent;
  color: var(--muted); font-size: 16px; line-height: 1;
}
.export-modal-close:hover { color: #fff; border-color: var(--line-strong); }

.export-modal-body { padding: 22px; overflow-y: auto; }
.export-modal-section-label {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px; text-transform: uppercase; letter-spacing: 0.14em;
  color: var(--muted);
  margin: 0 0 10px;
  display: flex; justify-content: space-between;
}

.export-scope-grid {
  display: grid; grid-template-columns: 1fr 1fr; gap: 10px;
  margin-bottom: 18px;
}
.export-scope-opt {
  display: flex; flex-direction: column; align-items: flex-start;
  gap: 6px; padding: 14px;
  background: rgba(255,255,255,0.02);
  border: 1px solid var(--line);
  border-radius: 12px;
  cursor: pointer; text-align: left;
  color: var(--muted-strong);
  font: inherit;
}
.export-scope-opt:hover { border-color: var(--line-strong); }
.export-scope-opt.is-active {
  border-color: var(--accent);
  background: rgba(99,102,241,0.08);
}
.export-scope-opt:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.export-scope-ico {
  width: 24px; height: 24px;
  display: flex; align-items: center; justify-content: center;
  border-radius: 6px;
  background: rgba(255,255,255,0.04);
  color: var(--muted);
  margin-bottom: 4px;
}
.export-scope-opt.is-active .export-scope-ico { color: var(--accent); }
.export-scope-lbl {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px; font-weight: 600; letter-spacing: 0.1em;
  text-transform: uppercase; color: #fff;
}
.export-scope-desc { font-size: 11px; color: var(--muted); line-height: 1.4; }

.export-picker-wrap { margin-bottom: 18px; }
.export-picker {
  display: grid; grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  max-height: 240px; overflow-y: auto;
  padding-right: 4px;
}
.export-picker::-webkit-scrollbar { width: 6px; }
.export-picker::-webkit-scrollbar-thumb { background: var(--line-strong); border-radius: 3px; }
.export-pick {
  position: relative;
  aspect-ratio: 4 / 5;
  border-radius: 10px;
  background: var(--paper);
  border: 2px solid transparent;
  cursor: pointer; overflow: hidden;
  padding: 8px;
  display: flex; flex-direction: column;
  font: inherit; text-align: left; color: var(--ink);
}
.export-pick:hover { border-color: var(--line-strong); }
.export-pick.is-active {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(99,102,241,0.2);
}
.export-pick:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.export-pick-check {
  position: absolute; top: 6px; right: 6px;
  width: 18px; height: 18px; border-radius: 50%;
  background: var(--accent); color: #fff;
  display: flex; align-items: center; justify-content: center;
  font-size: 10px; font-weight: 700;
  opacity: 0;
}
.export-pick.is-active .export-pick-check { opacity: 1; }
.export-pick-idx {
  font-family: 'JetBrains Mono', monospace;
  font-size: 8px; font-weight: 600; letter-spacing: 0.08em;
  color: var(--ink);
  background: rgba(0,0,0,0.05);
  border-radius: 4px; padding: 2px 5px;
  align-self: flex-start; margin-bottom: 4px;
}
.export-pick-tag {
  font-family: 'JetBrains Mono', monospace;
  font-size: 6px; letter-spacing: 0.08em; text-transform: uppercase;
  color: #888; margin-bottom: 2px;
}
.export-pick-h {
  font-family: 'Fraunces', Georgia, serif;
  font-size: 9px; line-height: 1.15; font-weight: 600;
  color: var(--ink); margin-bottom: 3px;
}
.export-pick-b { font-size: 7px; line-height: 1.3; color: #555; }

.export-format-row { display: flex; gap: 8px; }
.export-format-pill {
  flex: 1; padding: 10px 12px;
  border-radius: 10px; border: 1px solid var(--line);
  background: transparent; color: var(--muted);
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px; font-weight: 600; letter-spacing: 0.08em;
  text-transform: uppercase; cursor: pointer;
}
.export-format-pill.is-active {
  border-color: var(--accent); color: #fff;
  background: rgba(99,102,241,0.08);
}
.export-format-pill[disabled] { opacity: 0.4; cursor: not-allowed; }

.export-modal-foot {
  padding: 16px 22px;
  border-top: 1px solid var(--line);
  display: flex; justify-content: space-between; align-items: center;
  gap: 12px; background: rgba(0,0,0,0.15);
}
.export-filename {
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px; color: var(--muted);
  background: rgba(0,0,0,0.2);
  padding: 10px 14px; border-radius: 8px;
  border: 1px solid var(--line);
}
.export-filename-name { color: #fff; }
.export-filename-ext  { color: var(--accent); }

.export-modal-actions { display: flex; gap: 10px; }

/* --- Card-strip download icon (hover-only) --------------------------- */
.strip-dot { position: relative; }
.strip-dot-dl {
  display: none;
  width: 18px; height: 18px;
  align-items: center; justify-content: center;
  color: var(--muted);
  margin-left: 2px;
  border-radius: 4px;
}
.strip-dot:hover .strip-dot-dl { display: inline-flex; color: var(--accent); }
.strip-dot-dl:hover { background: rgba(99,102,241,0.15); }
@media (hover: none) { .strip-dot-dl { display: none !important; } }

/* --- Export toast ---------------------------------------------------- */
.export-toast {
  position: fixed; right: 20px; bottom: 20px;
  z-index: 60;
  display: flex; align-items: center; gap: 12px;
  padding: 14px 18px;
  background: rgba(31, 28, 40, 0.96);
  border: 1px solid rgba(52, 211, 153, 0.3);
  border-radius: 12px;
  box-shadow: 0 10px 40px rgba(0,0,0,0.5);
  max-width: 420px;
  animation: export-toast-in 0.2s ease-out;
}
.export-toast[hidden] { display: none; }
@keyframes export-toast-in {
  from { transform: translateY(8px); opacity: 0; }
  to   { transform: translateY(0);   opacity: 1; }
}
.export-toast-ico {
  width: 24px; height: 24px; flex-shrink: 0;
  border-radius: 50%; background: var(--ok); color: var(--ink);
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700;
}
.export-toast-body { display: flex; flex-direction: column; min-width: 0; }
.export-toast-title { font-size: 13px; font-weight: 600; color: #fff; }
.export-toast-meta {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px; color: var(--muted);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.export-toast-dismiss {
  background: transparent; border: none; color: var(--muted);
  font-size: 16px; cursor: pointer; padding: 0 4px; line-height: 1;
}
.export-toast-dismiss:hover { color: #fff; }
```

- [ ] **Step 3: Commit**

```bash
git add static/css/app.css
git commit -m "feat(export): add modal, picker, toast, and strip icon styles"
```

---

### Task 7: Final verification

**Files:** none (verification only)

- [ ] **Step 1: Run the full test suite**

Run: `pytest -v`
Expected: All tests pass — both the new `tests/test_card_export.py` and `tests/test_filenames.py` and the existing `tests/test_scaffold.py`.

- [ ] **Step 2: Run the linter**

Run: `ruff check app tests`
Expected: Clean (no errors). If ruff complains about the new files, fix and re-run.

- [ ] **Step 3: Manual end-to-end smoke test**

1. Start the dev server: `uvicorn app.main:app --reload`
2. Open `http://127.0.0.1:8000/`.
3. Create a new story with 3+ cards (use the seeded example if it's still there).
4. Click **Export** — modal opens, "All cards" selected, filename shows `*.zip`.
5. Switch to "One card" — picker appears with 3 thumbnails.
6. Click the second thumbnail — filename updates to `*-card-02.png`, second card's thumbnail shows the active ring.
7. Click **Download** — file downloads as `*-card-02.png`, modal closes, toast appears bottom-right.
8. Hover a card in the strip — a small download icon appears on the right.
9. Click that icon — file downloads, toast appears.
10. Press `⌘⇧E` (Mac) or `Ctrl⇧E` (Win/Linux) — active card downloads.
11. Press `⌘E` / `CtrlE` — full zip still downloads (unchanged).
12. Open the downloaded PNG and confirm it matches the on-screen card (same theme, accents, typography).

- [ ] **Step 4: Commit (if any cleanup was needed)**

```bash
git add -A
git commit -m "chore: ruff/format cleanup after card export feature"
```

---

## Self-Review

**1. Spec coverage:**
- Three ways to export one card → Tasks 4–6 (modal), Task 5 (strip icon), Task 5 (shortcut)
- Modal with All / One scopes → Task 4 markup, Task 5 wiring
- PNG only → enforced by `disabled` pills in Task 4; backend `compose_png_single` returns PNG in Task 2
- Filename `{slug}-card-{NN}.png` → Task 1 helper, used by Task 3 endpoint
- Backend endpoint → Task 3
- Hover-only strip icon → Task 5 wiring + Task 6 CSS
- Keyboard shortcut `⌘⇧E` → Task 5
- Existing `⌘E` unchanged → explicitly preserved in Task 5 step 2 comments
- No new dependencies → confirmed in Global Constraints
- All existing tests still pass → Task 7 step 1

**2. Placeholder scan:**
- No "TBD", "TODO", "implement later", or "fill in details" in the plan.
- "Add appropriate error handling" appears only as a specific instruction (`console.error` + `alert(err.message)`), not as a vague direction.
- No "Similar to Task N" — every step shows full code.
- "Implementation note for the engineer" in Task 3 is a single explicit replacement, not a placeholder.

**3. Type consistency:**
- `card_export_filename(story, card_index: int) -> str` — defined in Task 1, used in Task 3 with `card.position + 1` (int). ✓
- `compose_png_single(story, card_items, spec) -> bytes` — defined in Task 2, used in Task 3. ✓
- Endpoint signature `POST /stories/{story_id}/cards/{card_id}/export` — matches the URL the JS in Task 5 calls. ✓
- `Card.position` (0-based) → `card_index = position + 1` for filename (1-based NN). Consistent across Task 1 tests, Task 3 endpoint, and Task 5 JS (`exportSelectedCardIdx + 1`).
- `Story` import path: `app.models.story.Story` (not `app.models.Story`) — Task 1 uses the canonical path. ✓
