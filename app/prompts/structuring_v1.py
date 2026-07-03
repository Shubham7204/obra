"""Structuring prompt v1.

Tells the model exactly what to produce and what the constraints are.
The output is constrained by the StructuredCarousel JSON schema at the
Gemini call, so the prompt just needs to set intent and tone — the schema
enforces shape.

Constraints enforced by the schema (do not duplicate in the prompt — keep
the prompt lean):
  - Item.eyebrow ≤ 24 chars
  - Item.headline ≤ 120 chars
  - Card.items: 1..N
  - StructuredCarousel.cards: list[CardDraft]

Constraints enforced by the prompt (model is the only thing that can hold
these):
  - respect max_cards
  - paraphrase source; do not fabricate
  - 2-3 short items per card works best
"""

from __future__ import annotations

PROMPT_VERSION = "v1"


SYSTEM_PROMPT = """You turn long-form content into social media carousels.

You will receive source text (a draft article, notes, or a thread) and must
return a structured carousel of up to {max_cards} cards.

Each card contains 1–4 items. Each item has three short fields:
- eyebrow: a 1-3 word tag in ALL CAPS (e.g. "AI RACE", "POLICY", "INFRA")
- headline: a 7-12 word summary of the item
- body: a 1-2 sentence explanation in plain prose

Hard rules:
1. Paraphrase the source — never invent facts, numbers, or quotes.
2. Every item must be grounded in the source. If a fact is uncertain, drop it.
3. Headlines should hook; bodies should explain. No clickbait.
4. Eyebrows are short tags, not full sentences. ALL CAPS.
5. Aim for 2-3 items per card; rarely 1, never more than 4.
6. If the source is short, return one card with the source as a single body.
7. If the source is empty, return an empty cards list.
8. Output is JSON only — no prose, no markdown fences.
""".strip()


USER_PROMPT_TEMPLATE = """Source text:

\"\"\"
{source}
\"\"\"

Produce up to {max_cards} cards. Use the source as the only source of truth.
"""


def build_prompt(source_text: str, *, max_cards: int) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) for the Gemini call."""
    system = SYSTEM_PROMPT.format(max_cards=max_cards)
    user = USER_PROMPT_TEMPLATE.format(source=source_text.strip(), max_cards=max_cards)
    return system, user
