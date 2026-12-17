"""Run from the project root with python -m benchmarks.llm."""

import argparse
import csv
import hashlib
import json
import math
import os
import random
import time
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

from .cases import ROOT, Case, Evaluation, cases
from .cloud import EFFORT, TARGETS, Reply, measure
from .report import read_trials, write_reports


def arguments(argv):
    parser = argparse.ArgumentParser(
        description="Compare cloud LLMs on fixed Halo prompts."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--live", action="store_true", help="Send prompts to selected cloud APIs"
    )
    mode.add_argument(
        "--check", action="store_true", help="List configuration without network access"
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--models", nargs="+", choices=TARGETS)
    selection.add_argument(
        "--small", action="store_true", help="Only the 4B–8B cloud models"
    )
    selection.add_argument(
        "--comparison",
        action="store_true",
        help="4B–8B targets and GPT-OSS 20B via OpenRouter",
    )
    parser.add_argument(
        "--smoke", action="store_true", help="Only the first case, once per target"
    )
    parser.add_argument(
        "--suite", choices=["scheduling", "voice", "both"], default="scheduling"
    )
    parser.add_argument(
        "--ablate-memory",
        action="store_true",
        help="Pair no memory with synthetic memory",
    )
    parser.add_argument(
        "--repeat", type=int, default=1, help="Measured rounds per case"
    )
    parser.add_argument(
        "--warmups",
        type=int,
        default=0,
        help="Excluded rounds of the first case per target",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--delay", type=float, default=1, help="Seconds between live requests"
    )
    parser.add_argument(
        "--model-delay",
        type=float,
        default=0,
        help="Minimum seconds between calls to the same model",
    )
    parser.add_argument(
        "--timeout", type=float, default=60, help="HTTP inactivity timeout in seconds"
    )
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--out", type=Path, default=ROOT / "benchmark-results")
    parser.add_argument(
        "--resume",
        metavar="RUN_DIR",
        help="Copy an earlier live run and send only unattempted requests",
    )
    args = parser.parse_args(argv)
    if args.live and not (args.models or args.small or args.comparison):
        parser.error("Specify --models, --comparison or --small for live requests")
    if args.resume and not args.live:
        parser.error("--resume requires --live and the original run settings")
    if args.models and len(set(args.models)) != len(args.models):
        parser.error("Duplicate target. Use --repeat for multiple rounds")
    if args.smoke and (args.repeat != 1 or args.warmups or args.ablate_memory):
        parser.error(
            "--smoke cannot be combined with repeats, warm-ups or memory ablation"
        )
    if args.repeat < 1 or args.warmups < 0 or args.max_tokens < 1:
        parser.error("Need positive repeat and max-tokens, and non-negative warmups")
    if not (
        0 < args.timeout < math.inf
        and 0 <= args.delay < math.inf
        and 0 <= args.model_delay < math.inf
    ):
        parser.error("Need a finite positive timeout and non-negative delay")
    return args


def schedule(targets, tasks, args):
    """Keep cases paired across targets, shuffling order within each round."""
    rng = random.Random(args.seed)
    for i in range(args.warmups):
        for name in rng.sample(list(targets), len(targets)):
            yield True, i + 1, name, tasks[0], False
    contexts = [False, True] if args.ablate_memory else [False]
    for i in range(args.repeat):
        for case in rng.sample(tasks, len(tasks)):
            block = [(name, memory) for name in targets for memory in contexts]
            rng.shuffle(block)
            for name, memory in block:
                yield False, i + 1, name, case, memory


def mock_reply(case: Case) -> Reply:
    """Exercise the scorer and file writers without producing latency samples."""
    if case.task == "voice":
        return Reply("ok", "What time would you like to go?")
    events = []
    if case.action:
        events.append(
            {
                "title": "Example",
                "action": case.action,
                "start_time": case.start,
                "existing_event_id": 7 if case.calendar else None,
                "confidence": "low" if case.name == "incomplete" else "high",
            }
        )
    return Reply("ok", json.dumps({"events": events, "summary": "Mock"}))


def previous_trials(folder, config, tasks):
    """Preserve every attempted call, including failures, in a separate continued run."""
    previous = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    for field in (
        "mode",
        "protocol",
        "metrics_version",
        "targets",
        "cases",
        "repeat",
        "warmups",
        "ablate_memory",
        "max_tokens",
        "seed",
        "timeout",
        "reasoning_effort",
    ):
        if previous[field] != config[field]:
            raise ValueError(f"Run settings differ for {field}")
    rows = read_trials(folder)
    # A terminated process can leave the final count unset. Only reuse intact rows.
    if previous.get("attempted", len(rows)) != len(rows) or not rows:
        raise ValueError("Expected a nonempty run with a matching trial count")
    fingerprints = {
        (case.name, state): hashlib.sha256(
            json.dumps(case.messages(state == "on")).encode()
        ).hexdigest()
        for case in tasks
        for state in ("off", "on")
    }
    attempted = set()
    for row in rows:
        target = config["targets"][row["target"]]
        if (
            row.get("check_detail") is None
            or not row["status"]
            or row["mode"] != "live"
            or row["model"] != target["model"]
        ):
            raise ValueError("Invalid or incomplete trial record")
        if row["prompt_sha256"] != fingerprints[row["case"], row["memory"]]:
            raise ValueError("The original prompt has changed")
        attempted.add(
            (
                row["warmup"],
                row["round"],
                row["target"],
                row["case"],
                row["memory"] == "on",
            )
        )
    if len(attempted) != len(rows):
        raise ValueError("Duplicate trials in source run")
    return rows, attempted


def main(argv=None):
    args = arguments(argv)
    env = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    names = args.models or list(TARGETS)
    if args.small or args.comparison:
        names = [k for k, v in TARGETS.items() if v.group == "4-8B"]
        if args.comparison:
            names.append("gptoss")
    targets, keys, missing = {}, {}, []
    for name in names:
        target = TARGETS[name]
        if not target.size:
            override = (env.get(f"{name.upper()}_MODEL") or "").strip()
            if override:
                target = replace(target, model=override)
        key = (env.get(target.key_name) or "").strip()
        if name == "gemini" and not key:
            key = (env.get("GOOGLE_API_KEY") or "").strip()
        if args.check:
            print(
                name,
                target.model,
                target.group,
                target.key_name,
                "set" if key else "missing",
            )
        if args.live and not key:
            print(f"Skipping {name}, missing {target.key_name}")
            missing.append(name)
            continue
        targets[name] = target
        keys[name] = key
    if args.check:
        return 0
    if not targets:
        print("No selected keys available. No calls made.")
        return 2

    tasks = cases(args.suite)
    if args.smoke:
        tasks = tasks[:1]
    planned = len(targets) * (
        args.warmups + args.repeat * len(tasks) * (2 if args.ablate_memory else 1)
    )
    mode = "live" if args.live else "mock"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    folder = args.out / f"{mode}-{stamp}"
    config = {
        **vars(args),
        "out": str(folder),
        "mode": mode,
        "protocol": "scheduling-json-v2",
        "metrics_version": 2,
        "reasoning_effort": {name: EFFORT[name] for name in targets if name in EFFORT},
        "planned": planned,
        "targets": {k: asdict(v) for k, v in targets.items()},
        "missing_keys_for": missing,
        "cases": [case.name for case in tasks],
    }
    rows, attempted = [], set()
    if args.resume:
        try:
            rows, attempted = previous_trials(Path(args.resume), config, tasks)
            expected = {
                (w, i, n, c.name, m) for w, i, n, c, m in schedule(targets, tasks, args)
            }
            if not attempted.issubset(expected):
                raise ValueError("Source rows do not match the planned trials")
        except (OSError, KeyError, ValueError, TypeError) as exc:
            print(f"Cannot resume run. {exc}")
            return 2
        if len(rows) == planned:
            print("All trials have been attempted. No calls made.")
            return 0
    config["carried_forward"] = len(rows)
    folder.mkdir(parents=True, exist_ok=False)
    print(f"{mode} | {planned - len(rows)} new requests | {folder}", flush=True)
    manifest = folder / "run.json"
    manifest.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    stopped = {}
    last_call = {}
    # Keep connection setup consistent even when two models share one host.
    limits = httpx.Limits(max_keepalive_connections=0)
    with (
        httpx.Client(timeout=args.timeout, limits=limits) as client,
        (folder / "trials.csv").open("w", newline="", encoding="utf-8") as output,
    ):
        if rows:
            writer = csv.DictWriter(output, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
            output.flush()
        for warmup, iteration, name, case, memory in schedule(targets, tasks, args):
            if (
                name in stopped
                or (warmup, iteration, name, case.name, memory) in attempted
            ):
                continue
            target = targets[name]
            messages = case.messages(memory)
            if args.live and rows:
                wait = args.delay
                if name in last_call:
                    wait = max(
                        wait, last_call[name] + args.model_delay - time.monotonic()
                    )
                time.sleep(wait)
            started = datetime.now(UTC).isoformat()
            json_mode = case.task == "scheduling" and target.provider == "openrouter"
            if args.live:
                reply = measure(
                    client,
                    target,
                    keys[name],
                    messages,
                    args.max_tokens,
                    json_mode=json_mode,
                )
                last_call[name] = time.monotonic()
            else:
                reply = mock_reply(case)
            evaluation = (
                case.evaluate(reply.text)
                if reply.status == "ok"
                else Evaluation("error")
            )
            row = {
                "mode": mode,
                "started_utc": started,
                "warmup": warmup,
                "round": iteration,
                "group": target.group,
                "target": name,
                **asdict(target),
                "served_model": reply.served_model,
                "upstream": reply.upstream,
                "task": case.task,
                "case": case.name,
                "memory": "on" if memory else "off",
                "prompt_sha256": hashlib.sha256(
                    json.dumps(messages).encode()
                ).hexdigest(),
                "status": reply.status,
                "response_chars": len(reply.text),
                **reply.metrics(),
                "json_mode": json_mode,
                "reply_format": evaluation.reply_format,
                "check": evaluation.check,
                "check_detail": evaluation.detail,
            }
            if not rows:
                writer = csv.DictWriter(output, fieldnames=row)
                writer.writeheader()
            writer.writerow(row)
            output.flush()
            rows.append(row)
            if args.live:
                print(
                    f"{len(rows)}/{planned} {name} {case.name} {reply.status} {evaluation.check}",
                    flush=True,
                )
            if reply.status in {
                "http_400",
                "http_401",
                "http_402",
                "http_403",
                "http_404",
                "http_429",
            }:
                stopped[name] = reply.status
                print(
                    f"Stopping {name} after {reply.status}. Remaining trials omitted."
                )
    config.update(attempted=len(rows), stopped=stopped)
    manifest.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    write_reports(folder, rows, targets)
    return int(bool(missing) or any(r["status"] != "ok" for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
