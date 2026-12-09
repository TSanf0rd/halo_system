"""VIVA voice demo — ElevenLabs Conversational AI → SessionBuffer → Pipeline.

Runs a live voice session where the user speaks to Halo through their
microphone, Halo responds via ElevenLabs TTS, and the full conversation
is buffered and fed through the Cal-AI scheduling extraction pipeline
when the session ends.

Usage::

    # From the repo root, with .env configured:
    python -m transcription.viva.demo

    # Or directly:
    python transcription/viva/demo.py

    # With optional flags:
    python -m transcription.viva.demo --sync        # enable calendar sync
    python -m transcription.viva.demo -v             # verbose logging

Required .env variables::

    ELEVENLABS_API_KEY=...
    ELEVENLABS_AGENT_ID=...
    GEMINI_API_KEY=...
    OWNER_NAME=Alice

Optional::

    ELEVENLABS_AGENT_NAME=Halo   # speaker label for the agent (default: Halo)

WSL2 audio prerequisites::

    sudo apt-get install -y libportaudio2 portaudio19-dev libasound2-plugins
    pip install elevenlabs[pyaudio]

    # ~/.asoundrc for PulseAudio routing:
    pcm.default pulse
    ctl.default pulse
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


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
        import elevenlabs  # noqa: F401
    except ImportError:
        missing.append("elevenlabs[pyaudio]")
    try:
        import pyaudio  # noqa: F401
    except ImportError:
        if "elevenlabs[pyaudio]" not in missing:
            missing.append("elevenlabs[pyaudio]  (pyaudio extra)")
    return missing


def build_demo_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the voice demo."""
    parser = argparse.ArgumentParser(
        prog="viva-demo",
        description="HALO voice demo — speak to Halo, extract scheduling events.",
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
        "-v",
        "--verbose",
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
        "--agent",
        type=str,
        default=None,
        help="Override the agent speaker name (default: Halo).",
    )
    return parser


def run_voice_demo(
    owner_name: str,
    agent_name: str = "Halo",
    dry_run: bool = True,
) -> int:
    """Run a live ElevenLabs voice session wired to the Cal-AI pipeline.

    Args:
        owner_name: Display name of the calendar owner / Halo user.
        agent_name: Display name of the voice agent (default: Halo).
        dry_run: If True, extract events but skip calendar sync.

    Returns:
        Exit code (0 = success, 1 = error).
    """
    from elevenlabs.client import ElevenLabs
    from elevenlabs.conversational_ai.conversation import Conversation
    from elevenlabs.conversational_ai.default_audio_interface import (
        DefaultAudioInterface,
    )

    from transcription.viva.session_buffer import (
        SessionBuffer,
        flush_session_to_pipeline,
    )

    # --- Read credentials from environment ---
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    agent_id = os.environ.get("ELEVENLABS_AGENT_ID", "").strip()

    if not api_key:
        print("Error: ELEVENLABS_API_KEY not set in environment.", file=sys.stderr)
        return 1
    if not agent_id:
        print("Error: ELEVENLABS_AGENT_ID not set in environment.", file=sys.stderr)
        return 1

    # --- Set up session buffer ---
    session = SessionBuffer(owner_name=owner_name, agent_name=agent_name)

    # --- Banner ---
    print("\n" + "=" * 60)
    print("  HALO — Voice Demo (ElevenLabs Conversational AI)")
    print("=" * 60)
    print(f"  Owner    : {owner_name}")
    print(f"  Agent    : {agent_name}")
    print(f"  Agent ID : {agent_id[:12]}...")
    print(f"  Mode     : {'dry-run' if dry_run else 'LIVE (calendar sync enabled)'}")
    print(f"  Session  : {session.session_id}")
    print("-" * 60)
    print()
    print("  Speak naturally to Halo. Press Ctrl+C to end the session")
    print("  and run scheduling extraction on the conversation.")
    print()

    # --- Initialize ElevenLabs client ---
    client = ElevenLabs(api_key=api_key)

    # --- Callbacks wired to SessionBuffer ---
    def on_agent_response(response: str) -> None:
        """Called when the agent finishes a spoken response."""
        session.add_agent_turn(response)
        print(f"  [{agent_name}]: {response}")

    def on_agent_correction(original: str, corrected: str) -> None:
        """Called when ElevenLabs corrects a previous agent response."""
        logger.info("Agent correction: %r -> %r", original, corrected)
        # The corrected version is what was actually spoken, so we don't
        # need to do anything — the next on_agent_response has the right text.
        print(f"  [{agent_name}] (corrected): {corrected}")

    def on_user_transcript(transcript: str) -> None:
        """Called when the user's speech is transcribed."""
        session.add_user_turn(transcript)
        print(f"  [{owner_name}]: {transcript}")

    # --- Build conversation ---
    conversation = Conversation(
        client,
        agent_id,
        requires_auth=True,
        audio_interface=DefaultAudioInterface(),
        callback_agent_response=on_agent_response,
        callback_agent_response_correction=on_agent_correction,
        callback_user_transcript=on_user_transcript,
    )

    # --- Start session ---
    print("  Starting voice session... (speak into your microphone)")
    print()

    conversation.start_session()

    # Ctrl+C ends the session gracefully
    signal.signal(signal.SIGINT, lambda sig, frame: conversation.end_session())

    # Block until session ends
    conversation_id = conversation.wait_for_session_end()

    print()
    print("-" * 60)
    print(f"  Voice session ended. ElevenLabs conversation: {conversation_id}")
    print(f"  Captured {session.turn_count} turns in {session.duration_seconds:.1f}s")

    # --- Run pipeline on captured conversation ---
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
    """Entry point for the voice demo."""
    _load_env()

    parser = build_demo_parser()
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
        print("Error: OWNER_NAME not set. Use --owner or set OWNER_NAME in .env.", file=sys.stderr)
        return 1

    agent = args.agent or os.environ.get("ELEVENLABS_AGENT_NAME", "Halo")
    dry_run = not args.sync

    return run_voice_demo(
        owner_name=owner,
        agent_name=agent,
        dry_run=dry_run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
