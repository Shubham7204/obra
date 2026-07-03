"""SQLModel table models.

Each model in its own file under this package. Importing the package registers
every model with SQLModel.metadata via the side-effect of class definition.

The data model is documented in app/schemas/data_model.md (TODO when we add it).
For now: Story → Cards → Items. Source text and AI provenance live on Story.
"""

from app.models.card import Card
from app.models.item import Item
from app.models.story import Story

__all__ = ["Story", "Card", "Item"]
