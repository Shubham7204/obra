"""Provider registry.

`get_provider()` returns a process-level singleton. Provider construction is
lazy and silent on auth failures — the registry logs a warning and raises
LLMAuthError; the router catches that and falls back to the heuristic.

To add a new provider:
    1. Implement it in app/llm/<name>.py with a class exposing `.name`, `.model`,
       and an async `.structure_carousel(source_text, *, max_cards)` method.
    2. Add it to PROVIDERS below.
    3. Set LLM_PROVIDER=<name> in the environment.
"""

from __future__ import annotations

import logging
from typing import Callable

from app.llm.errors import LLMAuthError, LLMUnavailable
from app.llm.provider import LLMProvider
from app.settings import get_settings

log = logging.getLogger(__name__)

PROVIDERS: dict[str, Callable[[], LLMProvider]] = {}

_singleton: LLMProvider | None = None


def register_provider(name: str, factory: Callable[[], LLMProvider]) -> None:
    PROVIDERS[name] = factory


def get_provider() -> LLMProvider:
    """Return the configured provider. Cached after first call.

    Raises LLMAuthError if the provider is configured but unusable.
    Raises LLMUnavailable if the provider name is unknown.
    """
    global _singleton
    if _singleton is not None:
        return _singleton

    settings = get_settings()
    name = settings.llm_provider.lower()
    factory = PROVIDERS.get(name)
    if factory is None:
        raise LLMUnavailable(f"Unknown LLM provider: {name!r}")
    try:
        provider = factory()
    except LLMAuthError:
        raise
    except Exception as exc:
        raise LLMUnavailable(f"Failed to initialise {name} provider: {exc}") from exc
    _singleton = provider
    log.info("LLM provider initialised: %s (%s)", provider.name, provider.model)
    return _singleton


# --- Built-in providers ---
# Importing here avoids a circular import (gemini.py imports settings + errors).
try:
    from app.llm.gemini import GeminiProvider

    def _make_gemini() -> LLMProvider:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise LLMAuthError("GEMINI_API_KEY is not set")
        return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)

    register_provider("gemini", _make_gemini)
except ImportError:  # google-genai not installed
    log.warning("google-genai SDK not installed — GeminiProvider unavailable")
