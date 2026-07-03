"""Smoke tests for the scaffold step.

These don't exercise much — they verify the app imports, settings load, the
DB engine builds, and the page routes don't 500. Full coverage comes in
later tasks.
"""

from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Use a temp file DB for tests — :memory: doesn't share state across
# connections, which is the most common foot-gun in SQLAlchemy + SQLite tests.
os.environ["DATABASE_URL"] = "sqlite:///./data/test_carousel.db"
os.environ["GEMINI_API_KEY"] = ""  # heuristic path


@pytest.fixture(autouse=True)
def _clean_db():
    """Reset the DB file between tests so they don't see each other's data."""
    db_path = Path("./data/test_carousel.db")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    yield
    if db_path.exists():
        db_path.unlink()


@pytest.fixture
def client():
    from app.db import init_db, reset_engine
    from app.main import create_app

    reset_engine()  # engine may have been built against the previous test's URL
    init_db()
    app = create_app()
    with TestClient(app) as c:
        yield c
    reset_engine()  # release the file lock on Windows so teardown can unlink it


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.text == "ok"


def test_index_renders(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Carousel Studio" in r.text
    assert "Stories" in r.text


def test_create_story_redirects(client):
    r = client.post("/stories/new", data={"title": "Test", "platform": "x"}, follow_redirects=False)
    assert r.status_code == 303
    assert "/stories/" in r.headers["location"]


def test_editor_renders(client):
    # Create a story first
    r = client.post("/stories/new", data={"title": "Editor test"}, follow_redirects=False)
    story_id = r.headers["location"].rsplit("/", 1)[-1]
    r = client.get(f"/stories/{story_id}")
    assert r.status_code == 200
    assert "Editor test" in r.text


def test_settings_load():
    from app.settings import get_settings
    s = get_settings()
    assert s.llm_provider == "gemini"
    assert s.gemini_model == "gemini-3.1-flash-lite"
    assert s.is_sqlite is True


def test_heuristic_structures_short_text():
    from app.services.structuring import structure_heuristic
    text = (
        "OpenAI released GPT-5 today. It has improved reasoning and faster tool use.\n\n"
        "Anthropic is responding with Mythos 5. Industry leaders are taking notice.\n\n"
        "Google is rationing compute. Even the biggest labs are hitting inference ceilings."
    )
    cards = structure_heuristic(text, max_cards=4)
    assert 1 <= len(cards) <= 4
    assert all("items" in c for c in cards)
    flat = [it for c in cards for it in c["items"]]
    assert all(it["headline"] for it in flat)


def test_heuristic_empty_source():
    from app.services.structuring import structure_heuristic
    assert structure_heuristic("", max_cards=4) == []


def test_autosave_round_trip(client):
    r = client.post(
        "/stories/new",
        data={"title": "Autosave Round Trip", "platform": "instagram"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    story_id = r.headers["location"].rsplit("/", 1)[-1]

    patch_payload = {
        "title": "Autosave Round Trip",
        "platform": "linkedin",
        "cards": [
            {"items": [{"eyebrow": "Lead", "headline": "First", "body": "One"}]},
            {"items": [
                {"eyebrow": "Lead", "headline": "Second", "body": "Two"},
                {"eyebrow": "Lead", "headline": "Third", "body": "Three"},
            ]},
        ],
    }
    r = client.patch(f"/stories/{story_id}", json=patch_payload)
    assert r.status_code == 200

    r = client.get(f"/stories/{story_id}")
    assert r.status_code == 200
    assert "Autosave Round Trip" in r.text
    assert 'data-platform="linkedin"' in r.text
    assert 'data-max-cards="10"' in r.text

    match = re.search(r"data-cards='([^']*)'", r.text)
    assert match
    cards = json.loads(match.group(1))
    assert len(cards) == 2
    assert sum(len(c["items"]) for c in cards) == 3


def test_export_returns_valid_png_zip(client):
    r = client.post(
        "/stories/new",
        data={"title": "Export PNG Zip", "platform": "x"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    story_id = r.headers["location"].rsplit("/", 1)[-1]

    patch_payload = {
        "cards": [
            {"items": [{"eyebrow": "Lead", "headline": "One", "body": "First"}]},
            {"items": [{"eyebrow": "Lead", "headline": "Two", "body": "Second"}]},
        ],
    }
    r = client.patch(f"/stories/{story_id}", json=patch_payload)
    assert r.status_code == 200

    r = client.post(f"/stories/{story_id}/export")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/zip")
    assert zipfile.is_zipfile(io.BytesIO(r.content))

    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        png_names = [name for name in zf.namelist() if name.endswith(".png")]
        assert png_names, "Expected PNG entries in the export zip"
        png_data = zf.read(png_names[0])
        assert png_data.startswith(b"\x89PNG\r\n\x1a\n")


def test_structure_falls_back_to_heuristic_when_no_api_key(client):
    r = client.post(
        "/stories/new",
        data={"title": "Heuristic Fallback"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    story_id = r.headers["location"].rsplit("/", 1)[-1]

    source_text = (
        "OpenAI announced a new release. It improves reasoning and long-form ability.\n\n"
        "Anthropic responded with a different model. Teams are testing it.\n\n"
        "Many users are watching how the ecosystem adapts."
    )
    r = client.patch(f"/stories/{story_id}", json={"source_text": source_text})
    assert r.status_code == 200

    r = client.post(f"/stories/{story_id}/structure")
    assert r.status_code == 200
    payload = r.json()
    assert payload["used_fallback"] is True
    assert payload["cards_count"] >= 1

    r = client.get(f"/stories/{story_id}")
    assert r.status_code == 200
    match = re.search(r"data-cards='([^']*)'", r.text)
    assert match
    cards = json.loads(match.group(1))
    assert len(cards) >= 1
