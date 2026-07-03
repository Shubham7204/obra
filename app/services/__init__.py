"""Services layer — domain logic, framework-agnostic.

Subpackages:
  - structuring/: text-to-cards (LLM + heuristic)
  - rendering/: card HTML → PNG/PDF
  - seeding.py: first-run example data
"""

from app.services import rendering, seeding, structuring

__all__ = ["rendering", "seeding", "structuring"]
