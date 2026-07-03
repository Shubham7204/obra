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


def test_card_export_returns_single_png(client):
    import json, re

    story_id = _seed_story_with_cards(client, n=2)
    # Get the editor page to find the card ids
    r = client.get(f"/stories/{story_id}")
    assert r.status_code == 200
    m = re.search(r"data-cards='([^']*)'", r.text)
    cards = json.loads(m.group(1))
    assert len(cards) == 2
    target_card_id = cards[1]["id"]  # second card

    r = client.post(f"/stories/{story_id}/cards/{target_card_id}/export")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png"
    cd = r.headers.get("content-disposition", "")
    assert "attachment" in cd
    m = re.search(r'filename="([^"]+\.png)"', cd)
    assert m
    assert m.group(1).endswith("_card-02.png")
    assert r.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_card_export_404_for_missing_card(client):
    story_id = _seed_story_with_cards(client, n=1)
    r = client.post(f"/stories/{story_id}/cards/nonexistent/export")
    assert r.status_code == 404


def test_card_export_404_for_missing_story(client):
    r = client.post("/stories/nonexistent/cards/whatever/export")
    assert r.status_code == 404


def test_compose_png_single_returns_png_bytes(client):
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
