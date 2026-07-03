"""Story — the top-level entity. One Story = one post on one platform (or multi)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import Column, DateTime, Enum, String, Text, func
from sqlmodel import Field, SQLModel

if TYPE_CHECKING:
    pass


class Platform(str, enum.Enum):
    X = "x"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"
    MULTI = "multi"


class SourceStatus(str, enum.Enum):
    NONE = "none"            # no source_text, manual build
    PENDING = "pending"      # source added, structure not yet run
    READY = "ready"          # cards were generated from source
    ERROR = "error"          # last structuring attempt failed; source preserved


class Story(SQLModel, table=True):
    __tablename__ = "stories"

    id: str = Field(
        default_factory=lambda: uuid.uuid4().hex,
        primary_key=True,
        index=True,
        sa_column_kwargs={"nullable": False},
    )
    title: str = Field(default="Untitled story", max_length=200, nullable=False)
    source_text: str | None = Field(default=None, sa_column=Column(Text, nullable=True))
    source_status: SourceStatus = Field(
        default=SourceStatus.NONE,
        sa_column=Column(Enum(SourceStatus, name="source_status"), nullable=False),
    )
    source_model: str | None = Field(default=None, max_length=120, nullable=True)
    source_prompt_version: str | None = Field(default=None, max_length=40, nullable=True)
    source_generated_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )

    platform: Platform = Field(
        default=Platform.X,
        sa_column=Column(Enum(Platform, name="platform"), nullable=False),
    )
    caption: str = Field(default="", max_length=4000, nullable=False)
    brand: str = Field(default="", max_length=40, nullable=False)
    date_mark: str = Field(default="", max_length=40, nullable=False)
    theme_id: str = Field(default="dark_editorial", max_length=60, nullable=False)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), server_default=func.now(), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(
            DateTime(timezone=True),
            server_default=func.now(),
            onupdate=func.now(),
            nullable=False,
        ),
    )
