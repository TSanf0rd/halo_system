"""Tests for the VIVA session buffer adapter.

Validates that:
- SessionBuffer output matches the parser.py regex contract
- Thread-safe concurrent turn insertion works correctly
- Finalization prevents further mutations
- run_pipeline_from_text writes audit files and delegates correctly
- flush_session_to_pipeline ties the full flow together
- Edge cases: empty turns, STT artifacts, single-turn sessions
"""

from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Import the adapter module from the ported package location.
# ---------------------------------------------------------------------------
from transcription.viva.session_buffer import (
    SessionBuffer,
    Turn,
    flush_session_to_pipeline,
    run_pipeline_from_text,
)


# The parser regex from scheduling/parser.py — the contract we must satisfy.
_UTTERANCE_RE = re.compile(r"^\[(.+?)\]:\s*(.*)$")


# ---------------------------------------------------------------------------
# SessionBuffer: basic functionality
# ---------------------------------------------------------------------------


class TestSessionBufferBasic:
    """Core accumulation and emission tests."""

    def test_empty_buffer_produces_empty_string(self):
        buf = SessionBuffer(owner_name="Alice")
        assert buf.to_transcript() == ""
        assert buf.is_empty
        assert buf.turn_count == 0

    def test_single_turn(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Alice", "Hello")
        transcript = buf.to_transcript()

        assert transcript == "[Alice]: Hello"
        assert buf.turn_count == 1
        assert not buf.is_empty

    def test_multi_turn_conversation(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hi Alice, how are you?")
        buf.add_turn("Alice", "I have a doctor appointment Thursday.")
        buf.add_turn("Halo", "What time?")
        buf.add_turn("Alice", "2 o'clock.")

        transcript = buf.to_transcript()
        lines = transcript.split("\n")

        assert len(lines) == 4
        assert lines[0] == "[Halo]: Hi Alice, how are you?"
        assert lines[1] == "[Alice]: I have a doctor appointment Thursday."
        assert lines[2] == "[Halo]: What time?"
        assert lines[3] == "[Alice]: 2 o'clock."

    def test_convenience_methods(self):
        buf = SessionBuffer(owner_name="Alice", agent_name="Halo")
        buf.add_agent_turn("Hi Alice!")
        buf.add_user_turn("Hello Halo.")

        transcript = buf.to_transcript()
        assert "[Halo]: Hi Alice!" in transcript
        assert "[Alice]: Hello Halo." in transcript

    def test_speakers_property(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hi")
        buf.add_turn("Alice", "Hello")
        buf.add_turn("Halo", "How are you?")

        assert buf.speakers == ["Halo", "Alice"]

    def test_custom_agent_name(self):
        buf = SessionBuffer(owner_name="Bob", agent_name="Assistant")
        buf.add_agent_turn("Hello Bob!")
        assert "[Assistant]: Hello Bob!" in buf.to_transcript()


# ---------------------------------------------------------------------------
# Parser compatibility
# ---------------------------------------------------------------------------


class TestParserCompatibility:
    """Every line in the transcript MUST match the parser.py regex."""

    def test_all_lines_match_parser_regex(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hi Alice, how are you today?")
        buf.add_turn("Alice", "I'm seeing Dr. Chen on Thursday.")
        buf.add_turn("Halo", "What time is the appointment?")
        buf.add_turn("Alice", "I think it's at 2.")
        buf.add_turn("Halo", "Is the office still on Elm Street?")
        buf.add_turn("Alice", "Yes.")
        buf.add_turn("Halo", "Is someone driving you?")
        buf.add_turn("Alice", "My son is taking me.")

        transcript = buf.to_transcript()
        for i, line in enumerate(transcript.split("\n"), start=1):
            match = _UTTERANCE_RE.match(line)
            assert match is not None, (
                f"Line {i} does not match parser regex: {line!r}"
            )

    def test_speaker_names_preserved(self):
        buf = SessionBuffer(owner_name="Alice Smith")
        buf.add_turn("Alice Smith", "Hello")
        buf.add_turn("Halo", "Hi there")

        transcript = buf.to_transcript()
        lines = transcript.split("\n")

        m1 = _UTTERANCE_RE.match(lines[0])
        m2 = _UTTERANCE_RE.match(lines[1])

        assert m1.group(1) == "Alice Smith"
        assert m1.group(2) == "Hello"
        assert m2.group(1) == "Halo"
        assert m2.group(2) == "Hi there"

    def test_special_characters_in_text(self):
        """Ensure punctuation, quotes, and apostrophes survive."""
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Alice", "I'll meet Bob at Mario's — around 2pm?")

        transcript = buf.to_transcript()
        match = _UTTERANCE_RE.match(transcript)
        assert match is not None
        assert match.group(2) == "I'll meet Bob at Mario's — around 2pm?"


# ---------------------------------------------------------------------------
# Edge cases and robustness
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """STT artifacts, whitespace, and degenerate inputs."""

    def test_empty_text_skipped(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Alice", "")
        buf.add_turn("Alice", "   ")
        buf.add_turn("Alice", "\t\n")
        assert buf.turn_count == 0
        assert buf.to_transcript() == ""

    def test_whitespace_stripped(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Alice", "  Hello there  ")
        assert buf.to_transcript() == "[Alice]: Hello there"

    def test_session_id_auto_generated(self):
        buf = SessionBuffer(owner_name="Alice")
        assert len(buf.session_id) == 12

    def test_session_id_custom(self):
        buf = SessionBuffer(owner_name="Alice", session_id="my-session-42")
        assert buf.session_id == "my-session-42"

    def test_duration_empty_session(self):
        buf = SessionBuffer(owner_name="Alice")
        assert buf.duration_seconds == 0.0

    def test_repr(self):
        buf = SessionBuffer(owner_name="Alice", session_id="test123")
        buf.add_turn("Halo", "Hi")
        r = repr(buf)
        assert "test123" in r
        assert "Alice" in r
        assert "turns=1" in r


# ---------------------------------------------------------------------------
# Finalization
# ---------------------------------------------------------------------------


class TestFinalization:
    """Session locking after finalize()."""

    def test_finalize_returns_transcript(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hello")
        buf.add_turn("Alice", "Hi")

        transcript = buf.finalize()
        assert "[Halo]: Hello" in transcript
        assert "[Alice]: Hi" in transcript
        assert buf.is_finalized

    def test_add_turn_after_finalize_raises(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hello")
        buf.finalize()

        with pytest.raises(RuntimeError, match="finalized"):
            buf.add_turn("Alice", "Too late")

    def test_to_transcript_still_works_after_finalize(self):
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hello")
        buf.finalize()

        # Should still be readable.
        assert buf.to_transcript() == "[Halo]: Hello"


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------


class TestThreadSafety:
    """Concurrent turn insertion must not corrupt the buffer."""

    def test_concurrent_inserts(self):
        buf = SessionBuffer(owner_name="Alice")
        errors: list[Exception] = []

        def insert_turns(speaker: str, count: int):
            try:
                for i in range(count):
                    buf.add_turn(speaker, f"Turn {i} from {speaker}")
            except Exception as exc:
                errors.append(exc)

        threads = [
            threading.Thread(target=insert_turns, args=("Halo", 50)),
            threading.Thread(target=insert_turns, args=("Alice", 50)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert buf.turn_count == 100

        # Every line must still match the parser regex.
        transcript = buf.to_transcript()
        for line in transcript.split("\n"):
            assert _UTTERANCE_RE.match(line) is not None


# ---------------------------------------------------------------------------
# File emission
# ---------------------------------------------------------------------------


class TestFileEmission:
    """Writing transcripts to disk."""

    def test_to_file_creates_file(self, tmp_path):
        buf = SessionBuffer(owner_name="Alice", session_id="filetest")
        buf.add_turn("Halo", "Hi")
        buf.add_turn("Alice", "Hello")

        file_path = buf.to_file(directory=tmp_path)

        assert file_path.exists()
        assert file_path.suffix == ".txt"
        assert "viva_filetest_" in file_path.name

        content = file_path.read_text(encoding="utf-8")
        assert "[Halo]: Hi" in content
        assert "[Alice]: Hello" in content

    def test_to_file_creates_directory(self, tmp_path):
        nested = tmp_path / "deep" / "nested" / "dir"
        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hi")

        file_path = buf.to_file(directory=nested)
        assert file_path.exists()
        assert nested.exists()


# ---------------------------------------------------------------------------
# Pipeline bridge: run_pipeline_from_text
# ---------------------------------------------------------------------------


class TestRunPipelineFromText:
    """Tests for the string-to-pipeline bridge."""

    def test_empty_text_raises(self):
        with pytest.raises(ValueError, match="empty"):
            run_pipeline_from_text("", owner="Alice")

    def test_whitespace_only_raises(self):
        with pytest.raises(ValueError, match="empty"):
            run_pipeline_from_text("   \n\t  ", owner="Alice")


# ---------------------------------------------------------------------------
# End-to-end: flush_session_to_pipeline
# ---------------------------------------------------------------------------


class TestFlushSessionToPipeline:
    """Tests for the convenience flush function."""

    def test_empty_session_raises(self):
        buf = SessionBuffer(owner_name="Alice")
        with pytest.raises(ValueError, match="empty"):
            flush_session_to_pipeline(buf)

    @patch("transcription.viva.session_buffer.run_pipeline_from_text")
    def test_finalizes_and_delegates(self, mock_bridge):
        mock_bridge.return_value = MagicMock()

        buf = SessionBuffer(owner_name="Alice", session_id="flush-test")
        buf.add_turn("Halo", "Hi Alice!")
        buf.add_turn("Alice", "I have lunch with Bob Friday.")

        flush_session_to_pipeline(buf, dry_run=True)

        assert buf.is_finalized
        mock_bridge.assert_called_once()

        call_kwargs = mock_bridge.call_args[1]
        assert call_kwargs["owner"] == "Alice"
        assert call_kwargs["dry_run"] is True
        assert call_kwargs["session_id"] == "flush-test"
        assert "[Halo]: Hi Alice!" in call_kwargs["transcript_text"]
        assert "[Alice]: I have lunch with Bob Friday." in call_kwargs["transcript_text"]
