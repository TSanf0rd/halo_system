"""Calendar integration module (stub).

Provides Google Calendar authentication, client, and context
retrieval.  Currently stubbed — calendar sync is skipped during
``--dry-run`` pipeline execution.
"""

from scheduling.calendar.client import GoogleCalendarClient
from scheduling.calendar.context import CalendarContext, fetch_calendar_context
from scheduling.calendar.auth import get_calendar_credentials
from scheduling.calendar.exceptions import (
    CalendarAPIError,
    CalendarAuthError,
    CalendarNotFoundError,
    CalendarRateLimitError,
)

__all__ = [
    "GoogleCalendarClient",
    "CalendarContext",
    "fetch_calendar_context",
    "get_calendar_credentials",
    "CalendarAPIError",
    "CalendarAuthError",
    "CalendarNotFoundError",
    "CalendarRateLimitError",
]
