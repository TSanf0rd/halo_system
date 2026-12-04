"""Pydantic models for LLM event extraction.

Defines the structured output schema for Gemini extraction and the
validated event representation used by the calendar sync stage.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# LLM response schema (Gemini structured output)
# ---------------------------------------------------------------------------


class LLMResponseEvent(BaseModel):
    """Schema for a single event in Gemini's structured JSON response.

    Uses ``str | None`` for optional fields because Gemini's
    ``response_schema`` does not support true optionals.  Attendees and
    assumptions are comma-separated strings (split during conversion).
    """

    title: str
    start_time: str
    end_time: str | None = None
    location: str | None = None
    attendees: str | None = None
    confidence: str = "medium"
    reasoning: str = ""
    assumptions: str | None = None
    action: str = "create"
    existing_event_id: str | None = None


class LLMResponseSchema(BaseModel):
    """Top-level schema for Gemini's extraction response."""

    events: list[LLMResponseEvent] = Field(default_factory=list)
    summary: str = ""


# ---------------------------------------------------------------------------
# Internal pipeline models
# ---------------------------------------------------------------------------


class ExtractedEvent(BaseModel):
    """An event extracted from a conversation by the LLM.

    This is the pipeline's internal representation after parsing the LLM
    response.  Lists are used for attendees and assumptions (converted
    from the comma-separated strings in the LLM response).
    """

    title: str
    start_time: str
    end_time: str | None = None
    location: str | None = None
    attendees: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    reasoning: str = ""
    assumptions: list[str] = Field(default_factory=list)
    action: Literal["create", "update", "delete"] = "create"
    existing_event_id: int | None = None


class ExtractionResult(BaseModel):
    """Aggregated result from the LLM extraction call.

    Attributes:
        events: List of extracted events.
        summary: LLM-generated summary of the extraction.
        usage_metadata: Token usage data from the API call.
    """

    events: list[ExtractedEvent] = Field(default_factory=list)
    summary: str = ""
    usage_metadata: list = Field(default_factory=list)


class ValidatedEvent(BaseModel):
    """An extracted event with parsed and validated datetime fields.

    Produced by :meth:`GeminiClient.validate_events` after successfully
    parsing the ISO 8601 strings into proper ``datetime`` objects.
    """

    title: str
    start_datetime: datetime
    end_datetime: datetime
    location: str | None = None
    attendees: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    reasoning: str = ""
    assumptions: list[str] = Field(default_factory=list)
    action: Literal["create", "update", "delete"] = "create"
    existing_event_id: int | None = None

    @classmethod
    def from_extracted(
        cls,
        event: ExtractedEvent,
        current_datetime: datetime,
    ) -> ValidatedEvent:
        """Create a validated event from an extracted event.

        Parses ISO 8601 time strings and applies a default 1-hour
        duration when ``end_time`` is missing.

        Args:
            event: The extracted event to validate.
            current_datetime: Current datetime for context.

        Returns:
            A validated event with proper datetime objects.

        Raises:
            ValueError: If ``start_time`` cannot be parsed.
        """
        start_dt = datetime.fromisoformat(event.start_time)

        if event.end_time:
            end_dt = datetime.fromisoformat(event.end_time)
        else:
            end_dt = start_dt + timedelta(hours=1)

        return cls(
            title=event.title,
            start_datetime=start_dt,
            end_datetime=end_dt,
            location=event.location,
            attendees=list(event.attendees),
            confidence=event.confidence,
            reasoning=event.reasoning,
            assumptions=list(event.assumptions),
            action=event.action,
            existing_event_id=event.existing_event_id,
        )
