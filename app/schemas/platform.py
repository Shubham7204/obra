"""Per-platform constraints used across the app.

Centralized here so the editor, the export pipeline, and the LLM prompt all
read from the same source of truth. Changing LinkedIn's card cap is one edit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.models.story import Platform

ExportFormat = Literal["png_zip", "single_pdf"]


@dataclass(frozen=True, slots=True)
class PlatformSpec:
    key: Platform
    label: str
    max_cards: int
    max_caption_len: int
    export_format: ExportFormat
    card_aspect: str  # width:height — drives card dimensions in export
    accent_palette: tuple[tuple[str, str], ...]  # (start_hex, end_hex) per accent index


# Four accent palettes per platform — gives each card visual distinction
# while staying coherent. Sourced from the prototype.
_PALETTE_DARK = (
    ("#ffb454", "#ff6f91"),
    ("#2dd4bf", "#6366f1"),
    ("#a78bfa", "#f472b6"),
    ("#84cc16", "#0ea5e9"),
)

PLATFORMS: dict[Platform, PlatformSpec] = {
    Platform.X: PlatformSpec(
        key=Platform.X,
        label="X / Twitter",
        max_cards=4,
        max_caption_len=280,
        export_format="png_zip",
        card_aspect="4:5",
        accent_palette=_PALETTE_DARK,
    ),
    Platform.INSTAGRAM: PlatformSpec(
        key=Platform.INSTAGRAM,
        label="Instagram",
        max_cards=10,
        max_caption_len=2200,
        export_format="png_zip",
        card_aspect="1:1",
        accent_palette=_PALETTE_DARK,
    ),
    Platform.LINKEDIN: PlatformSpec(
        key=Platform.LINKEDIN,
        label="LinkedIn",
        max_cards=10,
        max_caption_len=3000,
        export_format="single_pdf",
        card_aspect="4:5",
        accent_palette=_PALETTE_DARK,
    ),
    Platform.MULTI: PlatformSpec(
        key=Platform.MULTI,
        label="Multi-platform",
        max_cards=10,           # upper bound; each platform's cap is enforced at export
        max_caption_len=3000,    # upper bound; each platform's cap is enforced at export
        export_format="png_zip", # export endpoint produces a multi-platform zip
        card_aspect="4:5",
        accent_palette=_PALETTE_DARK,
    ),
}


def spec_for(platform: Platform) -> PlatformSpec:
    return PLATFORMS[platform]


def palette_for(platform: Platform, accent_index: int) -> tuple[str, str]:
    spec = PLATFORMS[platform]
    return spec.accent_palette[accent_index % len(spec.accent_palette)]
