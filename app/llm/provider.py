"""LLMProvider protocol + the StructuredCarousel output shape.

The contract that every provider must honor. Providers are free to engineer
their own prompts and use their own structured-output features; the editor
and routers only see what's in this file.
"""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, Field


class ItemDraft(BaseModel):
    eyebrow: str = Field(default="", max_length=24)
    headline: str = Field(default="", max_length=120)
    body: str = Field(default="")


class CardDraft(BaseModel):
    items: list[ItemDraft] = Field(default_factory=list)


class StructuredCarousel(BaseModel):
    cards: list[CardDraft] = Field(default_factory=list)


class LLMProvider(Protocol):
    name: str
    model: str

    async def structure_carousel(
        self,
        source_text: str,
        *,
        max_cards: int,
    ) -> list[dict]:
        """Return a list of card dicts in editor shape: [{'items': [...]}, ...].

        Each item dict has keys: eyebrow, headline, body. The provider is
        responsible for prompt design, output validation, and retry policy
        for transient errors. Permanent errors (auth, bad output) propagate
        as LLMError subclasses and the router falls back to the heuristic.
        """
        ...
