"""Stories router — CRUD + autosave. PATCH /stories/{id} is the hot path."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlmodel import Session

from app.db import get_session
from app.models import Card, Item, Story
from app.models.story import Platform, SourceStatus
from app.schemas import spec_for

router = APIRouter(prefix="/stories", tags=["stories"])


# --- Request shapes ---

class ItemPatch(BaseModel):
    id: str | None = None
    eyebrow: str = Field(default="", max_length=24)
    headline: str = Field(default="", max_length=120)
    body: str = ""


class CardPatch(BaseModel):
    id: str | None = None
    accent_override: int | None = None
    items: list[ItemPatch] = Field(default_factory=list)


class StoryPatch(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    platform: Platform | None = None
    caption: str | None = None
    brand: str | None = Field(default=None, max_length=40)
    date_mark: str | None = Field(default=None, max_length=40)
    theme_id: str | None = Field(default=None, max_length=60)
    source_text: str | None = None
    source_status: SourceStatus | None = None
    cards: list[CardPatch] | None = None


# --- Routes ---

@router.api_route("/{story_id}/delete", methods=["POST", "DELETE"], status_code=204)
def delete_story(story_id: str, session: Session = Depends(get_session)) -> None:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    session.delete(story)
    session.commit()


@router.patch("/{story_id}")
def patch_story(
    story_id: str,
    patch: StoryPatch,
    session: Session = Depends(get_session),
) -> dict:
    """Autosave entry point. Replaces the full card+item tree when `cards` is sent.

    The editor sends a complete representation on every change. This is simpler
    than a fine-grained diff and the story sizes are small (≤10 cards × 4 items).
    """
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")

    spec = spec_for(story.platform)

    # Scalars
    if patch.title is not None:
        story.title = patch.title
    if patch.platform is not None:
        story.platform = patch.platform
        spec = spec_for(patch.platform)
    if patch.caption is not None:
        if len(patch.caption) > spec.max_caption_len:
            raise HTTPException(
                status_code=400,
                detail=f"Caption exceeds {spec.label} limit of {spec.max_caption_len} chars",
            )
        story.caption = patch.caption
    if patch.brand is not None:
        story.brand = patch.brand
    if patch.date_mark is not None:
        story.date_mark = patch.date_mark
    if patch.theme_id is not None:
        story.theme_id = patch.theme_id
    if patch.source_text is not None:
        story.source_text = patch.source_text
        # If user edits source after a successful structure, mark pending so the
        # editor offers to regenerate. Don't auto-clobber existing cards.
        if story.source_status == SourceStatus.READY:
            story.source_status = SourceStatus.PENDING
        elif story.source_status == SourceStatus.NONE and patch.source_text.strip():
            story.source_status = SourceStatus.PENDING
    if patch.source_status is not None:
        story.source_status = patch.source_status

    # Cards / items — full replace
    if patch.cards is not None:
        if len(patch.cards) > spec.max_cards:
            raise HTTPException(
                status_code=400,
                detail=f"{spec.label} allows at most {spec.max_cards} cards",
            )
        # Delete existing cards (cascade removes items)
        existing = session.exec(
            select(Card).where(Card.story_id == story_id)
        ).scalars().all()
        for c in existing:
            session.delete(c)
        session.flush()

        for ci, card_patch in enumerate(patch.cards):
            card = Card(
                story_id=story_id,
                position=ci,
                accent_override=card_patch.accent_override,
            )
            session.add(card)
            session.flush()
            for ii, item_patch in enumerate(card_patch.items):
                item = Item(
                    card_id=card.id,
                    position=ii,
                    eyebrow=(item_patch.eyebrow or "")[:24],
                    headline=(item_patch.headline or "")[:120],
                    body=item_patch.body or "",
                )
                session.add(item)

    story.updated_at = datetime.now(timezone.utc)
    session.add(story)
    session.commit()
    return {"ok": True, "id": story.id}
