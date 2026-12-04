"""Custom exceptions for the scheduling pipeline."""

from __future__ import annotations


class MalformedResponseError(Exception):
    """Raised when the LLM returns a response that cannot be parsed.

    Attributes:
        raw_response: The raw text that failed to parse.
    """

    def __init__(self, message: str, raw_response: str = "") -> None:
        super().__init__(message)
        self.raw_response = raw_response


class ExtractionError(Exception):
    """Raised when event extraction fails irrecoverably."""

    pass
