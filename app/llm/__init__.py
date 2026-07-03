"""LLM module — provider interface, errors, registry."""

from app.llm.errors import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMRateLimit,
    LLMUnavailable,
)
from app.llm.provider import LLMProvider, StructuredCarousel, CardDraft, ItemDraft
from app.llm.registry import get_provider, register_provider

__all__ = [
    "LLMProvider",
    "StructuredCarousel",
    "CardDraft",
    "ItemDraft",
    "get_provider",
    "register_provider",
    "LLMError",
    "LLMAuthError",
    "LLMRateLimit",
    "LLMInvalidOutput",
    "LLMUnavailable",
]
