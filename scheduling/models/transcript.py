"""Data models for parsed conversation transcripts.

Defines the core data structures produced by the transcript parser:
utterances (speaker + text), parse warnings, and the aggregate parse result.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Utterance:
    """A single speaker turn extracted from a transcript.

    Attributes:
        speaker: Display name of the speaker.
        text: The spoken text content.
        line_number: 1-based line number in the source transcript.
    """

    speaker: str
    text: str
    line_number: int


@dataclass(frozen=True)
class ParseWarning:
    """A non-fatal warning generated during transcript parsing.

    Attributes:
        line_number: 1-based line number where the issue occurred.
        message: Human-readable description of the warning.
        raw_line: The original line text that triggered the warning.
    """

    line_number: int
    message: str
    raw_line: str


@dataclass(frozen=True)
class TranscriptParseResult:
    """Aggregated result from parsing a transcript file.

    Attributes:
        utterances: Ordered list of parsed utterances.
        speakers: Unique speaker names in first-appearance order.
        warnings: Non-fatal warnings from the parse pass.
        source: Identifier for the transcript source (file path or label).
    """

    utterances: list[Utterance] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)
    warnings: list[ParseWarning] = field(default_factory=list)
    source: str = "<string>"
