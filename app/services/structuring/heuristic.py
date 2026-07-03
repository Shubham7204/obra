"""Heuristic structuring — the fallback that always works.

Used when no LLM key is configured, the provider errors, or the user clicks
"Use heuristic." Lives in app/services/structuring/ so it can be improved
independently of the LLM module.

The algorithm is intentionally simple and predictable:
  1. Split source into blocks on blank lines.
  2. Drop blocks that are too short (< 12 words).
  3. For each block: first sentence → headline, rest → body.
  4. Eyebrow = first 2-3 words of the headline, uppercased.
  5. Group into cards of 2-3 items.
"""

from __future__ import annotations

import re

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"\S+")


def structure_heuristic(source_text: str, *, max_cards: int) -> list[dict]:
    text = (source_text or "").strip()
    if not text:
        return []

    # 1. Blocks on blank lines
    raw_blocks = re.split(r"\n\s*\n", text)
    blocks: list[str] = []

    for block in raw_blocks:
        block = block.strip()
        if not block:
            continue
        # Drop very short fragments
        word_count = len(_WORD.findall(block))
        if word_count < 12:
            continue
        blocks.append(block)

    if not blocks:
        # Source had no clear blocks — treat the whole thing as one block
        blocks = [text]

    # 2. Build items
    items: list[dict] = []
    for block in blocks:  # process all blocks, no artificial cap
        sentences = _SENTENCE_SPLIT.split(block, maxsplit=1)
        if not sentences:
            continue
        headline = _clean(sentences[0])
        body = _clean(sentences[1]) if len(sentences) > 1 else ""
        eyebrow_words = headline.split()[:2]
        eyebrow = " ".join(eyebrow_words).upper()[:24]
        items.append({"eyebrow": eyebrow, "headline": headline[:120], "body": body})

    if not items:
        return []

    # 3. Group into cards of 2-3 items (first card may have 1-2 to absorb the remainder)
    cards: list[dict] = []
    i = 0
    while i < len(items):
        # Cycle through 3, 2, 3, 2, ... so we don't end on a lone item
        # Cap total cards at max_cards if needed, but process all items
        if len(cards) >= max_cards and i < len(items):
            # Merge remaining items into last card
            if cards:
                cards[-1]["items"].extend(items[i:])
            else:
                cards.append({"items": items[i:]})
            break
        want = 3 if (i + 3) <= len(items) else min(2, len(items) - i)
        if want <= 0:
            break
        chunk = items[i : i + want]
        i += want
        cards.append({"items": chunk})
    return cards


def _clean(s: str) -> str:
    # Collapse whitespace, drop surrounding quotes
    s = re.sub(r"\s+", " ", s).strip()
    s = s.strip('"\'`')
    return s
