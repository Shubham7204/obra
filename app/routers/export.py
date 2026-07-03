"""Export router — produces zip of PNGs or a single PDF for a Story.

Endpoint: POST /stories/{id}/export?platform=...
The platform query is optional and defaults to the story's stored platform.
For multi-platform stories the endpoint returns a zip containing one
sub-folder per target.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlmodel import Session

from app.db import get_session
from app.models import Card, Item, Story
from app.models.story import Platform
from app.schemas import spec_for

router = APIRouter(prefix="/stories/{story_id}", tags=["export"])


def _load_story_with_cards(session: Session, story_id: str) -> tuple[Story, list[tuple[Card, list[Item]]]]:
    story = session.get(Story, story_id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    from sqlalchemy import select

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
    return story, [(c, items_by_card.get(c.id, [])) for c in cards]


def _export_targets(story: Story, requested: Platform | None) -> list[Platform]:
    """Resolve the list of platforms to export for a single zip."""
    if requested is not None:
        return [requested]
    if story.platform == Platform.MULTI:
        return [Platform.X, Platform.INSTAGRAM, Platform.LINKEDIN]
    return [story.platform]


@router.post("/export")
def export_story(
    story_id: str,
    platform: Platform | None = Query(default=None),
    session: Session = Depends(get_session),
) -> Response:
    story, card_items = _load_story_with_cards(session, story_id)
    targets = _export_targets(story, platform)

    # Each target produces its own artifact (PNG zip or single PDF). For
    # single-platform stories the response IS that artifact; for multi we
    # wrap them in a single zip.
    artifacts: dict[str, bytes] = {}
    for target in targets:
        spec = spec_for(target)
        # Truncate to platform cap
        capped = card_items[: spec.max_cards]
        if not capped:
            continue
        if spec.export_format == "png_zip":
            artifacts[target.value] = __import__("app.services.rendering", fromlist=["compose_png_zip"]).compose_png_zip(
                story, capped, spec
            )
        else:  # single_pdf
            artifacts[target.value] = __import__("app.services.rendering", fromlist=["compose_pdf"]).compose_pdf(
                story, capped, spec
            )

    if not artifacts:
        raise HTTPException(status_code=400, detail="Story has no cards to export")

    if len(artifacts) == 1:
        # Single artifact — return it directly with the right content type
        only_key, only_bytes = next(iter(artifacts.items()))
        spec = spec_for(Platform(only_key))
        if spec.export_format == "png_zip":
            return StreamingResponse(
                io.BytesIO(only_bytes),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{story.title or "carousel"}.zip"'},
            )
        return Response(
            content=only_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{story.title or "carousel"}.pdf"'},
        )

    # Multi — wrap in a single zip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for key, data in artifacts.items():
            zf.writestr(f"{key}/", "")
            spec = spec_for(Platform(key))
            ext = ".zip" if spec.export_format == "png_zip" else ".pdf"
            zf.writestr(f"{key}/carousel{ext}", data)
    return StreamingResponse(
        io.BytesIO(buf.getvalue()),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{(story.title or "carousel")}_multi.zip"'},
    )
