"""Card — one slide in a Story. Belongs to Story. Holds Items."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Integer
from sqlmodel import Field, SQLModel

if TYPE_CHECKING:
    pass


class Card(SQLModel, table=True):
    __tablename__ = "cards"

    id: str = Field(
        default_factory=lambda: uuid.uuid4().hex,
        primary_key=True,
        sa_column_kwargs={"nullable": False},
    )
    story_id: str = Field(
        sa_column=Column(
            ForeignKey("stories.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    position: int = Field(sa_column=Column(Integer, nullable=False))
    accent_override: int | None = Field(default=None, nullable=True)
