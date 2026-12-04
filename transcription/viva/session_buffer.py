"""Session buffer adapter for the VIVA voice agent.

Bridges real-time ElevenLabs Conversational AI sessions to the
scheduling extraction pipeline.  The adapter has three responsibilities:

1. **Accumulate** -- collect utterances during a live voice session,
   formatting each turn as ``[Speaker]: text`` to match the contract
   expected by :func:`~scheduling.parser.parse_transcript`.

2. **Emit** -- when a session ends, produce a complete transcript string
   (or write to a file) that the existing pipeline can consume without
   modification.

3. **Bridge** -- provide :func:`run_pipeline_from_text`, a thin wrapper
   around :func:`~scheduling.pipeline.run_pipeline` that accepts a
   transcript string instead of a file path, eliminating unnecessary
   disk I/O for the voice-agent path.

The adapter also exposes a FastAPI router (:func:`create_viva_router`)
for receiving ElevenLabs post-session webhook payloads.

Design notes
------------
- Thread-safe: :class:`SessionBuffer` uses a :class:`threading.Lock`
  so concurrent webhook deliveries or background flushes don't corrupt
  the utterance list.
- Parser-compatible: output format matches the regex in ``parser.py``
  (``^\\[(.+?)\\]:\\s*(.*)$``).  No parser changes required.
- Pipeline-compatible: :func:`run_pipeline_from_text` writes to a
  deterministic temp path under ``data/sessions/`` so
  :class:`PipelineResult.transcript_path` remains meaningful for
  logging.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Session buffer
# ---------------------------------------------------------------------------


@dataclass
class Turn:
    """A single conversational turn captured during a voice session.

    Attributes:
        speaker: Display name of the speaker (e.g. ``"Halo"`` or the
            owner's name).
        text: The spoken text captured by STT.
        timestamp: UTC timestamp when the turn was received.
    """

    speaker: str
    text: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SessionBuffer:
    """Accumulates voice-session turns and emits parser-compatible transcripts.

    Each instance represents a single voice session.  Turns are appended
    via :meth:`add_turn` as they arrive from the ElevenLabs agent, and
    the complete transcript is retrieved via :meth:`to_transcript` (as a
    string) or :meth:`to_file` (written to disk) when the session ends.

    Thread-safety is guaranteed by an internal lock -- the ElevenLabs
    webhook handler and any background flush can operate concurrently.

    Args:
        session_id: Unique identifier for this session.  Auto-generated
            if not provided.
        owner_name: Display name of the calendar owner.  Used as the
            speaker label for the user's turns.
        agent_name: Display name of the voice agent.  Defaults to
            ``"Halo"``.

    Example::

        buf = SessionBuffer(owner_name="Alice")
        buf.add_turn("Halo", "Hi Alice, how are you today?")
        buf.add_turn("Alice", "I have a doctor appointment Thursday.")
        buf.add_turn("Halo", "What time is the appointment?")
        buf.add_turn("Alice", "2 o'clock.")

        print(buf.to_transcript())
        # [Halo]: Hi Alice, how are you today?
        # [Alice]: I have a doctor appointment Thursday.
        # [Halo]: What time is the appointment?
        # [Alice]: 2 o'clock.
    """

    def __init__(
        self,
        owner_name: str,
        agent_name: str = "Halo",
        session_id: str | None = None,
    ) -> None:
        self.session_id = session_id or uuid.uuid4().hex[:12]
        self.owner_name = owner_name
        self.agent_name = agent_name
        self.created_at = datetime.now(timezone.utc)

        self._turns: list[Turn] = []
        self._lock = threading.Lock()
        self._finalized = False

        logger.info(
            "Session %s started for owner=%r, agent=%r",
            self.session_id,
            self.owner_name,
            self.agent_name,
        )

    # -- Accumulation -----------------------------------------------------

    def add_turn(self, speaker: str, text: str) -> None:
        """Append a conversational turn to the buffer.

        Args:
            speaker: The speaker's display name.
            text: The spoken text from STT.

        Raises:
            RuntimeError: If the session has already been finalized.
        """
        if self._finalized:
            raise RuntimeError(
                f"Session {self.session_id} is finalized; "
                "cannot add more turns"
            )

        # Strip whitespace and skip empty utterances (STT artifacts).
        cleaned = text.strip()
        if not cleaned:
            logger.debug(
                "Session %s: skipped empty turn from %s",
                self.session_id,
                speaker,
            )
            return

        turn = Turn(speaker=speaker, text=cleaned)

        with self._lock:
            self._turns.append(turn)

        logger.debug(
            "Session %s: +turn #%d [%s]: %s",
            self.session_id,
            len(self._turns),
            speaker,
            cleaned[:80],
        )

    def add_agent_turn(self, text: str) -> None:
        """Convenience: append a turn from the voice agent."""
        self.add_turn(self.agent_name, text)

    def add_user_turn(self, text: str) -> None:
        """Convenience: append a turn from the user (calendar owner)."""
        self.add_turn(self.owner_name, text)

    # -- Emission ---------------------------------------------------------

    def to_transcript(self) -> str:
        """Render the buffered turns as a parser-compatible transcript string.

        Each turn is formatted as ``[Speaker]: text`` on its own line,
        matching the regex in ``scheduling/parser.py``::

            _UTTERANCE_RE = re.compile(r"^\\[(.+?)\\]:\\s*(.*)$")

        Returns:
            The complete transcript string.  Returns ``""`` if the
            buffer is empty.
        """
        with self._lock:
            if not self._turns:
                return ""
            lines = [f"[{t.speaker}]: {t.text}" for t in self._turns]
        return "\n".join(lines)

    def to_file(self, directory: str | Path = "data/sessions") -> Path:
        """Write the transcript to a file and return its path.

        The file is written under *directory* with a name derived from
        the session ID and timestamp.

        Args:
            directory: Parent directory for session transcript files.

        Returns:
            The :class:`Path` to the written file.
        """
        dir_path = Path(directory)
        dir_path.mkdir(parents=True, exist_ok=True)

        ts = self.created_at.strftime("%Y-%m-%dT%H-%M-%S")
        filename = f"viva_{self.session_id}_{ts}.txt"
        file_path = dir_path / filename

        transcript = self.to_transcript()
        file_path.write_text(transcript, encoding="utf-8")

        logger.info(
            "Session %s: transcript written to %s (%d turns, %d chars)",
            self.session_id,
            file_path,
            len(self._turns),
            len(transcript),
        )
        return file_path

    def finalize(self) -> str:
        """Mark the session as complete and return the transcript.

        After finalization, :meth:`add_turn` raises :class:`RuntimeError`.

        Returns:
            The complete transcript string.
        """
        with self._lock:
            self._finalized = True
        transcript = self.to_transcript()
        logger.info(
            "Session %s finalized: %d turns",
            self.session_id,
            len(self._turns),
        )
        return transcript

    # -- Introspection ----------------------------------------------------

    @property
    def turn_count(self) -> int:
        """Number of turns currently in the buffer."""
        with self._lock:
            return len(self._turns)

    @property
    def is_empty(self) -> bool:
        """Whether the buffer contains zero turns."""
        return self.turn_count == 0

    @property
    def is_finalized(self) -> bool:
        """Whether the session has been finalized."""
        return self._finalized

    @property
    def speakers(self) -> list[str]:
        """Unique speakers in first-appearance order."""
        with self._lock:
            return list(dict.fromkeys(t.speaker for t in self._turns))

    @property
    def duration_seconds(self) -> float:
        """Wall-clock duration from session creation to now (or last turn)."""
        with self._lock:
            if not self._turns:
                return 0.0
            last = self._turns[-1].timestamp
        return (last - self.created_at).total_seconds()

    def __repr__(self) -> str:
        return (
            f"SessionBuffer(session_id={self.session_id!r}, "
            f"owner={self.owner_name!r}, "
            f"turns={self.turn_count}, "
            f"finalized={self._finalized})"
        )


# ---------------------------------------------------------------------------
# Pipeline bridge: run_pipeline_from_text
# ---------------------------------------------------------------------------


def run_pipeline_from_text(
    transcript_text: str,
    owner: str,
    dry_run: bool = False,
    current_datetime: datetime | None = None,
    session_id: str | None = None,
):
    """Run the scheduling pipeline from a transcript string instead of a file.

    This is the primary integration point for VIVA.  It writes the
    transcript to a deterministic path under ``data/sessions/`` and
    delegates to :func:`~scheduling.pipeline.run_pipeline`.

    Args:
        transcript_text: Complete transcript string in
            ``[Speaker]: text`` format.
        owner: Display name of the calendar owner.
        dry_run: If ``True``, parse and extract but skip calendar sync
            and memory write.
        current_datetime: Override for "now".
        session_id: Optional session ID for the file name.

    Returns:
        A :class:`~scheduling.pipeline.PipelineResult`.

    Raises:
        ValueError: If *transcript_text* is empty or whitespace-only.
    """
    if not transcript_text or not transcript_text.strip():
        raise ValueError("transcript_text is empty")

    # Import here to avoid circular dependency at module level.
    from scheduling.pipeline import run_pipeline

    # Write to a session file for auditability.
    sid = session_id or uuid.uuid4().hex[:12]
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    session_dir = Path("data/sessions")
    session_dir.mkdir(parents=True, exist_ok=True)
    transcript_path = session_dir / f"viva_{sid}_{ts}.txt"
    transcript_path.write_text(transcript_text, encoding="utf-8")

    logger.info(
        "VIVA bridge: wrote %d-char transcript to %s, launching pipeline",
        len(transcript_text),
        transcript_path,
    )

    return run_pipeline(
        transcript_path=transcript_path,
        owner=owner,
        dry_run=dry_run,
        current_datetime=current_datetime,
    )


# ---------------------------------------------------------------------------
# Convenience: end-to-end session → pipeline
# ---------------------------------------------------------------------------


def flush_session_to_pipeline(
    session: SessionBuffer,
    dry_run: bool = False,
    current_datetime: datetime | None = None,
):
    """Finalize a session buffer and run the extraction pipeline.

    Args:
        session: The :class:`SessionBuffer` to process.
        dry_run: If ``True``, skip calendar sync and memory write.
        current_datetime: Override for "now".

    Returns:
        A :class:`~scheduling.pipeline.PipelineResult`.

    Raises:
        ValueError: If the session buffer is empty.
    """
    transcript = session.finalize()

    if not transcript.strip():
        raise ValueError(
            f"Session {session.session_id} produced an empty transcript"
        )

    logger.info(
        "Flushing session %s to pipeline (%d turns, %.1fs duration)",
        session.session_id,
        session.turn_count,
        session.duration_seconds,
    )

    return run_pipeline_from_text(
        transcript_text=transcript,
        owner=session.owner_name,
        dry_run=dry_run,
        current_datetime=current_datetime,
        session_id=session.session_id,
    )


# ---------------------------------------------------------------------------
# FastAPI webhook router
# ---------------------------------------------------------------------------


def create_viva_router():
    """Create a FastAPI router for VIVA webhook endpoints.

    Provides endpoints for processing complete sessions and
    incremental turn buffering.

    Returns:
        A :class:`fastapi.APIRouter` to be included in the main app.
    """
    from fastapi import APIRouter, HTTPException
    from pydantic import BaseModel

    router = APIRouter(prefix="/viva", tags=["viva"])

    class TurnPayload(BaseModel):
        speaker: str
        text: str

    class SessionPayload(BaseModel):
        owner: str
        turns: list[TurnPayload]
        session_id: str | None = None
        dry_run: bool = False

    class SessionResponse(BaseModel):
        session_id: str
        events_extracted: int
        events_synced: int
        events_failed: int
        memories_added: int
        memories_updated: int
        memories_deleted: int
        warnings: list[str]
        duration_seconds: float

    _active_sessions: dict[str, SessionBuffer] = {}
    _sessions_lock = threading.Lock()

    @router.post("/session", response_model=SessionResponse)
    def process_session(payload: SessionPayload):
        """Process a complete voice session through the pipeline."""
        if not payload.turns:
            raise HTTPException(status_code=422, detail="No turns provided")

        buf = SessionBuffer(
            owner_name=payload.owner,
            session_id=payload.session_id,
        )
        for turn in payload.turns:
            buf.add_turn(turn.speaker, turn.text)

        try:
            result = flush_session_to_pipeline(
                session=buf,
                dry_run=payload.dry_run,
            )
        except Exception as exc:
            logger.error("VIVA session processing failed: %s", exc)
            raise HTTPException(
                status_code=500,
                detail=f"Pipeline error: {exc}",
            )

        return SessionResponse(
            session_id=buf.session_id,
            events_extracted=len(result.events_extracted),
            events_synced=len(result.events_synced),
            events_failed=len(result.events_failed),
            memories_added=result.memories_added,
            memories_updated=result.memories_updated,
            memories_deleted=result.memories_deleted,
            warnings=result.warnings,
            duration_seconds=result.duration_seconds,
        )

    class IncrementalTurnPayload(BaseModel):
        session_id: str
        owner: str
        speaker: str
        text: str

    class TurnResponse(BaseModel):
        session_id: str
        turn_number: int

    @router.post("/turn", response_model=TurnResponse)
    def receive_turn(payload: IncrementalTurnPayload):
        """Buffer a single turn for an active voice session."""
        with _sessions_lock:
            if payload.session_id not in _active_sessions:
                _active_sessions[payload.session_id] = SessionBuffer(
                    owner_name=payload.owner,
                    session_id=payload.session_id,
                )
            session = _active_sessions[payload.session_id]

        try:
            session.add_turn(payload.speaker, payload.text)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

        return TurnResponse(
            session_id=payload.session_id,
            turn_number=session.turn_count,
        )

    class FlushPayload(BaseModel):
        session_id: str
        dry_run: bool = False

    @router.post("/flush", response_model=SessionResponse)
    def flush_session(payload: FlushPayload):
        """Finalize an active session and run the pipeline."""
        with _sessions_lock:
            session = _active_sessions.pop(payload.session_id, None)

        if session is None:
            raise HTTPException(
                status_code=404,
                detail=f"No active session with id {payload.session_id!r}",
            )

        try:
            result = flush_session_to_pipeline(
                session=session,
                dry_run=payload.dry_run,
            )
        except Exception as exc:
            logger.error("VIVA flush failed for %s: %s", payload.session_id, exc)
            raise HTTPException(
                status_code=500,
                detail=f"Pipeline error: {exc}",
            )

        return SessionResponse(
            session_id=session.session_id,
            events_extracted=len(result.events_extracted),
            events_synced=len(result.events_synced),
            events_failed=len(result.events_failed),
            memories_added=result.memories_added,
            memories_updated=result.memories_updated,
            memories_deleted=result.memories_deleted,
            warnings=result.warnings,
            duration_seconds=result.duration_seconds,
        )

    return router
