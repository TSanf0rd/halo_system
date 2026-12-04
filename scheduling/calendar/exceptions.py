"""Calendar-specific exceptions."""


class CalendarAPIError(Exception):
    """Base exception for Google Calendar API errors.

    Attributes:
        status_code: HTTP status code from the API response.
    """

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class CalendarAuthError(CalendarAPIError):
    """Authentication or authorization failure."""


class CalendarNotFoundError(CalendarAPIError):
    """Requested calendar resource was not found."""


class CalendarRateLimitError(CalendarAPIError):
    """API rate limit exceeded."""
