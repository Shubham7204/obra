"""Item — one block inside a Card (eyebrow tag + headline + body)."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Integer, String, Text
from sqlmodel import Field, SQLModel

if TYPE_CHECKING:
    pass


class Item(SQLModel, table=True):
    __tablename__ = "items"

    id: str = Field(
        default_factory=lambda: uuid.uuid4().hex,
        primary_key=True,
        sa_column_kwargs={"nullable": False},
    )
    card_id: str = Field(
        sa_column=Column(
            ForeignKey("cards.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
    )
    position: int = Field(sa_column=Column(Integer, nullable=False))
    eyebrow: str = Field(default="", max_length=24, nullable=False)
    headline: str = Field(default="", max_length=120, nullable=False)
    body: str = Field(default="", sa_column=Column(Text, nullable=False))
