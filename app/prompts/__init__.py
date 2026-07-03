"""Prompt templates — versioned, one file per version.

Bumping a prompt is a new file. The current version is named explicitly
when the provider builds a request, and the resolved version is recorded on
the Story (source_prompt_version) so we can correlate drafts with prompts.
"""

from app.prompts.structuring_v1 import build_prompt, PROMPT_VERSION

__all__ = ["build_prompt", "PROMPT_VERSION"]
