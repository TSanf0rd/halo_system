"""Gemini LLM client for the scheduling pipeline.

Wraps the ``google-genai`` SDK to provide structured JSON extraction
of calendar events from conversation transcripts.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime

from google import genai
from google.genai import types as genai_types

from scheduling.exceptions import ExtractionError, MalformedResponseError
from scheduling.models.extraction import (
    ExtractedEvent,
    ExtractionResult,
    LLMResponseSchema,
    ValidatedEvent,
)
from scheduling.prompts import build_system_prompt, build_user_prompt

logger = logging.getLogger(__name__)


@dataclass
class LLMCallResult:
    """Raw result from a single Gemini API call.

    Attributes:
        text: The response text from the model.
        usage: Token usage metadata.
    """

    text: str
    usage: dict | None = None


class GeminiClient:
    """High-level Gemini client for event extraction.

    Wraps :class:`google.genai.Client` and provides structured JSON
    output with Pydantic schema validation.  Retries once on malformed
    responses.

    Args:
        api_key: Gemini API key.
        model: Model identifier (default ``"gemini-3.8-flash"``).
    """

    def __init__(self, api_key: str, model: str = "gemini-3.8-flash") -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    def extract_events(
        self,
        transcript_text: str,
        owner_name: str,
        current_datetime: datetime,
        calendar_context: str = "",
        memory_context: str = "",
    ) -> ExtractionResult:
        """Extract calendar events from a transcript via Gemini.

        Builds system and user prompts, calls the API with structured
        JSON output, and parses the response into an
        :class:`ExtractionResult`.  Retries once on malformed response.

        Args:
            transcript_text: The formatted transcript string.
            owner_name: Display name of the calendar owner.
            current_datetime: Current datetime for resolving relative
                time references.
            calendar_context: Pre-formatted calendar context.
            memory_context: Pre-formatted memory context.

        Returns:
            An :class:`ExtractionResult` with extracted events.

        Raises:
            ExtractionError: If extraction fails after retry.
        """
        system_prompt = build_system_prompt(
            owner_name=owner_name,
            current_datetime=current_datetime,
            calendar_context=calendar_context,
            memory_context=memory_context,
        )
        user_prompt = build_user_prompt(transcript_text)

        config = genai_types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=LLMResponseSchema,
        )

        # First attempt.
        try:
            result = self._call_api(user_prompt, config)
            return self._parse_response(result.text)
        except MalformedResponseError as exc:
            logger.warning("Malformed response, retrying: %s", exc)

        # Retry once.
        try:
            result = self._call_api(user_prompt, config)
            return self._parse_response(result.text)
        except MalformedResponseError as exc:
            raise ExtractionError(
                f"Extraction failed after retry: {exc}"
            ) from exc

    def validate_events(
        self,
        result: ExtractionResult,
        current_datetime: datetime,
    ) -> list[ValidatedEvent]:
        """Validate extracted events by parsing datetime strings.

        Events that fail validation are logged and skipped.

        Args:
            result: The extraction result to validate.
            current_datetime: Current datetime for context.

        Returns:
            List of validated events in extraction order.
        """
        validated: list[ValidatedEvent] = []
        for event in result.events:
            try:
                v = ValidatedEvent.from_extracted(event, current_datetime)
                validated.append(v)
            except (ValueError, TypeError) as exc:
                logger.warning(
                    "Skipping event '%s': validation failed: %s",
                    event.title,
                    exc,
                )
        return validated

    def _call_api(
        self,
        user_prompt: str,
        config: genai_types.GenerateContentConfig,
    ) -> LLMCallResult:
        """Make a single Gemini API call.

        Args:
            user_prompt: The user message content.
            config: Generation configuration.

        Returns:
            An :class:`LLMCallResult` with the response text and usage.
        """
        response = self._client.models.generate_content(
            model=self._model,
            contents=user_prompt,
            config=config,
        )
        return LLMCallResult(
            text=response.text,
            usage=getattr(response, "usage_metadata", None),
        )

    def _parse_response(self, raw_text: str) -> ExtractionResult:
        """Parse a raw JSON response into an ExtractionResult.

        Args:
            raw_text: The JSON string from Gemini.

        Returns:
            An :class:`ExtractionResult`.

        Raises:
            MalformedResponseError: If the JSON is invalid or does
                not conform to the expected schema.
        """
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise MalformedResponseError(
                f"Invalid JSON: {exc}",
                raw_response=raw_text,
            ) from exc

        try:
            schema = LLMResponseSchema.model_validate(data)
        except Exception as exc:
            raise MalformedResponseError(
                f"Schema validation failed: {exc}",
                raw_response=raw_text,
            ) from exc

        # Convert LLM response events to internal ExtractedEvent format.
        events: list[ExtractedEvent] = []
        for ev in schema.events:
            events.append(self._convert_event(ev))

        usage = []
        return ExtractionResult(
            events=events,
            summary=schema.summary,
            usage_metadata=usage,
        )

    @staticmethod
    def _convert_event(event_data) -> ExtractedEvent:
        """Convert an LLM response event to an ExtractedEvent.

        Splits comma-separated attendees and assumptions into lists.

        Args:
            event_data: An :class:`LLMResponseEvent` instance.

        Returns:
            An :class:`ExtractedEvent`.
        """
        attendees = []
        if event_data.attendees:
            attendees = [a.strip() for a in event_data.attendees.split(",") if a.strip()]

        assumptions = []
        if event_data.assumptions:
            assumptions = [a.strip() for a in event_data.assumptions.split(",") if a.strip()]

        existing_id = None
        if event_data.existing_event_id:
            try:
                existing_id = int(event_data.existing_event_id)
            except (ValueError, TypeError):
                existing_id = None

        confidence = event_data.confidence
        if confidence not in ("high", "medium", "low"):
            confidence = "medium"

        action = event_data.action
        if action not in ("create", "update", "delete"):
            action = "create"

        return ExtractedEvent(
            title=event_data.title,
            start_time=event_data.start_time,
            end_time=event_data.end_time,
            location=event_data.location,
            attendees=attendees,
            confidence=confidence,
            reasoning=event_data.reasoning,
            assumptions=assumptions,
            action=action,
            existing_event_id=existing_id,
        )
