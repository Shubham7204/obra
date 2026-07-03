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
