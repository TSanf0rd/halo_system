"""Summarize measured trials without blending tasks, context settings or warm-ups."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import mean, median, stdev
from zipfile import ZIP_DEFLATED, ZipFile

from .cloud import Target


def read_trials(folder: Path) -> list[dict]:
    """Read typed data for offline reporting and continuing a run."""
    with (folder / "trials.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["warmup"] = row["warmup"] == "True"
        row["round"] = int(row["round"])
        for field in (
            "first_ms",
            "elapsed_ms",
            "headers_ms",
            "last_text_ms",
            "max_gap_ms",
            "cost_usd",
            "chars_per_s",
            "completion_tokens_per_s",
        ):
            row[field] = float(row[field]) if row.get(field) else None
        for field in (
            "prompt_tokens",
            "completion_tokens",
            "reasoning_tokens",
            "cached_tokens",
            "visible_chunks",
            "response_chars",
        ):
            row[field] = int(row[field]) if row.get(field) else None
    return rows


def distribution(trials, field):
    values = sorted(r[field] for r in trials if r.get(field) is not None)
    stats = {
        "min": values[0] if values else None,
        "mean": round(mean(values), 3) if values else None,
        "sd": round(stdev(values), 3) if len(values) > 1 else None,
        "p50": round(median(values), 3) if values else None,
        "max": values[-1] if values else None,
    }
    for p in (25, 75, 90, 95, 99):
        stats[f"p{p}"] = values[ceil(p * len(values) / 100) - 1] if values else None
    return {f"{label}_{field}": value for label, value in stats.items()}


def summarize(rows: list[dict], *dimensions: str) -> list[dict]:
    groups = defaultdict(list)
    keys = (
        "mode",
        "group",
        "target",
        "provider",
        "model",
        "size",
        "task",
        "memory",
        *dimensions,
    )
    for row in rows:
        if not row["warmup"]:
            groups[tuple(row[k] for k in keys)].append(row)

    summary = []
    for key, trials in sorted(groups.items()):
        entry = dict(zip(keys, key))
        ok = [r for r in trials if r["status"] == "ok"]
        entry.update(
            attempts=len(trials), completed=len(ok), errors=len(trials) - len(ok)
        )
        live = entry["mode"] == "live"
        scored = live and entry["task"] == "scheduling"
        n = len(trials)
        passed = [r for r in ok if r["check"] == "pass"]
        entry["completion_pct"] = round(100 * len(ok) / n, 2) if live else None
        checks = {
            "plain_json_pct": round(
                100 * sum(r["reply_format"] == "json" for r in ok) / n, 2
            ),
            "wrapped_replies": sum(
                r["reply_format"] in ("fenced", "prose") for r in ok
            ),
            "schema_failures": sum(
                r["check"] in ("invalid_json", "invalid_schema") for r in ok
            ),
            "passed": len(passed),
            "field_pass_pct": round(100 * len(passed) / n, 2),
        }
        for seconds in (1, 2, 3):
            count = sum(
                r["elapsed_ms"] is not None and r["elapsed_ms"] <= seconds * 1000
                for r in passed
            )
            checks[f"passed_within_{seconds}s"] = count
            checks[f"passed_within_{seconds}s_pct"] = round(100 * count / n, 2)
        entry.update({key: value if scored else None for key, value in checks.items()})
        for field in ("first_ms", "elapsed_ms"):
            entry.update(distribution(ok, field))
            passing_times = [
                r[field] for r in passed if scored and r.get(field) is not None
            ]
            entry[f"p50_passed_{field}"] = (
                round(median(passing_times), 3) if passing_times else None
            )
        for field in (
            "headers_ms",
            "last_text_ms",
            "max_gap_ms",
            "visible_chunks",
            "response_chars",
            "chars_per_s",
            "completion_tokens_per_s",
            "prompt_tokens",
            "completion_tokens",
            "reasoning_tokens",
            "cached_tokens",
        ):
            vals = [r[field] for r in ok if live and r.get(field) is not None]
            entry[f"p50_{field}"] = round(median(vals), 3) if vals else None
        entry["single_chunk_replies"] = (
            sum(r.get("visible_chunks") == 1 for r in ok) if live else None
        )
        entry["usage_samples"] = sum(r.get("completion_tokens") is not None for r in ok)
        entry["cache_samples"] = sum(r.get("cached_tokens") is not None for r in ok)
        entry["cached_requests"] = sum((r.get("cached_tokens") or 0) > 0 for r in ok)
        for field in (
            "cost_usd",
            "prompt_tokens",
            "completion_tokens",
            "reasoning_tokens",
            "cached_tokens",
        ):
            vals = [r[field] for r in trials if r.get(field) is not None]
            entry[f"total_{field}"] = round(sum(vals), 10) if vals else None
        entry["cost_samples"] = sum(r.get("cost_usd") is not None for r in trials)
        summary.append(entry)
    return summary


def outcomes(rows: list[dict]) -> list[dict]:
    """Count the first recorded outcome per attempt, including transport failures."""
    keys = ("target", "task", "memory", "case", "status", "check", "check_detail")
    counts = Counter(tuple(row[k] for k in keys) for row in rows if not row["warmup"])
    return [dict(zip(keys, values), count=n) for values, n in sorted(counts.items())]


def paired_deltas(
    rows: list[dict], targets: dict, reference_model: str | None = None
) -> list[dict]:
    """Subtract matched trials so a different case mix cannot skew the difference."""
    baselines = {}
    for name, target in targets.items():
        baselines.setdefault(target.group, name)
    successful = {
        (r["target"], r["memory"], r["case"], r["round"]): r
        for r in rows
        if not r["warmup"] and r["mode"] == "live" and r["status"] == "ok"
    }
    pairs = defaultdict(list)
    for (name, memory, case, iteration), trial in successful.items():
        reference = reference_model or baselines[trial["group"]]
        comparisons = []
        if name != reference:
            comparisons.append((reference, memory))
        if memory == "on" and reference_model is None:
            comparisons.append((name, "off"))
        for base, context in comparisons:
            other = successful.get((base, context, case, iteration))
            if other:
                key = (trial["task"], name, memory, base, context)
                pairs[key].append((trial, other))
    results = []
    for key, matches in sorted(pairs.items()):
        entry = dict(
            zip(("task", "target", "memory", "baseline", "baseline_memory"), key)
        )
        entry["pairs"] = len(matches)
        for field in ("first_ms", "elapsed_ms"):
            entry[f"median_delta_{field}"] = round(
                median(a[field] - b[field] for a, b in matches), 2
            )
        entry["faster_pairs"] = sum(
            a["elapsed_ms"] < b["elapsed_ms"] for a, b in matches
        )
        entry["tied_pairs"] = sum(
            a["elapsed_ms"] == b["elapsed_ms"] for a, b in matches
        )
        if entry["task"] == "scheduling":
            entry["both_pass"] = sum(
                a["check"] == b["check"] == "pass" for a, b in matches
            )
            entry["target_only_pass"] = sum(
                a["check"] == "pass" and b["check"] != "pass" for a, b in matches
            )
            entry["baseline_only_pass"] = sum(
                a["check"] != "pass" and b["check"] == "pass" for a, b in matches
            )
        else:
            entry.update(both_pass=None, target_only_pass=None, baseline_only_pass=None)
        results.append(entry)
    return results


def comparison_page(folder, rows, summary, by_case, by_upstream):
    """Embed scheduling aggregates in a portable HTML file, without prompts or keys."""
    scheduling = [r for r in summary if r["task"] == "scheduling"]
    if rows[0]["mode"] != "live" or not scheduling:
        return
    config = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    notes = [f"The run used a {config['max_tokens']:,}-token cap."]
    if config.get("reasoning_effort"):
        efforts = [
            f"{name} ({effort})" for name, effort in config["reasoning_effort"].items()
        ]
        notes.append("Requested reasoning settings were " + ", ".join(efforts) + ".")
    if config.get("carried_forward"):
        notes.append(
            "This run includes previously attempted requests. Remaining calls ran later."
        )
    payload = {
        "summary": scheduling,
        "cases": [r for r in by_case if r["task"] == "scheduling"],
        "routes": [r for r in by_upstream if r["task"] == "scheduling"],
        "date": rows[0]["started_utc"][:10],
        "notes": " ".join(notes),
    }
    template = Path(__file__).with_name("comparison.html").read_text(encoding="utf-8")
    safe_json = json.dumps(payload, allow_nan=False).replace("<", r"\u003c")
    (folder / "comparison.html").write_text(
        template.replace("__BENCHMARK_DATA__", safe_json), encoding="utf-8"
    )


def write_reports(folder: Path, rows: list[dict], targets: dict) -> None:
    summary = summarize(rows)
    deltas = paired_deltas(rows, targets)
    by_case = summarize(rows, "case")
    tables = {
        "summary.csv": summary,
        "by_case.csv": by_case,
        "by_round.csv": summarize(rows, "round"),
        "by_upstream.csv": summarize(rows, "upstream"),
        "outcomes.csv": outcomes(rows),
        "paired.csv": deltas,
    }
    if "gptoss" in targets:
        tables["vs_gptoss.csv"] = paired_deltas(rows, targets, "gptoss")
    if rows[0]["mode"] == "live":
        cache_rows = []
        for r in rows:
            cached = r.get("cached_tokens")
            state = "unknown" if cached is None else ("positive" if cached else "zero")
            cache_rows.append(dict(r, cache=state))
        tables["by_cache.csv"] = summarize(cache_rows, "upstream", "cache")
    for filename, entries in tables.items():
        if not entries:
            continue
        with (folder / filename).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=entries[0])
            writer.writeheader()
            writer.writerows(entries)

    mode = rows[0]["mode"]
    title = (
        "Offline simulation — no model measurements"
        if mode == "mock"
        else "Cloud measurements"
    )
    lines = [f"# Halo LLM study — {title}", ""]
    if mode == "mock":
        lines += [
            "Canned replies test the runner. All timing fields are intentionally blank.",
            "",
        ]
    lines += [
        (
            "Latencies in ms for completed streams only. Warm-ups are excluded. "
            "Scheduling field checks count errors as failures. Voice replies are unscored."
        ),
        "",
        (
            "| Group | Target | Task | Memory | Completed / tried | First p50 | First p95 | "
            "Total mean | Total p50 | Total p95 | Plain JSON % | Schema failures | Field pass % |"
        ),
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary:
        values = [
            row["group"],
            row["target"],
            row["task"],
            row["memory"],
            f"{row['completed']}/{row['attempts']}",
            row["p50_first_ms"],
            row["p95_first_ms"],
            row["mean_elapsed_ms"],
            row["p50_elapsed_ms"],
            row["p95_elapsed_ms"],
            row["plain_json_pct"],
            row["schema_failures"],
            row["field_pass_pct"],
        ]
        lines.append(
            "| " + " | ".join("—" if v is None else str(v) for v in values) + " |"
        )
    if mode == "live":
        lines += [
            "",
            "## Response quality and throughput",
            "",
            "| Target | Task | Memory | Pass ≤1s | Pass ≤2s | Pass ≤3s | Median tokens/s | Cost samples | Reported USD |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for row in summary:
            values = [
                row["target"],
                row["task"],
                row["memory"],
                row["passed_within_1s"],
                row["passed_within_2s"],
                row["passed_within_3s"],
                row["p50_completion_tokens_per_s"],
                row["cost_samples"],
                row["total_cost_usd"],
            ]
            lines.append(
                "| " + " | ".join("—" if v is None else str(v) for v in values) + " |"
            )
        lines += [
            "",
            "Deadline counts include only replies passing the field checks. Rates use all attempts.",
            "Tokens per second include provider-reported reasoning tokens and the full request time.",
            "Costs include only reported amounts on measured requests. Missing values are left blank.",
            "",
            "See `by_case.csv`, `by_round.csv`, `by_upstream.csv` and `outcomes.csv` for breakdowns.",
        ]
        if tables.get("vs_gptoss.csv"):
            lines.append(
                "See `vs_gptoss.csv` for matched comparisons against GPT-OSS 20B."
            )
    if deltas:
        lines += [
            "",
            "See `paired.csv` for matched differences. Negative values mean faster responses.",
        ]
    lines += [
        "",
        "See `trials.csv` for individual requests and `run.json` for run settings.",
    ]
    report = "\n".join(lines) + "\n"
    (folder / "report.md").write_text(report, encoding="utf-8")
    comparison_page(folder, rows, summary, by_case, tables["by_upstream.csv"])
    if mode == "live":
        # Only package the known outputs. Keep local directory paths out of the manifest.
        manifest = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        manifest["out"] = folder.name
        if manifest.get("resume"):
            manifest["resume"] = Path(manifest["resume"]).name
        with ZipFile(
            folder / "halo-study.zip", "w", compression=ZIP_DEFLATED
        ) as archive:
            archive.writestr("run.json", json.dumps(manifest, indent=2))
            archive.write(Path(__file__).with_name("README.md"), "study-guide.md")
            for filename in ("report.md", "comparison.html", "trials.csv", *tables):
                if (folder / filename).is_file():
                    archive.write(folder / filename, filename)
    print(report)


def main():
    parser = argparse.ArgumentParser(
        description="Rebuild reports from saved trials without sending requests."
    )
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    config = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    rows = read_trials(folder)
    if (
        config.get("metrics_version") != 2
        or config.get("attempted") != len(rows)
        or not rows
    ):
        parser.error("Expected finished version 2 metrics and a matching trial count")
    targets = {k: Target(**v) for k, v in config["targets"].items()}
    write_reports(folder, rows, targets)


if __name__ == "__main__":
    main()
