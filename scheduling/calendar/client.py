"""Google Calendar client (stub).

Provides the :class:`GoogleCalendarClient` interface that
``scheduling.pipeline`` imports.  Methods raise
:class:`NotImplementedError` — calendar sync is skipped during
``--dry-run`` execution.
"""

from __future__ import annotations

from typing import Any


class GoogleCalendarClient:
    """High-level Google Calendar API wrapper (stub).

    Args:
        credentials: OAuth2 credentials object.
        timezone: IANA timezone string.
        owner_email: Calendar owner's email address.
    """

    def __init__(
        self,
        credentials: Any,
        timezone: str,
        owner_email: str = "",
    ) -> None:
        self._credentials = credentials
        self._timezone = timezone
        self._owner_email = owner_email

    def create_event(self, event_body: dict) -> dict:
        """Create a calendar event (stub)."""
        raise NotImplementedError("Calendar client stub")

    def update_event(self, event_id: str, event_body: dict) -> dict:
        """Update an existing calendar event (stub)."""
        raise NotImplementedError("Calendar client stub")

    def delete_event(self, event_id: str) -> None:
        """Delete a calendar event (stub)."""
        raise NotImplementedError("Calendar client stub")

    def find_and_update_event(
        self,
        title: str,
        start_time: str,
        event_body: dict,
    ) -> dict | None:
        """Find and update a matching event (stub)."""
        raise NotImplementedError("Calendar client stub")

    def find_and_delete_event(
        self,
        title: str,
        start_time: str,
    ) -> bool:
        """Find and delete a matching event (stub)."""
        raise NotImplementedError("Calendar client stub")
