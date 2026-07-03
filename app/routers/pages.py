"""Pages router — server-renders HTML for / and /stories/{id}."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlmodel import Session

from app.db import get_session
from app.models import Card, Item, Story
from app.schemas import spec_for
from app.schemas.platform import PLATFORMS

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index(request: Request, session: Session = Depends(get_session)) -> HTMLResponse:
    # `scalars()` returns model instances, not Row tuples (SQLAlchemy 2.x default).
    stories = session.exec(
        select(Story).order_by(Story.updated_at.desc())
    ).scalars().all()
    templates = request.app.state.templates
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "stories": stories,
            "platform_specs": {p.value: s for p, s in PLATFORMS.items()},
        },
    )


@router.post("/stories/new", response_class=RedirectResponse)
def new_story(
    request: Request,
    title: str = Form(default="Untitled story"),
    platform: str = Form(default="x"),
    session: Session = Depends(get_session),
) -> RedirectResponse:
    from app.models.story import Platform, SourceStatus

    try:
        platform_enum = Platform(platform)
    except ValueError:
        platform_enum = Platform.X

    story = Story(
        title=title or "Untitled story",
        platform=platform_enum,
        source_status=SourceStatus.NONE,
    )
    session.add(story)
    # Flush so the story row has an id before we insert cards that FK-reference it.
    session.flush()

    # Start with one empty card containing one empty item — manual mode is the
    # default. AI mode replaces these when the user runs structure.
    card = Card(story_id=story.id, position=0)
    session.add(card)
    session.flush()
    item = Item(card_id=card.id, position=0, eyebrow="", headline="", body="")
    session.add(item)
    session.commit()
    session.refresh(story)
    return RedirectResponse(url=f"/stories/{story.id}", status_code=303)


@router.get("/stories/{story_id}", response_class=HTMLResponse)
def editor(
    story_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> HTMLResponse:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")

    # Load cards + items in one round-trip, ordered.
    cards = session.exec(
        select(Card).where(Card.story_id == story_id).order_by(Card.position)
    ).scalars().all()
    card_ids = [c.id for c in cards]
    items_by_card: dict[str, list[Item]] = {c.id: [] for c in cards}
    if card_ids:
        items = session.exec(
            select(Item).where(Item.card_id.in_(card_ids)).order_by(Item.position)
        ).scalars().all()
        for it in items:
            items_by_card.setdefault(it.card_id, []).append(it)

    spec = spec_for(story.platform)

    templates = request.app.state.templates
    return templates.TemplateResponse(
        request,
        "editor.html",
        {
            "story": story,
            "cards": cards,
            "items_by_card": items_by_card,
            "spec": spec,
            "max_caption_len": spec.max_caption_len,
            "platform_specs": {p.value: s for p, s in PLATFORMS.items()},
        },
    )
