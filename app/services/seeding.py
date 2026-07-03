"""Seeding — populate the DB with one example story on first run.

Runs from FastAPI startup, swallows errors. Idempotent: bails if any story
exists.
"""

from __future__ import annotations

import logging

from sqlmodel import Session, select

from app.db import get_engine
from app.models import Card, Item, Story
from app.models.story import Platform, SourceStatus

log = logging.getLogger(__name__)

_EXAMPLE_TITLE = "Welcome to Carousel Studio"
_EXAMPLE_SOURCE = """Carousel Studio turns long-form content into polished social carousels.

Paste a draft, a thread, or rough notes into the source panel. The app structures them into cards you can edit, restyle, and export for X, LinkedIn, or Instagram.

Every card is fully editable — tags, headlines, summaries. The structuring step is a draft, not a gate. If a card isn't right, change it. If the whole structure is off, regenerate or build manually from scratch.

Use the platform switcher in the right pane to set card and caption limits. Themes give you different visual languages; per-card accent overrides let you fine-tune.

Hit Export when you're done. The app produces a zip of PNGs for X and Instagram, or a single PDF for LinkedIn. Multi-platform stories get all three in one zip.

Keyboard shortcuts: arrow keys to move between cards, Cmd-E to export, Cmd-Shift-R to regenerate from source."""

_EXAMPLE_CAPTION = "Carousel Studio — turn long-form drafts into polished social carousels. Paste, structure, edit, export."


def seed_if_empty() -> None:
    engine = get_engine()
    with Session(engine) as session:
        existing = session.exec(select(Story).limit(1)).first()
        if existing:
            return
        story = Story(
            title=_EXAMPLE_TITLE,
            platform=Platform.X,
            source_text=_EXAMPLE_SOURCE,
            source_status=SourceStatus.READY,
            source_model="heuristic",
            source_prompt_version="v1",
            caption=_EXAMPLE_CAPTION,
            brand="CAROUSEL",
            date_mark="",
            theme_id="dark_editorial",
        )
        session.add(story)
        session.flush()

        # Six short example cards matching the welcome content
        example_items = [
            [
                ("WHAT", "Turn drafts into carousels", "Paste long-form content and the app structures it into editable cards."),
                ("HOW", "Full control, no lock-in", "Every tag, headline, and summary is editable. The draft is a starting point, not the answer."),
            ],
            [
                ("PLATFORMS", "X, LinkedIn, Instagram", "Card and caption limits set per platform. Multi-platform export ships all three in one zip."),
                ("THEMES", "Switch the visual language", "Pick a theme, override per-card accents. The structure is yours; the style is the studio's."),
            ],
            [
                ("EDIT", "Edit everything inline", "Contenteditable cards let you fix a line in place. Autosave keeps the rest in sync."),
                ("SHORTCUTS", "Arrow keys, Cmd-E, Cmd-R", "Move cards with arrows, export with Cmd-E, regenerate from source with Cmd-Shift-R."),
            ],
            [
                ("EXPORT", "PNGs for X and Instagram", "Each card is a high-resolution PNG, packaged in a zip ready to upload."),
                ("PDF", "Single PDF for LinkedIn", "LinkedIn gets a single PDF carousel document — upload as a document post."),
            ],
        ]
        for ci, items in enumerate(example_items):
            card = Card(story_id=story.id, position=ci)
            session.add(card)
            session.flush()
            for ii, (eyebrow, headline, body) in enumerate(items):
                session.add(
                    Item(
                        card_id=card.id,
                        position=ii,
                        eyebrow=eyebrow,
                        headline=headline,
                        body=body,
                    )
                )
        session.commit()
        log.info("Seeded example story %s", story.id)
