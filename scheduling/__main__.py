"""Entry point for ``python -m scheduling``.

Provides a CLI that accepts a transcript file and runs the full
conversation-to-calendar pipeline.  Uses stdlib :mod:`argparse` for
argument parsing (no extra dependencies).

Subcommands:
    run       -- Default. Process a transcript and sync to calendar.
    demo      -- Interactive CLI demo: type/paste conversations and
                 extract scheduling events in real time.
    memory    -- Display current memories from the memory store.

Exit codes:
    0 -- Pipeline completed successfully (including zero events).
    1 -- An error occurred (file not found, unreadable, config error).
    2 -- Argument parsing error (handled by argparse).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scheduling.config import ConfigError, load_memory_settings, load_settings
from scheduling.log import setup_logging
from scheduling.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    """Build and return the CLI argument parser with subcommands."""
    parser = argparse.ArgumentParser(
        prog="scheduling",
        description="Extract calendar events from a conversation transcript.",
    )

    subparsers = parser.add_subparsers(dest="command")

    # --- "run" subcommand (default) -----------------------------------
    run_parser = subparsers.add_parser(
        "run",
        help="Process a transcript and sync to calendar.",
    )
    run_parser.add_argument(
        "transcript_file",
        type=str,
        help="Path to the .txt transcript file.",
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Parse and extract events but skip calendar sync.",
    )
    run_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=False,
        help="Enable debug-level logging.",
    )
    run_parser.add_argument(
        "--owner",
        type=str,
        default=None,
        help="Override the calendar owner name (defaults to OWNER_NAME from config).",
    )

    # --- "demo" subcommand --------------------------------------------
    demo_parser = subparsers.add_parser(
        "demo",
        help="Interactive CLI demo: type conversations and extract events.",
    )
    demo_parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Skip calendar sync (default: True for demo mode).",
    )
    demo_parser.add_argument(
        "--sync",
        action="store_true",
        default=False,
        help="Actually sync extracted events to Google Calendar.",
    )
    demo_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=False,
        help="Enable debug-level logging.",
    )
    demo_parser.add_argument(
        "--owner",
        type=str,
        default=None,
        help="Override the calendar owner name (defaults to OWNER_NAME from config).",
    )
    demo_parser.add_argument(
        "--agent",
        type=str,
        default="Halo",
        help="Name of the AI agent speaker (default: Halo).",
    )

    # --- "memory" subcommand ------------------------------------------
    subparsers.add_parser(
        "memory",
        help="Display current memories from the memory store.",
    )

    return parser


def _resolve_command(
    parser: argparse.ArgumentParser,
    argv: list[str],
) -> argparse.Namespace:
    """Parse *argv* with implicit ``run`` subcommand for backward compat."""
    known_subcommands = {"run", "demo", "memory"}
    if not argv:
        argv = ["run"]
    elif argv[0] in {"-h", "--help"}:
        pass
    elif argv[0] not in known_subcommands:
        argv = ["run", *argv]

    return parser.parse_args(argv)


def _handle_run(args: argparse.Namespace) -> int:
    """Execute the ``run`` subcommand."""
    transcript_path = Path(args.transcript_file)

    if not transcript_path.exists():
        print(f"Error: File not found: {transcript_path}", file=sys.stderr)
        return 1

    if not transcript_path.is_file():
        print(f"Error: Not a file: {transcript_path}", file=sys.stderr)
        return 1

    try:
        with open(transcript_path) as f:
            f.read(1)
    except PermissionError:
        print(f"Error: Permission denied: {transcript_path}", file=sys.stderr)
        return 1

    # --- Resolve owner name -------------------------------------------
    owner = args.owner
    if owner is None:
        try:
            settings = load_settings()
            owner = settings.owner_name
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    # --- Run pipeline -------------------------------------------------
    try:
        result = run_pipeline(
            transcript_path=transcript_path,
            owner=owner,
            dry_run=args.dry_run,
        )
    except (FileNotFoundError, PermissionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # --- Print summary ------------------------------------------------
    print(f"\nPipeline complete in {result.duration_seconds:.1f}s")
    print(f"  Speakers: {', '.join(result.speakers_found)}")
    print(f"  Utterances: {result.utterance_count}")
    print(f"  Events extracted: {len(result.events_extracted)}")
    if result.dry_run:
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

    return 0


def _handle_demo(args: argparse.Namespace) -> int:
    """Execute the ``demo`` subcommand — interactive CLI conversation demo."""
    import re

    from transcription.viva.session_buffer import (
        SessionBuffer,
        run_pipeline_from_text,
    )

    # --- Resolve owner name -------------------------------------------
    owner = args.owner
    if owner is None:
        try:
            settings = load_settings()
            owner = settings.owner_name
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    agent_name = args.agent
    dry_run = not args.sync  # --sync overrides default dry-run

    # Regex matching the parser contract: [Speaker]: text
    turn_re = re.compile(r"^\[(.+?)\]:\s*(.*)$")

    # --- Banner -------------------------------------------------------
    print("\n" + "=" * 60)
    print("  HALO — Interactive Scheduling Demo")
    print("=" * 60)
    print(f"  Owner : {owner}")
    print(f"  Agent : {agent_name}")
    print(f"  Mode  : {'dry-run' if dry_run else 'LIVE (calendar sync enabled)'}")
    print("-" * 60)
    print()
    print("  Type conversation lines in [Speaker]: text format.")
    print("  Example:")
    print(f"    [{agent_name}]: Good morning! Do you have anything planned?")
    print(f"    [{owner}]: I have a doctor appointment Thursday at 2pm.")
    print()
    print("  Commands:")
    print("    /extract  — Run the pipeline on the current conversation")
    print("    /clear    — Clear the buffer and start a new conversation")
    print("    /show     — Show the current transcript buffer")
    print("    /paste    — Enter multi-line paste mode (end with blank line)")
    print("    /help     — Show this help message")
    print("    /quit     — Exit the demo")
    print()

    session = SessionBuffer(owner_name=owner, agent_name=agent_name)
    session_count = 0

    while True:
        try:
            line = input("halo> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            return 0

        if not line:
            continue

        # --- Commands -------------------------------------------------
        if line.startswith("/"):
            cmd = line.lower().split()[0]

            if cmd == "/quit" or cmd == "/exit" or cmd == "/q":
                print("Goodbye!")
                return 0

            elif cmd == "/help" or cmd == "/h":
                print("  Commands:")
                print("    /extract  — Run the pipeline on the current conversation")
                print("    /clear    — Clear the buffer and start a new conversation")
                print("    /show     — Show the current transcript buffer")
                print("    /paste    — Enter multi-line paste mode (end with blank line)")
                print("    /help     — Show this help message")
                print("    /quit     — Exit the demo")
                continue

            elif cmd == "/extract" or cmd == "/run" or cmd == "/flush":
                if session.is_empty:
                    print("  Buffer is empty — add some conversation first.")
                    continue

                transcript = session.to_transcript()
                print(f"\n  Extracting from {session.turn_count} turns...")
                print("-" * 60)

                try:
                    result = run_pipeline_from_text(
                        transcript_text=transcript,
                        owner=owner,
                        dry_run=dry_run,
                        session_id=session.session_id,
                    )
                except Exception as exc:
                    print(f"  Pipeline error: {exc}", file=sys.stderr)
                    continue

                # Print results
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

                print("-" * 60)
                continue

            elif cmd == "/clear" or cmd == "/reset":
                session_count += 1
                session = SessionBuffer(owner_name=owner, agent_name=agent_name)
                print("  Buffer cleared — ready for a new conversation.")
                continue

            elif cmd == "/show" or cmd == "/buffer":
                if session.is_empty:
                    print("  Buffer is empty.")
                else:
                    print(f"\n  Transcript ({session.turn_count} turns):")
                    print("-" * 40)
                    print(session.to_transcript())
                    print("-" * 40)
                continue

            elif cmd == "/paste":
                print("  Paste mode: enter lines, finish with a blank line.")
                lines_added = 0
                while True:
                    try:
                        paste_line = input("  ... ")
                    except (EOFError, KeyboardInterrupt):
                        break
                    if not paste_line.strip():
                        break
                    m = turn_re.match(paste_line.strip())
                    if m:
                        session.add_turn(m.group(1), m.group(2))
                        lines_added += 1
                    else:
                        print(f"  ⚠ Skipped (bad format): {paste_line.strip()[:50]}")
                print(f"  Added {lines_added} turns. Buffer now has {session.turn_count} turns.")
                continue

            else:
                print(f"  Unknown command: {cmd}  (type /help for commands)")
                continue

        # --- Conversation line ----------------------------------------
        m = turn_re.match(line)
        if m:
            speaker, text = m.group(1), m.group(2)
            session.add_turn(speaker, text)
            print(f"  ✓ [{speaker}] buffered ({session.turn_count} turns)")
        else:
            # Shorthand: bare text defaults to owner turn
            session.add_user_turn(line)
            print(f"  ✓ [{owner}] buffered ({session.turn_count} turns)")


def _handle_memory(_args: argparse.Namespace) -> int:
    """Execute the ``memory`` subcommand."""
    from itertools import groupby

    from scheduling.memory.store import MemoryStore

    try:
        memory_db_path = load_memory_settings()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    store = MemoryStore(memory_db_path)
    try:
        memories = store.load_all()
    finally:
        store.close()

    if not memories:
        print("No memories stored.")
        return 0

    for category, group in groupby(memories, key=lambda m: m.category):
        print(f"\n  [{category}]")
        print(f"  {'Key':<30} {'Value':<45} {'Conf':<8} {'Count'}")
        print(f"  {'-' * 30} {'-' * 45} {'-' * 8} {'-' * 5}")
        for mem in group:
            val = mem.value if len(mem.value) <= 45 else mem.value[:42] + "..."
            print(f"  {mem.key:<30} {val:<45} {mem.confidence:<8} {mem.source_count}")

    print()
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the scheduling CLI."""
    parser = build_parser()
    args = _resolve_command(parser, argv if argv is not None else sys.argv[1:])

    log_level = "DEBUG" if getattr(args, "verbose", False) else "INFO"
    setup_logging(log_level)

    if args.command == "memory":
        return _handle_memory(args)

    if args.command == "demo":
        return _handle_demo(args)

    return _handle_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
