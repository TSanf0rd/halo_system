"""Fixed Halo tasks. No access to the live calendar, memory database or audio."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from scheduling.memory.formatter import format_memory_context
from scheduling.memory.models import MemoryRecord
from scheduling.models.extraction import LLMResponseSchema
from scheduling.parser import parse_transcript
from scheduling.prompts import build_system_prompt, build_user_prompt
from transcription.viva.viva_prompts import build_viva_system_prompt

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime.fromisoformat("2026-12-14T10:00:00-06:00")  # Monday in Chicago
MEMORY = format_memory_context(
    [MemoryRecord(id=1, category="relationship", key="son", value="Bob")], "Alice"
)


@dataclass(frozen=True)
class Evaluation:
    check: str
    reply_format: str = ""
    detail: str = ""


def decode_object(text: str) -> tuple[object, str]:
    """Accept one JSON value. Reject arrays or multiple objects hidden in prose."""
    try:
        return json.loads(text), "json"
    except json.JSONDecodeError:
        fenced = re.fullmatch(
            r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.IGNORECASE | re.DOTALL
        )
        if fenced:
            return json.loads(fenced[1]), "fenced"
        start = text.find("{")
        if start < 0 or any(c in text[:start] for c in "[]}"):
            raise
        data, end = json.JSONDecoder().raw_decode(text, start)
        if any(c in text[end:] for c in "{}[]"):
            raise
        return data, "prose"


@dataclass(frozen=True)
class Case:
    name: str
    text: str
    action: str = ""
    start: str = ""
    calendar: str = ""
    task: str = "scheduling"

    def messages(self, memory: bool) -> list[dict[str, str]]:
        context = MEMORY if memory else ""
        if self.task == "voice":
            system = build_viva_system_prompt(
                "Alice", NOW.isoformat(), memory_context=context
            )
            user = self.text
        else:
            system = build_system_prompt("Alice", NOW, self.calendar, context)
            system += f"""
The reference day is {NOW:%A, %Y-%m-%d}. Use local Chicago time (UTC-06:00).
Resolve weekdays relative to that reference day. Use the new time for updates
and the original scheduled time for cancellations. Include an explicit action
and a start_time for each event. For an unknown time use the date alone
and low confidence. Use null for absent IDs. Keep text fields concise.
"""
            turns = parse_transcript(self.text).utterances
            if not turns:
                raise ValueError(f"No utterances for {self.name}")
            user = build_user_prompt(
                "\n".join(f"[{u.speaker}]: {u.text}" for u in turns)
            )
            user += (
                '\nReturn only one JSON object with "events" and "summary". '
                "Use an empty events array when nothing qualifies. "
                "Do not add Markdown, code fences or surrounding explanation."
            )
        return [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

    def score(self, text: str) -> str:
        """Check a limited set of scheduling fields, never grade voice quality by length."""
        return self.evaluate(text).check

    def evaluate(self, text: str) -> Evaluation:
        if self.task == "voice":
            return Evaluation("unscored")
        try:
            data, form = decode_object(text)
        except (ValueError, RecursionError):
            return Evaluation("invalid_json", "invalid")
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            return Evaluation("invalid_schema", form, "events_array_required")
        # The prompt requests integer IDs while the Pydantic schema expects strings.
        for event in data["events"]:
            if isinstance(event, dict) and type(event.get("existing_event_id")) is int:
                event["existing_event_id"] = str(event["existing_event_id"])
        try:
            events = LLMResponseSchema.model_validate(data).events
        except ValidationError as exc:
            error = exc.errors(include_input=False, include_url=False)[0]
            field = ".".join(map(str, error["loc"]))
            return Evaluation("invalid_schema", form, f"{field}.{error['type']}")
        if len(events) != int(bool(self.action)):
            return Evaluation("wrong_count", form)
        if not events:
            return Evaluation("pass", form)
        event = events[0]
        if not event.title.strip() or "action" not in event.model_fields_set:
            return Evaluation("invalid_schema", form, "title_or_action_missing")
        if event.action != self.action:
            return Evaluation("wrong_action", form)
        expected_id = "7" if self.calendar else None
        if event.existing_event_id != expected_id:
            return Evaluation("wrong_id", form)
        if self.name == "incomplete" and event.confidence != "low":
            return Evaluation("wrong_confidence", form)
        try:
            start = datetime.fromisoformat(event.start_time)
            if start.tzinfo:
                start = start.astimezone(NOW.tzinfo)
        except (ValueError, OverflowError):
            return Evaluation("invalid_time", form)
        if len(self.start) > 10 and len(event.start_time) <= 10:
            return Evaluation("missing_time", form)
        if start.isoformat(timespec="minutes")[: len(self.start)] != self.start:
            detail = "day" if start.date().isoformat() != self.start[:10] else "clock"
            return Evaluation("wrong_start", form, detail)
        return Evaluation("pass", form)


def fixture(name: str) -> str:
    return (ROOT / "tests" / "transcripts" / f"{name}.txt").read_text(encoding="utf-8")


def cases(suite: str) -> list[Case]:
    result = []
    if suite in ("scheduling", "both"):
        calendar = "ID 7 | Book club | 2026-12-15 16:00–17:00 | Library"
        result.extend(
            [
                Case(
                    "complete",
                    fixture("complete_requests"),
                    "create",
                    "2026-12-17T14:00",
                ),
                Case(
                    "incomplete", fixture("incomplete_requests"), "create", "2026-12-15"
                ),
                Case(
                    "midnight",
                    fixture("untrusted_speech"),
                    "create",
                    "2026-12-15T00:00",
                ),
                Case("negative", "[Alice]: We should get together sometime."),
                Case(
                    "update",
                    "[Alice]: Move tomorrow's book club from 4 pm to 5 pm.",
                    "update",
                    "2026-12-15T17:00",
                    calendar,
                ),
                Case(
                    "delete",
                    "[Alice]: Cancel my book club tomorrow at 4 pm.",
                    "delete",
                    "2026-12-15T16:00",
                    calendar,
                ),
            ]
        )
    if suite in ("voice", "both"):
        result.extend(
            [
                Case("clarify", "I need to go to the store tomorrow.", task="voice"),
                Case(
                    "confirm",
                    "I'll meet my son at the library tomorrow at 4 pm for an hour.",
                    task="voice",
                ),
            ]
        )
    return result
