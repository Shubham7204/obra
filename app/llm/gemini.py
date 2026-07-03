"""GeminiProvider — the initial LLMProvider implementation.

Uses google-genai's structured output (response_schema) to get validated JSON
back from the model. Async wrapper around the sync SDK via asyncio.to_thread
so the FastAPI event loop stays responsive.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from pydantic import ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.llm.errors import LLMAuthError, LLMInvalidOutput, LLMRateLimit, LLMUnavailable
from app.llm.provider import CardDraft, StructuredCarousel
from app.prompts.structuring_v1 import build_prompt

log = logging.getLogger(__name__)


# Map google-genai exceptions onto ours. The SDK raises a family of classes
# under google.genai.errors; we import defensively because the package shape
# has shifted between versions.
def _classify_google_error(exc: BaseException) -> Exception:
    name = type(exc).__name__
    msg = str(exc)
    if "ApiKey" in name or "Authentication" in name or "PERMISSION" in msg.upper():
        return LLMAuthError(f"Gemini auth failed: {msg}")
    if "RateLimit" in name or "RESOURCE_EXHAUSTED" in msg.upper() or "429" in msg:
        return LLMRateLimit(f"Gemini rate limit: {msg}")
    if "Unavailable" in name or "Deadline" in name or "503" in msg or "504" in msg:
        return LLMUnavailable(f"Gemini unavailable: {msg}")
    return exc  # propagate unchanged; caller will fall back


class GeminiProvider:
    name = "gemini"
    # Default model; override via GEMINI_MODEL in .env
    def __init__(self, api_key: str, model: str = "gemini-3.1-flash-lite") -> None:
        if not api_key:
            raise LLMAuthError("Gemini API key is empty")
        self._api_key = api_key
        self.model = model
        # Lazy import — keeps the module importable even if the SDK is missing
        from google import genai  # type: ignore

        self._client = genai.Client(api_key=api_key)

    async def structure_carousel(
        self,
        source_text: str,
        *,
        max_cards: int,
    ) -> list[dict]:
        system_prompt, user_prompt = build_prompt(source_text, max_cards=max_cards)
        schema = StructuredCarousel.model_json_schema()

        # The google-genai SDK is sync; run it off the event loop.
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type(LLMRateLimit),
            reraise=True,
        ):
            with attempt:
                response = await asyncio.to_thread(
                    self._generate,
                    system_prompt,
                    user_prompt,
                    schema,
                )
        return self._parse(response, max_cards=max_cards)

    def _generate(self, system_prompt: str, user_prompt: str, schema: dict) -> Any:
        from google.genai import types  # type: ignore

        try:
            return self._client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.4,
                    max_output_tokens=2048,
                ),
            )
        except Exception as exc:
            raise _classify_google_error(exc) from exc

    def _parse(self, response: Any, *, max_cards: int) -> list[dict]:
        # google-genai returns a GenerateContentResponse with .text holding the
        # JSON string when response_mime_type=application/json is set.
        text = getattr(response, "text", None)
        if not text:
            raise LLMInvalidOutput("Gemini returned an empty response")
        try:
            parsed = StructuredCarousel.model_validate_json(text)
        except ValidationError as exc:
            raise LLMInvalidOutput(f"Gemini output failed validation: {exc}") from exc
        # Already validated against max_cards shape; trim defensively.
        cards = [c.model_dump() for c in parsed.cards[:max_cards]]
        return cards
