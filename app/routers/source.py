"""Source router — turn pasted text into structured cards.

POST /stories/{id}/structure runs the LLM (or heuristic) and replaces the
story's cards with the result, preserving nothing because the user has
explicitly asked for a fresh draft.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlmodel import Session

from app.db import get_session
from app.llm.errors import LLMAuthError, LLMError, LLMRateLimit
from app.llm.registry import get_provider
from app.models import Card, Item, Story
from app.models.story import SourceStatus
from app.schemas import spec_for
from app.services.structuring.heuristic import structure_heuristic

router = APIRouter(prefix="/stories/{story_id}", tags=["source"])
log = logging.getLogger(__name__)


class StructureResponse(BaseModel):
    ok: bool
    provider: str
    model: str | None
    cards_count: int
    used_fallback: bool = False
    error: str | None = None


@router.post("/structure", response_model=StructureResponse)
async def structure_story(
    story_id: str,
    session: Session = Depends(get_session),
) -> StructureResponse:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    if not story.source_text or not story.source_text.strip():
        raise HTTPException(status_code=400, detail="Story has no source text to structure from")

    spec = spec_for(story.platform)

    used_fallback = False
    provider_name = "none"
    model_name: str | None = None
    cards: list[dict] = []
    error: str | None = None

    # Try the LLM provider first; fall back to heuristic on auth/rate/unavailable.
    try:
        provider = get_provider()
        provider_name = provider.name
        model_name = provider.model
        cards = await provider.structure_carousel(
            story.source_text,
            max_cards=spec.max_cards,
        )
    except (LLMAuthError, LLMRateLimit) as exc:
        log.warning("LLM unavailable (%s) — falling back to heuristic", exc)
        used_fallback = True
        error = str(exc)
    except LLMError as exc:
        log.warning("LLM error (%s) — falling back to heuristic", exc)
        used_fallback = True
        error = str(exc)
    except Exception as exc:  # provider import failed, no key, etc.
        log.warning("LLM provider not usable (%s) — falling back to heuristic", exc)
        used_fallback = True
        error = str(exc)

    if not cards:
        cards = structure_heuristic(
            story.source_text,
            max_cards=spec.max_cards,
        )
        used_fallback = True
        if not error:
            error = "Used heuristic structuring (no cards returned by LLM)"

    # Replace cards + items
    existing = session.exec(select(Card).where(Card.story_id == story_id)).scalars().all()
    for c in existing:
        session.delete(c)
    session.flush()

    for ci, card_data in enumerate(cards[: spec.max_cards]):
        card = Card(story_id=story_id, position=ci)
        session.add(card)
        session.flush()
        for ii, item in enumerate(card_data.get("items", [])):
            session.add(
                Item(
                    card_id=card.id,
                    position=ii,
                    eyebrow=(item.get("eyebrow") or "")[:24],
                    headline=(item.get("headline") or "")[:120],
                    body=item.get("body") or "",
                )
            )

    # Update story provenance
    story.source_status = SourceStatus.READY
    story.source_model = model_name or ("heuristic" if used_fallback else None)
    story.source_prompt_version = "v1"
    story.source_generated_at = datetime.now(timezone.utc)
    story.updated_at = datetime.now(timezone.utc)
    session.add(story)
    session.commit()

    return StructureResponse(
        ok=True,
        provider=provider_name,
        model=model_name,
        cards_count=len(cards),
        used_fallback=used_fallback,
        error=error,
    )
