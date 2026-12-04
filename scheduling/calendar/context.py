"""Calendar context retrieval (stub).

Provides the :class:`CalendarContext` dataclass and
:func:`fetch_calendar_context` that ``scheduling.pipeline`` uses
to give the LLM awareness of existing calendar events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from scheduling.calendar.client import GoogleCalendarClient


@dataclass(frozen=True)
class CalendarContext:
    """Snapshot of upcoming calendar events for LLM context.

    Attributes:
        events_text: Human-readable summary of upcoming events.
        id_map: Mapping from display index to calendar event ID.
        event_count: Number of events in the context window.
        event_meta: Per-event metadata (title, time, etc.).
    """

    events_text: str = ""
    id_map: dict[int, str] = field(default_factory=dict)
    event_count: int = 0
    event_meta: dict[int, dict[str, str]] = field(default_factory=dict)


def fetch_calendar_context(
    client: GoogleCalendarClient,
    now: datetime,
) -> CalendarContext:
    """Fetch upcoming events and format them for LLM context.

    Stub — returns an empty context.  The real implementation
    queries Google Calendar for the next 7 days of events.

    Args:
        client: Authenticated calendar client.
        now: Current datetime for the query window.

    Returns:
        A :class:`CalendarContext` with event summaries.
    """
    return CalendarContext()
