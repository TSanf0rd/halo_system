"""HALO Mode A — Active voice agent with Pipecat.

Runs a conversational voice agent where the user speaks to Halo
through their microphone, Halo responds with synthesized speech,
and the full conversation is buffered and fed through the Cal-AI
scheduling extraction pipeline when the session ends.

This is "Mode A" (active voice agent): a full STT → LLM → TTS loop
using an open-source, provider-swappable stack:

    - STT:  AssemblyAI  (assemblyai-stt-3-7-realtime-agent)
    - LLM:  Google Gemini  (gemini-3.8-flash, same as Cal-AI pipeline)
    - TTS:  Cartesia  (Sonic — sub-200ms time-to-first-audio)

Built on Pipecat (BSD-2), an open-source Python framework for
real-time voice agents.  Any provider can be swapped by changing
the extras in ``pip install`` and the service class.

Usage::

    # From the repo root, with .env configured:
    python -m transcription.viva.demo_modea

    # With optional flags:
    python -m transcription.viva.demo_modea --sync        # enable calendar sync
    python -m transcription.viva.demo_modea -v             # verbose logging
    python -m transcription.viva.demo_modea --owner Alice  # override owner name

Required .env variables::

    ASSEMBLYAI_API_KEY=...
    GEMINI_API_KEY=...        # also used as GOOGLE_API_KEY by Pipecat
    CARTESIA_API_KEY=...
    OWNER_NAME=Alice

Optional::

    CARTESIA_VOICE_ID=...     # Cartesia voice ID (default: a friendly female)

Install::

    pip install "pipecat-ai[assemblyai,google,cartesia,silero,local]" \\
        python-dotenv

WSL2 audio prerequisites::

    sudo apt-get install -y libportaudio2 portaudio19-dev libasound2-plugins

Architecture::

    Microphone → LocalAudioTransport (PyAudio)
        → AssemblyAI STT  (real-time, turn detection)
        → User Aggregator  (builds LLM context)
        → Google Gemini LLM  (Halo personality via system prompt)
        → Transcript Capture  (feeds SessionBuffer for Cal-AI)
        → Cartesia TTS  (sub-200ms voice synthesis)
        → Speaker output
        → Assistant Aggregator  (feeds context back for next turn)

    On session end:
        → SessionBuffer.to_transcript()
        → Cal-AI Pipeline  (extract → sync → memory)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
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
    missing: list[str] = []
    try:
        from pipecat.pipeline.pipeline import Pipeline  # noqa: F401
    except ImportError:
        missing.append('pipecat-ai[assemblyai,google,cartesia,silero,local]')
    try:
        from pipecat.services.assemblyai.stt import AssemblyAISTTService  # noqa: F401
    except ImportError:
        if not missing:
            missing.append('pipecat-ai[assemblyai]')
    try:
        from pipecat.services.google.llm import GoogleLLMService  # noqa: F401
    except ImportError:
        if not missing:
            missing.append('pipecat-ai[google]')
    try:
        from pipecat.services.cartesia.tts import CartesiaTTSService  # noqa: F401
    except ImportError:
        if not missing:
            missing.append('pipecat-ai[cartesia]')
    try:
        from pipecat.transports.local.audio import LocalAudioTransport  # noqa: F401
    except ImportError:
        if not missing:
            missing.append('pipecat-ai[local]')
    return missing


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for Mode A demo."""
    parser = argparse.ArgumentParser(
        prog="halo-modea",
        description=(
            "HALO Mode A — Active voice agent demo.  "
            "Speak to Halo, extract scheduling events."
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
        "--agent",
        type=str,
        default="Halo",
        help="Override the agent speaker name (default: Halo).",
    )
    return parser


def _build_system_prompt(owner_name: str) -> str:
    """Build Halo's system prompt for the Pipecat voice agent.

    Uses the same prompt builder as the ElevenLabs demo to keep
    Halo's personality consistent across Mode A implementations.
    """
    from transcription.viva.viva_prompts import build_viva_system_prompt

    now = datetime.now(timezone.utc).isoformat()

    return build_viva_system_prompt(
        owner_name=owner_name,
        current_datetime=now,
    )


async def run_modea_demo(
    owner_name: str,
    agent_name: str = "Halo",
    dry_run: bool = True,
) -> int:
    """Run an active voice agent session with Pipecat.

    Sets up the full STT → LLM → TTS pipeline, captures the
    conversation in a SessionBuffer, and runs the Cal-AI
    extraction pipeline when the session ends.

    Args:
        owner_name: Display name of the calendar owner / Halo user.
        agent_name: Display name of the voice agent (default: Halo).
        dry_run: If True, extract events but skip calendar sync.

    Returns:
        Exit code (0 = success, 1 = error).
    """
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.frames.frames import LLMRunFrame, TextFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.runner import PipelineRunner
    from pipecat.pipeline.task import PipelineParams, PipelineTask
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import (
        LLMContextAggregatorPair,
        LLMUserAggregatorParams,
    )
    from pipecat.turns.user_mute import AlwaysUserMuteStrategy
    from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
    from pipecat.services.assemblyai.stt import AssemblyAISTTService
    from pipecat.services.cartesia.tts import CartesiaTTSService
    from pipecat.services.google.llm import GoogleLLMService
    from pipecat.transports.local.audio import (
        LocalAudioTransport,
        LocalAudioTransportParams,
    )

    from transcription.viva.session_buffer import (
        SessionBuffer,
        flush_session_to_pipeline,
    )

    # --- Credentials ---
    assemblyai_key = os.environ.get("ASSEMBLYAI_API_KEY", "").strip()
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    cartesia_key = os.environ.get("CARTESIA_API_KEY", "").strip()

    errors: list[str] = []
    if not assemblyai_key:
        errors.append("ASSEMBLYAI_API_KEY")
    if not gemini_key:
        errors.append("GEMINI_API_KEY")
    if not cartesia_key:
        errors.append("CARTESIA_API_KEY")
    if errors:
        print(
            f"Error: Missing environment variables: {', '.join(errors)}",
            file=sys.stderr,
        )
        return 1

    # --- Session buffer for Cal-AI pipeline ---
    session = SessionBuffer(owner_name=owner_name, agent_name=agent_name)

    # --- Banner ---
    print("\n" + "=" * 60)
    print("  HALO — Mode A: Active Voice Agent (Pipecat)")
    print("=" * 60)
    print(f"  Owner    : {owner_name}")
    print(f"  Agent    : {agent_name}")
    print(f"  STT      : AssemblyAI (assemblyai-stt-3-7-realtime-agent)")
    print(f"  LLM      : Google Gemini (gemini-3.8-flash)")
    print(f"  TTS      : Cartesia Sonic")
    print(f"  Mode     : {'dry-run' if dry_run else 'LIVE (calendar sync enabled)'}")
    print(f"  Session  : {session.session_id}")
    print("-" * 60)
    print()
    print("  Speak naturally to Halo. Press Ctrl+C to end the session")
    print("  and run scheduling extraction on the conversation.")
    print()

    # --- Build system prompt ---
    system_prompt = _build_system_prompt(owner_name)

    # --- Transcript capture processor ---
    # Sits in the pipeline between LLM and TTS.  Captures assistant
    # text frames as they stream through, and logs user turns via
    # the context aggregator's event handler (see below).
    class TranscriptCapture(FrameProcessor):
        """Captures assistant text frames for the SessionBuffer."""

        def __init__(self, session_buf: SessionBuffer, agent: str):
            super().__init__()
            self._session = session_buf
            self._agent = agent
            self._current_response: list[str] = []

        async def process_frame(self, frame, direction):
            await super().process_frame(frame, direction)

            # Capture LLM text heading downstream to TTS
            if isinstance(frame, TextFrame) and frame.text.strip():
                if direction == FrameDirection.DOWNSTREAM:
                    self._current_response.append(frame.text)

            await self.push_frame(frame, direction)

        def flush_response(self) -> None:
            """Flush accumulated response chunks as one agent turn."""
            if self._current_response:
                full_text = " ".join(self._current_response)
                self._session.add_agent_turn(full_text)
                print(f"  [{self._agent}]: {full_text}")
                self._current_response.clear()

    # --- Transport (local mic/speaker via PyAudio) ---
    transport = LocalAudioTransport(
        params=LocalAudioTransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            input_device_index=3,   # PulseAudio Default Source (WSL2)
            output_device_index=2,  # PulseAudio Default Sink (WSL2)
            vad_enabled=True,
            vad_analyzer=SileroVADAnalyzer(),
        ),
    )

    # --- Services ---
    stt = AssemblyAISTTService(
        api_key=assemblyai_key,
        settings=AssemblyAISTTService.Settings(
            model="assemblyai-stt-3-7-realtime-agent",
        ),
    )

    llm = GoogleLLMService(
        api_key=gemini_key,
        model="gemini-3.8-flash",
    )

    # Cartesia voice ID — default to a warm, friendly female voice
    cartesia_voice_id = os.environ.get(
        "CARTESIA_VOICE_ID",
        "71a7ad14-091c-4e8e-a314-022ece01c121",
    )
    tts = CartesiaTTSService(
        api_key=cartesia_key,
        voice_id=cartesia_voice_id,
    )

    # --- Transcript capture ---
    capture = TranscriptCapture(session, agent_name)

    # --- LLM context with system prompt ---
    context = LLMContext(
        messages=[{"role": "system", "content": system_prompt}],
    )
    context_aggregator = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            # Mute mic input while Halo is speaking so it doesn't
            # transcribe its own voice (echo suppression).
            user_mute_strategies=[AlwaysUserMuteStrategy()],
        ),
    )

    # Hook user aggregator to capture user turns into SessionBuffer
    @context_aggregator.user().event_handler("on_user_turn_message_added")
    async def on_user_turn(processor, message):
        """Capture user utterance when the aggregator finalizes a turn."""
        if message and hasattr(message, "content"):
            text = message.content if isinstance(message.content, str) else str(message.content)
        elif isinstance(message, dict):
            text = message.get("content", "")
        else:
            text = str(message) if message else ""

        if text.strip():
            session.add_user_turn(text.strip())
            print(f"  [{owner_name}]: {text.strip()}")
            # Flush any pending agent response before the new user turn
            capture.flush_response()

    # --- Pipecat pipeline ---
    # Frame flow:
    #   mic → STT → user_agg → LLM → capture → TTS → speaker → asst_agg
    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            context_aggregator.user(),
            llm,
            capture,
            tts,
            transport.output(),
            context_aggregator.assistant(),
        ]
    )

    task = PipelineTask(
        pipeline,
        params=PipelineParams(
            allow_interruptions=True,
            enable_metrics=True,
        ),
    )

    # Trigger Halo's opening greeting once the pipeline is ready.
    # NOTE: LocalAudioTransport does NOT fire "on_first_participant_joined"
    # (that's a WebRTC/Daily concept).  Use the task-level event instead.
    @task.event_handler("on_pipeline_started")
    async def on_pipeline_started(task, *args, **kwargs):
        await task.queue_frames([LLMRunFrame()])

    # --- Run ---
    print("  Starting voice agent... (speak into your microphone)")
    print()

    runner = PipelineRunner(
        name="halo-modea",
        handle_sigint=True,
    )

    try:
        await runner.run(task)
    except KeyboardInterrupt:
        print("\n  Session interrupted.")
    except Exception as exc:
        logger.exception("Voice agent error")
        print(f"\n  Voice agent error: {exc}", file=sys.stderr)

    # Flush any remaining agent response
    capture.flush_response()

    # --- Run Cal-AI pipeline on the captured conversation ---
    print()
    print("-" * 60)
    print(f"  Voice session ended.")
    print(f"  Captured {session.turn_count} turns in {session.duration_seconds:.1f}s")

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
    """Entry point for Mode A demo."""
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

    agent = args.agent or "Halo"
    dry_run = not args.sync

    return asyncio.run(
        run_modea_demo(
            owner_name=owner,
            agent_name=agent,
            dry_run=dry_run,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
