"""Transcript parser for the scheduling pipeline.

Parses conversation transcripts in ``[Speaker]: text`` format into
structured :class:`~scheduling.models.transcript.TranscriptParseResult`
objects.  Handles multi-line utterances, continuation lines, and
orphan lines.

The parser regex contract::

    _UTTERANCE_RE = re.compile(r"^\\[(.+?)\\]:\\s*(.*)$")
"""

from __future__ import annotations

import re
from pathlib import Path

from scheduling.models.transcript import (
    ParseWarning,
    TranscriptParseResult,
    Utterance,
)

_UTTERANCE_RE = re.compile(r"^\[(.+?)\]:\s*(.*)$")


def parse_transcript(
    text: str,
    source: str = "<string>",
) -> TranscriptParseResult:
    """Parse a transcript string into structured utterances.

    Handles multi-line utterances by treating non-matching lines that
    follow a valid utterance as continuation text.  Lines that appear
    before any valid utterance are recorded as orphan warnings.

    Args:
        text: The raw transcript text.
        source: Identifier for the transcript source.

    Returns:
        A :class:`TranscriptParseResult` with utterances, speakers,
        and any parse warnings.
    """
    utterances: list[Utterance] = []
    speakers_seen: dict[str, None] = {}
    warnings: list[ParseWarning] = []

    current_speaker: str | None = None
    current_text: str | None = None
    current_line_num: int = 0

    for line_num, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.rstrip()

        # Skip blank lines.
        if not line:
            continue

        match = _UTTERANCE_RE.match(line)

        if match:
            # Flush the previous utterance if any.
            if current_speaker is not None and current_text is not None:
                utterances.append(
                    Utterance(
                        speaker=current_speaker,
                        text=current_text,
                        line_number=current_line_num,
                    )
                )
                speakers_seen[current_speaker] = None

            current_speaker = match.group(1)
            current_text = match.group(2)
            current_line_num = line_num
        elif current_speaker is not None:
            # Continuation line — append to current utterance.
            current_text = f"{current_text} {line.strip()}"
        else:
            # Orphan line — no preceding utterance.
            warnings.append(
                ParseWarning(
                    line_number=line_num,
                    message="Orphan line before any speaker label",
                    raw_line=raw_line,
                )
            )

    # Flush the final utterance.
    if current_speaker is not None and current_text is not None:
        utterances.append(
            Utterance(
                speaker=current_speaker,
                text=current_text,
                line_number=current_line_num,
            )
        )
        speakers_seen[current_speaker] = None

    return TranscriptParseResult(
        utterances=utterances,
        speakers=list(speakers_seen.keys()),
        warnings=warnings,
        source=source,
    )


def parse_transcript_file(file_path: Path | str) -> TranscriptParseResult:
    """Parse a transcript file into structured utterances.

    Reads the file and delegates to :func:`parse_transcript`.

    Args:
        file_path: Path to the transcript ``.txt`` file.

    Returns:
        A :class:`TranscriptParseResult`.

    Raises:
        FileNotFoundError: If the file does not exist.
        PermissionError: If the file is not readable.
    """
    path = Path(file_path)
    text = path.read_text(encoding="utf-8")
    return parse_transcript(text, source=str(path))
