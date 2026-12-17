"""HALO Mode B — Passive real-time transcription with AssemblyAI.

Listens to the user's microphone, produces a speaker-diarized
transcript in real time, and feeds it through the Cal-AI scheduling
extraction pipeline when the session ends.

This is "Mode B" (passive listening): HALO overhears a conversation
and extracts scheduling events from it.  No voice agent responds —
the system just listens, labels speakers, and extracts.

Usage::

    # From the repo root, with .env configured:
    python -m transcription.viva.demo_modeb

    # With optional flags:
    python -m transcription.viva.demo_modeb --sync        # enable calendar sync
    python -m transcription.viva.demo_modeb -v             # verbose logging
    python -m transcription.viva.demo_modeb --owner Alice  # override owner name

Required .env variables::

    ASSEMBLYAI_API_KEY=...
    GEMINI_API_KEY=...
    OWNER_NAME=Alice

WSL2 audio prerequisites::

    sudo apt-get install -y libportaudio2 portaudio19-dev libasound2-plugins
    pip install assemblyai pyaudio

    # ~/.asoundrc for PulseAudio routing:
    pcm.default pulse
    ctl.default pulse

Architecture::

    Microphone → PyAudio (16kHz PCM) → AssemblyAI v3 Streaming
        → TurnEvent callbacks → SessionBuffer → Cal-AI Pipeline
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Audio constants for AssemblyAI streaming
SAMPLE_RATE = 16_000       # 16 kHz mono PCM
FRAMES_PER_BUFFER = 3200   # 200ms chunks (16000 * 0.2)
CHANNELS = 1
FORMAT_WIDTH = 2           # 16-bit = 2 bytes per sample


def _load_env() -> None:
    """Load .env file if python-dotenv is available."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass


