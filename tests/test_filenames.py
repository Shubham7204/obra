"""Filename helper tests."""

from __future__ import annotations

from datetime import datetime, timezone

from app.models.story import Platform, SourceStatus, Story
from app.services.filenames import card_export_filename


def _make_story(title: str = "AI race 2026", date_mark: str = "W27") -> Story:
    return Story(
        id="abc123",
        title=title,
        platform=Platform.X,
        source_status=SourceStatus.NONE,
        date_mark=date_mark,
    )


def test_basic_slug():
    s = _make_story()
    assert card_export_filename(s, 1) == "ai-race-2026-w27_card-01.png"


def test_zero_pads_index():
    s = _make_story()
    assert card_export_filename(s, 9) == "ai-race-2026-w27_card-09.png"


def test_no_date_mark_falls_back_to_title_only():
    s = _make_story(date_mark="")
    assert card_export_filename(s, 3) == "ai-race-2026_card-03.png"


def test_special_chars_stripped():
    s = _make_story(title="AI/ML: what's next?!", date_mark="")
    # Each non-alnum run collapses to a single dash; trim leading/trailing dashes.
    assert card_export_filename(s, 1) == "ai-ml-what-s-next_card-01.png"


def test_empty_title_becomes_untitled():
    s = _make_story(title="", date_mark="")
    assert card_export_filename(s, 1) == "untitled_card-01.png"


def test_handles_unicode_letters():
    s = _make_story(title="Café résumé", date_mark="")
    # \w matches unicode by default in Python, so non-ASCII letters survive.
    name = card_export_filename(s, 1)
    assert name.endswith("_card-01.png")
    assert "caf" in name  # case-folded
