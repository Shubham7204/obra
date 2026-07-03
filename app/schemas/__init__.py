"""Pydantic schemas — request and response shapes for the HTTP layer.

Kept separate from app.models (persistence) so the wire format can evolve
without forcing a migration, and so internal-only fields never leak to the
frontend.
"""

from app.schemas.platform import PLATFORMS, PlatformSpec, spec_for, palette_for

__all__ = ["PLATFORMS", "PlatformSpec", "spec_for", "palette_for"]
