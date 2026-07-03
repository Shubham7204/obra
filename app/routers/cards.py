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
