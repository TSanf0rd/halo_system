"""Pydantic models for the memory system.

Defines the data structures used by the memory store and
the LLM-driven memory extraction pipeline.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MemoryRecord(BaseModel):
    """A single memory record stored in the database.

    Attributes:
        id: Auto-incremented primary key.
        category: Semantic category (e.g. ``"preference"``,
            ``"relationship"``, ``"routine"``).
        key: Short identifier within the category.
        value: The memory content.
        confidence: Confidence score (0.0 – 1.0).
        source_count: Number of conversations that
            contributed to this memory.
        created_at: When the record was first created.
        updated_at: When the record was last modified.
    """

    id: int
    category: str
    key: str
    value: str
    confidence: float = 0.5
    source_count: int = 1
    created_at: datetime | None = None
    updated_at: datetime | None = None


class MemoryFact(BaseModel):
    """A single fact extracted by the LLM for memory storage.

    Attributes:
        category: Semantic category.
        confidence: Confidence score (0.0 – 1.0).
        key: Short identifier.
        value: The fact content.
    """

    category: str
    confidence: float
    key: str
    value: str


class MemoryFactResponse(BaseModel):
    """LLM response containing extracted memory facts.

    Attributes:
        facts: List of extracted facts.
    """

    facts: list[MemoryFact] = Field(default_factory=list)


class MemoryAction(BaseModel):
    """A single action to apply to the memory store.

    Attributes:
        action: The operation type.
        category: Target category.
        confidence: Confidence score.
        key: Target key.
        new_value: New value for ADD/UPDATE, None for DELETE/NOOP.
        reasoning: Why this action was chosen.
        target_memory_id: ID of the existing record for
            UPDATE/DELETE, None for ADD/NOOP.
    """

    action: Literal["ADD", "UPDATE", "DELETE", "NOOP"]
    category: str
    confidence: float = 0.5
    key: str
    new_value: str | None = None
    reasoning: str = ""
    target_memory_id: int | None = None


class MemoryActionResponse(BaseModel):
    """LLM response containing memory actions.

    Attributes:
        actions: List of memory actions to apply.
    """

    actions: list[MemoryAction] = Field(default_factory=list)
