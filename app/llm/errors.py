"""LLM-specific errors. Mapped from provider SDK exceptions at the boundary."""

from __future__ import annotations


class LLMError(Exception):
    """Base class for all LLM-layer errors. Catch this in routers as a fallback."""


class LLMAuthError(LLMError):
    """Key missing, invalid, or insufficient permissions."""


class LLMRateLimit(LLMError):
    """Provider is throttling us. Transient — retryable."""


class LLMUnavailable(LLMError):
    """Network down, provider 5xx, timeout. Transient — retryable."""


class LLMInvalidOutput(LLMError):
    """Provider returned something we couldn't parse. Not retryable on its own."""