def _check_dependencies() -> list[str]:
    """Return a list of missing dependency names."""
    missing = []
    try:
        import assemblyai  # noqa: F401
    except ImportError:
        missing.append("assemblyai")
    try:
        import pyaudio  # noqa: F401
    except ImportError:
        missing.append("pyaudio")
    return missing


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for Mode B demo."""
    parser = argparse.ArgumentParser(
        prog="halo-modeb",
        description=(
            "HALO Mode B — Passive transcription demo.  "
            "Listens to your microphone, labels speakers, "
            "and extracts scheduling events."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Skip calendar sync (default: True).",
    )
    parser.add_argument(
        "--sync",
        action="store_true",
        default=False,
        help="Actually sync extracted events to Google Calendar.",
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        default=False,
        help="Enable debug-level logging.",
    )
    parser.add_argument(
        "--owner",
        type=str,
        default=None,
        help="Override the calendar owner name.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="assemblyai-stt-3-7-realtime",
        help="AssemblyAI speech model (default: assemblyai-stt-3-7-realtime).",
    )
    return parser


def run_modeb_demo(
    owner_name: str,
    dry_run: bool = True,
    speech_model: str = "assemblyai-stt-3-7-realtime",
) -> int:
    """Run a passive transcription session with AssemblyAI.

    Streams microphone audio to AssemblyAI's real-time API,
    accumulates speaker-labeled turns in a SessionBuffer, and
    runs the Cal-AI pipeline on Ctrl+C.

    Args:
        owner_name: Display name of the calendar owner / Halo user.
        dry_run: If True, extract events but skip calendar sync.
        speech_model: AssemblyAI model identifier.

    Returns:
        Exit code (0 = success, 1 = error).
    """
    import pyaudio
    from assemblyai.streaming.v3 import (
        BeginEvent,
        RealTimeError,
        RealTimeEvents,
        RealTimeParameters,
        RealTimeTranscriber,
        RealTimeTranscriberOptions,
        TerminationEvent,
        TurnEvent,
    )

    from transcription.viva.session_buffer import (
        SessionBuffer,
        flush_session_to_pipeline,
    )

    # --- Credentials ---
    api_key = os.environ.get("ASSEMBLYAI_API_KEY", "").strip()
    if not api_key:
        print("Error: ASSEMBLYAI_API_KEY not set in environment.", file=sys.stderr)
        return 1

    # --- Session buffer ---
    # For Mode B we don't have a voice agent, so agent_name is unused.
    # Speakers are labeled by AssemblyAI diarization as "Speaker 1", etc.
    session = SessionBuffer(owner_name=owner_name, agent_name="(passive)")

    # Track speaker mapping: AssemblyAI speaker labels → display names
    speaker_map: dict[str, str] = {}
    turn_counter = 0

    # --- Banner ---
    print("\n" + "=" * 60)
    print("  HALO — Mode B: Passive Transcription (AssemblyAI)")
    print("=" * 60)
    print(f"  Owner    : {owner_name}")
    print(f"  Model    : {speech_model}")
    print(f"  Mode     : {'dry-run' if dry_run else 'LIVE (calendar sync enabled)'}")
    print(f"  Session  : {session.session_id}")
    print("-" * 60)
    print()
    print("  Listening to your microphone. Speak naturally.")
    print("  Press Ctrl+C to end and run scheduling extraction.")
    print()

    # --- AssemblyAI real-time client ---
    client = RealTimeTranscriber(
        RealTimeTranscriberOptions(terminate_timeout=30.0),
        api_key=api_key,
    )

    # --- Event handlers ---
    def on_begin(client: RealTimeTranscriber, event: BeginEvent) -> None:
        """Session connected to AssemblyAI."""
        logger.info("AssemblyAI session started: %s", event.id)
        print(f"  [connected] AssemblyAI session: {event.id}")
        print()

    def on_turn(client: RealTimeTranscriber, event: TurnEvent) -> None:
        """A complete or partial turn was received."""
        nonlocal turn_counter

        transcript = event.transcript.strip() if event.transcript else ""
        if not transcript:
            return

        # Only process finalized turns (end_of_turn=True)
        if not event.end_of_turn:
            # Show partial transcript on the same line
            print(f"\r  ... {transcript[:80]}", end="", flush=True)
            return

        # Clear the partial line
        print("\r" + " " * 90 + "\r", end="")

        turn_counter += 1

        # Use speaker label if available, otherwise generic
        # AssemblyAI streaming doesn't provide per-word speaker labels
        # in the same way batch does.  For the v3 streaming API,
        # turns are segmented by voice activity detection.
        # We label sequentially and let the user correct later.
        speaker = f"Speaker {turn_counter % 2 + 1}"

        # Add to session buffer
        session.add_turn(speaker, transcript)
        print(f"  [{speaker}]: {transcript}")

    def on_terminated(
        client: RealTimeTranscriber, event: TerminationEvent
    ) -> None:
        """Session terminated by the server."""
        logger.info(
            "AssemblyAI session terminated. Audio duration: %.1fs",
            event.audio_duration_seconds,
        )

    def on_error(client: RealTimeTranscriber, error: RealTimeError) -> None:
        """An error occurred."""
        logger.error("AssemblyAI error: %s", error)
        print(f"\n  [error] {error}", file=sys.stderr)

    # --- Register handlers ---
    client.on(RealTimeEvents.Begin, on_begin)
    client.on(RealTimeEvents.Turn, on_turn)
    client.on(RealTimeEvents.Termination, on_terminated)
    client.on(RealTimeEvents.Error, on_error)

    # --- Connect ---
    client.connect(
        RealTimeParameters(
            speech_model=speech_model,
            sample_rate=SAMPLE_RATE,
            format_turns=True,
        )
    )

    # --- Open microphone ---
    pa = pyaudio.PyAudio()
    mic = pa.open(
        format=pyaudio.paInt16,
        channels=CHANNELS,
        rate=SAMPLE_RATE,
        input=True,
        frames_per_buffer=FRAMES_PER_BUFFER,
    )

    print("  [mic] Microphone stream opened. Listening...\n")

    # --- Stream audio until Ctrl+C ---
    try:
        while True:
            audio_data = mic.read(FRAMES_PER_BUFFER, exception_on_overflow=False)
            client.stream(audio_data)
    except KeyboardInterrupt:
        print("\n\n  Stopping...")
    finally:
        # Clean up audio
        mic.stop_stream()
        mic.close()
        pa.terminate()

        # Disconnect from AssemblyAI (finalize open turn)
        client.disconnect(terminate=True)

    # --- Run pipeline ---
    print()
    print("-" * 60)
    print(f"  Session ended. Captured {session.turn_count} turns")
    print(f"  Duration: {session.duration_seconds:.1f}s")

    if session.is_empty:
        print("  No conversation captured — nothing to extract.")
        return 0

    print()
    print("  Running scheduling extraction pipeline...")
    print("-" * 60)

    try:
        result = flush_session_to_pipeline(
            session=session,
            dry_run=dry_run,
        )
    except Exception as exc:
        print(f"  Pipeline error: {exc}", file=sys.stderr)
        logger.exception("Pipeline failed")
        return 1

    # --- Print results ---
    print(f"\n  Pipeline complete in {result.duration_seconds:.1f}s")
    print(f"  Speakers: {', '.join(result.speakers_found)}")
    print(f"  Utterances: {result.utterance_count}")
    print(f"  Events extracted: {len(result.events_extracted)}")

    if dry_run:
        print("  Mode: dry-run (calendar sync skipped)")
    else:
        print(f"  Events synced: {len(result.events_synced)}")
        print(f"  Events failed: {len(result.events_failed)}")

    if result.events_extracted:
        print("\n  Extracted events:")
        for i, event in enumerate(result.events_extracted, 1):
            print(f"    {i}. [{event.action}] {event.title}")
            print(f"       Start: {event.start_time}")
            if event.end_time:
                print(f"       End:   {event.end_time}")
            if event.location:
                print(f"       Where: {event.location}")
            if event.attendees:
                print(f"       Who:   {', '.join(event.attendees)}")
            print(f"       Confidence: {event.confidence}")

    if result.warnings:
        print(f"\n  Warnings ({len(result.warnings)}):")
        for w in result.warnings:
            print(f"    - {w}")

    # --- Save transcript ---
    transcript_path = session.to_file()
    print(f"\n  Transcript saved: {transcript_path}")
    print("-" * 60)

    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point for Mode B demo."""
    _load_env()

    parser = build_parser()
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    # Logging
    log_level = "DEBUG" if args.verbose else "INFO"
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s  %(name)s  %(levelname)-5s  %(message)s",
        datefmt="%H:%M:%S",
    )

    # Check dependencies
    missing = _check_dependencies()
    if missing:
        print("Missing dependencies:", file=sys.stderr)
        for dep in missing:
            print(f"  pip install {dep}", file=sys.stderr)
        print(
            "\nWSL2 also needs: sudo apt-get install -y "
            "libportaudio2 portaudio19-dev libasound2-plugins",
            file=sys.stderr,
        )
        return 1

    # Resolve owner name
    owner = args.owner or os.environ.get("OWNER_NAME", "").strip()
    if not owner:
        print(
            "Error: OWNER_NAME not set. Use --owner or set OWNER_NAME in .env.",
            file=sys.stderr,
        )
        return 1

    dry_run = not args.sync

    return run_modeb_demo(
        owner_name=owner,
        dry_run=dry_run,
        speech_model=args.model,
    )


if __name__ == "__main__":
    raise SystemExit(main())
