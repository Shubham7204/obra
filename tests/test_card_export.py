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
