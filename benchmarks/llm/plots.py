"""Export figures and tables from a completed seven-model scheduling comparison."""

import argparse
import csv
from collections import Counter
from datetime import datetime
from math import ceil
from pathlib import Path
from statistics import median
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib as mpl
import numpy as np
import xlsxwriter
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import PercentFormatter
from matplotlib.transforms import Bbox

from .report import read_trials, summarize

NAMES = {
    "gptoss": "GPT-OSS 20B",
    "ministral": "Ministral 3 8B",
    "granite": "Granite 4.2 8B",
    "gemma": "Gemma 3 4B",
    "llama": "Llama 3.1 8B",
    "qwen": "Qwen3 VL 8B",
    "command": "Command R7B",
}
CASES = {
    "complete": "Appointment",
    "incomplete": "Incomplete",
    "midnight": "Midnight",
    "negative": "No event",
    "update": "Reschedule",
    "delete": "Cancel",
}
INK, MUTED, GRID = "#122F42", "#455F70", "#D6E2E7"
TEAL, BLUE, ORANGE = "#037568", "#304DA4", "#B3480B"
COLORS = {
    "gptoss": BLUE,
    "ministral": TEAL,
    "granite": "#8E4C91",
    "gemma": "#AD415B",
    "llama": ORANGE,
    "qwen": "#11688C",
    "command": "#75601C",
}
REF = "gptoss"
WIDTH, HEIGHT = 12, 9.4
SPLIT = 3.77
FORMATS = {
    "%": "0.0%",
    "s": "0.00",
    "ms": "#,##0",
    "n": "#,##0",
    "rate": "0.0",
    "usd": '"$"0.000000',
    "delta": "+0.000;-0.000;0.000",
}


def load_data(folder):
    trials = read_trials(folder)
    rows = [r for r in trials if not r["warmup"]]
    if not rows or any(
        (r["mode"], r["task"], r["memory"]) != ("live", "scheduling", "off")
        for r in rows
    ):
        raise ValueError("Choose a live scheduling comparison with memory off.")
    summary = {r["target"]: r for r in summarize(rows)}
    rounds = {r["round"] for r in rows}
    expected = {(t, c, i) for t in NAMES for c in CASES for i in rounds}
    actual = {(r["target"], r["case"], r["round"]) for r in rows}
    if (
        expected != actual
        or len(actual) != len(rows)
        or not all(r["completed"] for r in summary.values())
    ):
        raise ValueError("A complete seven-model, six-case trial grid is required.")
    for c in CASES:
        if len({r["prompt_sha256"] for r in rows if r["case"] == c}) != 1:
            raise ValueError(f"Different prompts were used for {c}")
    with (folder / "summary.csv").open(encoding="utf-8", newline="") as f:
        stored = {r["target"]: r for r in csv.DictReader(f)}
    for t, r in summary.items():
        for k in (
            "attempts",
            "completed",
            "passed",
            "p50_elapsed_ms",
            "p95_elapsed_ms",
            "passed_within_2s",
        ):
            if float(stored[t][k]) != r[k]:
                raise ValueError(f"Saved and recomputed results differ for {t} {k}")
    return trials, rows, summary, len(rounds)


def display(v, fmt):
    if v is None:
        return "—"
    if not fmt:
        return str(v)
    return format(
        v,
        {
            "%": ".1%",
            "n": ",.0f",
            "ms": ",.0f",
            "s": ".2f",
            "rate": ".1f",
            "usd": ".6f",
            "delta": "+.3f",
        }[fmt],
    )


def frame(title, subtitle):
    f = Figure(figsize=(WIDTH, HEIGHT), facecolor="white")
    f.text(0.05, 0.902, title, fontsize=23, weight="bold")
    f.text(0.052, 0.864, subtitle, size=12, color=MUTED)
    return f


def report_header(f, i):
    f.text(
        0.052,
        0.956,
        f"HALO    /    SCHEDULING STUDY                                   FIGURE   {i:02}",
        size=10,
        weight="bold",
        color=TEAL,
    )
    f.text(
        0.95,
        0.956,
        "CLOUD LLM BENCHMARK",
        size=10,
        weight="bold",
        color=MUTED,
        ha="right",
    )


def chart(f, rect, vertical=False):
    ax = f.add_axes(rect)
    ax.set_axisbelow(True)
    ax.grid(axis="y" if vertical else "x", color=GRID, lw=0.8)
    ax.tick_params(length=0, pad=7, labelsize=11.5)
    return ax


def models_axis(ax, order):
    ax.set_yticks(range(len(order)), [NAMES[t] for t in order])
    ax.set_ylim(len(order) - 0.5, -0.5)
    for text, t in zip(ax.get_yticklabels(), order):
        if t == REF:
            text.set_color(BLUE)
            text.set_weight("bold")


def table(f, title, header, values, formats, note, source, i=None):
    """Draw a vector table that can also be exported independently."""
    if i is None:
        f.text(0.052, 0.36, title, size=16, weight="bold")
    else:
        f.text(0.052, 0.36, f"TABLE   {i:02}", size=10, weight="bold", color=TEAL)
        f.text(0.146, 0.36, title, size=13, weight="bold")
    x0, x1 = 0.052, 0.95
    widths = [0.201] + [(x1 - x0 - 0.201) / (len(header) - 1)] * (len(header) - 1)
    left = x0 + np.cumsum([0] + widths[:-1])
    dy = 0.242 / (1 + len(values))
    for j, row in enumerate([header, *values]):
        y = 0.34 - (j + 1) * dy
        ref = row[0] == NAMES[REF]
        color = INK if j == 0 else "#E6EDFF" if ref else "#F0F5F6" if j % 2 else "white"
        f.add_artist(
            Rectangle(
                (x0, y), x1 - x0, dy, fc=color, ec="none", transform=f.transFigure
            )
        )
        for k, value in enumerate(row):
            txt = str(value) if j == 0 else display(value, formats[k])
            x = left[k] + 0.009 if k == 0 else left[k] + widths[k] - 0.009
            f.text(
                x,
                y + dy / 2,
                txt,
                ha="left" if k == 0 else "right",
                va="center",
                size=10.4 if j else 9.4,
                weight="bold" if not j or k == 0 else "normal",
                color="white" if not j else BLUE if ref else INK,
            )
    f.add_artist(
        Line2D((x0, x1), (0.098, 0.098), lw=0.75, color=GRID, transform=f.transFigure)
    )
    f.text(0.052, 0.063, note, size=9.8, color=MUTED)
    f.text(0.052, 0.025, source, size=9.2, color=MUTED)


def workbook(path, sheets, trials, source):
    """Store numbers as numbers and retain the individual trial records for auditing."""
    with xlsxwriter.Workbook(
        path, {"strings_to_urls": False, "strings_to_formulas": False}
    ) as book:
        title = book.add_format(
            {
                "font_name": "Calibri",
                "font_size": 17,
                "bold": True,
                "font_color": "white",
                "bg_color": INK,
                "valign": "vcenter",
                "indent": 1,
            }
        )
        note = book.add_format(
            {
                "font_size": 11,
                "text_wrap": True,
                "font_color": INK,
                "bg_color": "#EDF4F5",
                "valign": "vcenter",
                "indent": 1,
            }
        )
        formats = {
            k: book.add_format({"num_format": fmt}) for k, fmt in FORMATS.items()
        }
        ref = book.add_format({"font_color": BLUE, "bg_color": "#E3EBFF", "bold": True})
        for idx, (name, caption, headers, data, fmts, foot) in enumerate(sheets):
            ws = book.add_worksheet(name)
            ws.hide_gridlines(2)
            ws.set_tab_color(BLUE if idx in (0, 6) else TEAL)
            ws.set_landscape()
            ws.set_paper(9)
            ws.fit_to_pages(1, 1)
            ws.set_zoom(90)
            ws.merge_range(0, 0, 0, len(headers) - 1, caption, title)
            ws.set_row(0, 35)
            ws.merge_range(1, 0, 1, len(headers) - 1, foot, note)
            ws.set_row(1, 34)
            ws.freeze_panes(4, 1)
            ws.set_row(3, 25)
            cols = []
            for k, h in enumerate(headers):
                width = max(
                    17, len(h) + 6, max(len(display(v[k], fmts[k])) + 4 for v in data)
                )
                ws.set_column(k, k, width)
                cols.append({"header": h, "format": formats.get(fmts[k])})
            ws.add_table(
                3,
                0,
                3 + len(data),
                len(headers) - 1,
                {"columns": cols, "data": data, "style": "Table Style Medium 2"},
            )
            for r, values in enumerate(data, 4):
                ws.set_row(r, 22)
                if values[0] == NAMES[REF]:
                    ws.write(r, 0, values[0], ref)
            ws.merge_range(
                len(data) + 5, 0, len(data) + 5, len(headers) - 1, source, note
            )
            ws.set_row(len(data) + 5, 32)
            ws.set_footer("&LHalo scheduling study&R&P / &N")
        raw = book.add_worksheet("Trials")
        keys = list(trials[0])
        raw.freeze_panes(1, 5)
        raw.set_zoom(80)
        raw.set_tab_color(MUTED)
        for k, h in enumerate(keys):
            raw.set_column(
                k, k, max(17, len(h) + 6, max(len(str(r[h])) for r in trials) + 2)
            )
        raw.add_table(
            0,
            0,
            len(trials),
            len(keys) - 1,
            {
                "columns": [{"header": k} for k in keys],
                "data": [[r[k] for k in keys] for r in trials],
                "style": "Table Style Medium 2",
            },
        )


def export(folder):
    trials, rows, stats, rounds = load_data(folder)
    out = folder / "plots"
    out.mkdir(exist_ok=True)
    order = sorted(stats, key=lambda t: -stats[t]["passed"])
    speed = sorted(stats, key=lambda t: stats[t]["p50_elapsed_ms"])
    n = len(rows) // len(stats)
    completed = sum(s["completed"] for s in stats.values())
    date = datetime.fromisoformat(rows[0]["started_utc"]).date().isoformat()
    source = f"{date}     •     {len(rows)} attempts, {completed} completed     •     {rounds} rounds × 6 cases per model     •     Memory off     •     {len(trials) - len(rows)} warm-ups excluded"
    all_tables = []
    files = []
    with PdfPages(
        out / "Halo-study.pdf",
        metadata={"Title": "Halo • Scheduling performance", "Author": "Halo benchmark"},
    ) as pdf:

        def save(f, name, title, headers, values, fmts, foot):
            i = pdf.get_pagecount() + 1

            def standalone(kind, bottom, top):
                box = Bbox.from_extents(0, bottom, WIDTH, top)
                for ext in ("png", "svg"):
                    path = out / f"{i:02}-{name.lower()}-{kind}.{ext}"
                    metadata = {"Date": None} if ext == "svg" else None
                    f.savefig(path, bbox_inches=box, dpi=300, metadata=metadata)
                    files.append(path)

            # Render each asset on its own so SVG editors see no off-page elements.
            f.set_figheight(11.2)
            standalone("figure", 0.419 * f.get_figheight(), 0.955 * f.get_figheight())
            f.set_figheight(HEIGHT)
            report_header(f, i)
            table(f, title, headers, values, fmts, foot, source, i)
            pdf.savefig(f)
            f.clear()
            table(f, title, headers, values, fmts, foot, source)
            standalone("table", 0, SPLIT)
            f.clear()
            if name == "Latency":
                headers = [headers[0], *[h + " (s)" for h in headers[1:]]]
            all_tables.append((name, title, headers, values, fmts, foot))

        f = frame(
            "Scheduling pass rate vs. response time",
            f"Each model had {n} attempts. Higher points indicate more passes, and points farther left indicate faster replies.",
        )
        ax = chart(f, [0.112, 0.493, 0.828, 0.307], True)
        ax.grid(axis="x", color=GRID, lw=0.7)
        right = stats[speed[-1]]["p50_elapsed_ms"] / 1000 * 1.28
        bottom = max(0, int((stats[order[-1]]["field_pass_pct"] - 3) // 10) * 10)
        ax.set(
            xlim=(0, right),
            ylim=(bottom, 100),
            xlabel="Median full response time (seconds)",
            ylabel="Scheduling pass rate",
        )
        ax.set_yticks(range(bottom, 101, 10))
        ax.yaxis.set_major_formatter(PercentFormatter(100))
        for t in order:
            x = stats[t]["p50_elapsed_ms"] / 1000
            y = stats[t]["field_pass_pct"]
            ax.scatter(
                x,
                y,
                s=105,
                marker="D" if t == REF else "o",
                color=COLORS[t],
                edgecolors="white",
                linewidths=1.1,
                zorder=3,
            )
            left = x > right * 0.56 and y < 60
            ax.annotate(
                f"{NAMES[t]}   {y:.1f}%",
                (x, y),
                xytext=(-10 if left else 10, -4 if t == "command" else 0),
                textcoords="offset points",
                va="center",
                ha="right" if left else "left",
                weight="bold",
                size=11.5,
                color=COLORS[t],
                bbox={"fc": "white", "ec": "none", "pad": 1},
            )
        save(
            f,
            "Overview",
            "Scheduling checks and latency by model",
            [
                "Model",
                "Completed",
                "Passed",
                "Pass rate",
                "First (ms)",
                "Median (s)",
                "Mean (s)",
                "P95 (s)",
            ],
            [
                [
                    NAMES[t],
                    s["completed"],
                    s["passed"],
                    s["passed"] / n,
                    s["p50_first_ms"],
                    s["p50_elapsed_ms"] / 1000,
                    s["mean_elapsed_ms"] / 1000,
                    s["p95_elapsed_ms"] / 1000,
                ]
                for t in order
                for s in [stats[t]]
            ],
            ["", "n", "n", "%", "ms", "s", "s", "s"],
            f"Pass rates cover all {n} attempts per model and check event fields such as action, ID and start time. First (ms) is median time to visible text.",
        )

        f = frame(
            "Response time distribution by model",
            f"Each dot represents one of {completed} completed requests. The bars span the middle 50% of response times.",
        )
        ax = chart(f, [0.20, 0.49, 0.744, 0.30])
        models_axis(ax, speed)
        rng = np.random.default_rng(42)
        for j, t in enumerate(speed):
            times = [
                r["elapsed_ms"] / 1000
                for r in rows
                if r["target"] == t and r["status"] == "ok"
            ]
            s = stats[t]
            col = COLORS[t]
            ax.scatter(
                times,
                j + rng.uniform(-0.26, 0.26, len(times)),
                s=17,
                alpha=0.52,
                color=col,
                lw=0,
            )
            ax.hlines(
                j,
                s["p25_elapsed_ms"] / 1000,
                s["p75_elapsed_ms"] / 1000,
                color=col,
                lw=5,
            )
            ax.scatter(
                s["p50_elapsed_ms"] / 1000,
                j,
                c="white",
                edgecolor=INK,
                s=52,
                linewidth=1.5,
                zorder=5,
            )
            ax.scatter(
                s["p95_elapsed_ms"] / 1000,
                j,
                c=INK,
                edgecolor="white",
                s=65,
                marker="D",
                zorder=5,
            )
        ax.set_xlim(left=0)
        ax.set_xlabel("Full response time (seconds)")
        ax.legend(
            handles=[
                Line2D([], [], ls="", marker=m, mfc=c, mec=INK, label=l)
                for m, c, l in [("o", "white", "Median"), ("D", INK, "95th percentile")]
            ],
            loc="lower right",
            bbox_to_anchor=(1, 1),
            frameon=False,
            ncol=2,
            fontsize=10,
        )
        save(
            f,
            "Latency",
            "Time to first text and full response latency",
            [
                "Model",
                "First P50",
                "First P95",
                "Full P25",
                "Full P50",
                "Full P75",
                "Full P95",
                "Full max",
                "Full SD",
            ],
            [
                [NAMES[t]]
                + [
                    stats[t][k] / 1000
                    for k in (
                        "p50_first_ms",
                        "p95_first_ms",
                        "p25_elapsed_ms",
                        "p50_elapsed_ms",
                        "p75_elapsed_ms",
                        "p95_elapsed_ms",
                        "max_elapsed_ms",
                        "sd_elapsed_ms",
                    )
                ]
                for t in speed
            ],
            [""] + ["s"] * 8,
            "All times are in seconds. SD is the sample standard deviation. Cloud routing, buffering and network time affect these measurements.",
        )

        f = frame(
            "Scheduling pass rate by response deadline",
            f"Each step counts another passing reply received by the deadline. Rates include all {n} attempts per model.",
        )
        ax = chart(f, [0.096, 0.495, 0.668, 0.329], True)
        ax.set(
            xlim=(0, 5),
            ylim=(0, 100),
            xlabel="Full response deadline (seconds)",
            ylabel="Share of all attempts",
        )
        ax.yaxis.set_major_formatter(PercentFormatter(100))
        for limit in (1, 2, 3):
            ax.axvline(limit, ls="--", lw=0.9, color="#A4B7C4", zorder=0)
        deadlines = (0.5, 1, 1.5, 2, 2.5, 3, 4, 5)
        values = []
        for t in order:
            times = sorted(
                r["elapsed_ms"] / 1000
                for r in rows
                if r["target"] == t and r["check"] == "pass"
            )
            counts = [sum(x <= d for x in times) for d in deadlines]
            values.append([NAMES[t], *counts, len(times)])
            ax.step(
                [0, *times, max(5, max(times, default=0))],
                [
                    0,
                    *[100 * j / n for j in range(1, len(times) + 1)],
                    100 * len(times) / n,
                ],
                color=COLORS[t],
                where="post",
                lw=2.1,
                label=NAMES[t],
            )
        ax.legend(
            loc="center left",
            bbox_to_anchor=(1.018, 0.5),
            frameon=False,
            fontsize=10.6,
            labelspacing=0.86,
        )
        save(
            f,
            "Deadlines",
            f"Passing replies by deadline, out of {n} attempts per model",
            ["Model", *[f"≤{d} s" for d in deadlines], "Any time"],
            values,
            [""] + ["n"] * 9,
            "Counts are cumulative. Each deadline includes time to receive the full response. The chart stops at five seconds.",
        )

        cases = list(CASES)
        checks = Counter((r["target"], r["case"]) for r in rows if r["check"] == "pass")
        f = frame(
            "Scheduling performance by scenario",
            f"Each cell shows how many of {rounds} attempts passed. Darker cells indicate more passes.",
        )
        ax = f.add_axes([0.20, 0.439, 0.744, 0.353])
        grid = np.array([[checks[t, c] for c in cases] for t in order])
        cmap = LinearSegmentedColormap.from_list(
            "performance", ["#EDF3F6", "#94D1C4", "#00645B"]
        )
        ax.imshow(grid, aspect="auto", cmap=cmap, vmin=0, vmax=rounds)
        models_axis(ax, order)
        ax.set_xticks(range(len(cases)), list(CASES.values()))
        ax.xaxis.tick_top()
        ax.set_xticks(np.arange(len(cases) - 1) + 0.5, minor=True)
        ax.set_yticks(np.arange(len(order) - 1) + 0.5, minor=True)
        ax.grid(which="minor", color="white", lw=2.6)
        ax.tick_params(which="both", length=0)
        for (j, k), v in np.ndenumerate(grid):
            ax.text(
                k,
                j,
                str(v),
                ha="center",
                va="center",
                fontsize=12,
                weight="bold",
                color="white" if v / rounds >= 0.8 else INK,
            )
        values = []
        for c in cases:
            group = [r for r in rows if r["case"] == c]
            done = sorted(r["elapsed_ms"] / 1000 for r in group if r["status"] == "ok")
            passed = sum(r["check"] == "pass" for r in group)
            values.append(
                [
                    CASES[c],
                    len(group),
                    len(done),
                    passed,
                    passed / len(group),
                    median(done),
                    done[ceil(0.95 * len(done)) - 1],
                    sum(r["check"] == "wrong_start" for r in group),
                ]
            )
        save(
            f,
            "Scenarios",
            "Outcomes across all seven models",
            [
                "Scenario",
                "Attempts",
                "Completed",
                "Passed",
                "Pass rate",
                "Median (s)",
                "P95 (s)",
                "Wrong start",
            ],
            values,
            ["", "n", "n", "n", "%", "s", "s", "n"],
            "Wrong start counts an incorrect day or clock time. For an incomplete request, the checks require the correct day and low confidence.",
        )
        all_tables.append(
            (
                "Case matrix",
                f"Passes out of {rounds} attempts per scenario",
                ["Model", *CASES.values()],
                [[NAMES[t], *map(int, grid[j])] for j, t in enumerate(order)],
                [""] + ["n"] * len(cases),
                "Repeated attempts use the same prompt for each case. The matrix measures performance on these examples only.",
            )
        )

        def issue(r):
            if r["status"] != "ok":
                return "Request"
            if r["check"] == "wrong_start":
                return "Day" if r["check_detail"] == "day" else "Clock"
            return {
                "wrong_count": "Count",
                "wrong_confidence": "Confidence",
                "invalid_schema": "Schema",
                "invalid_json": "Schema",
                "invalid_time": "Time format",
                "missing_time": "Time format",
                "wrong_id": "Event ID",
                "wrong_action": "Action",
            }[r["check"]]

        errors = Counter((r["target"], issue(r)) for r in rows if r["check"] != "pass")
        totals = Counter()
        for (_, key), count in errors.items():
            totals[key] += count
        labels = {
            "Day": "Wrong date",
            "Clock": "Wrong time of day",
            "Count": "Wrong event count",
            "Confidence": "Wrong confidence",
            "Schema": "Invalid JSON or schema",
            "Time format": "Missing or invalid time",
            "Event ID": "Wrong event ID",
            "Request": "Request failure",
            "Action": "Wrong action",
        }
        kinds = sorted(totals, key=lambda k: (-totals[k], k))
        f = frame(
            "Why scheduling checks failed",
            f"Each of the {sum(totals.values())} unsuccessful attempts is counted once, under its first recorded failure.",
        )
        ax = chart(f, [0.231, 0.485, 0.682, 0.337])
        y = np.arange(len(kinds))
        counts = [totals[k] for k in kinds]
        bars = ax.barh(
            y,
            counts,
            height=0.59,
            color=[TEAL if k in ("Day", "Clock") else "#7392A8" for k in kinds],
        )
        ax.set_yticks(y, [labels[k] for k in kinds])
        ax.invert_yaxis()
        ax.set_xlim(0, max(counts, default=1) * 1.1)
        ax.bar_label(bars, padding=6, fontsize=10.5, weight="bold")
        ax.set_xlabel("Failed attempts")
        save(
            f,
            "Errors",
            "First recorded failure by model",
            ["Model", *kinds, "Total"],
            [
                [NAMES[t], *[errors[t, k] for k in kinds], n - stats[t]["passed"]]
                for t in order
            ],
            [""] + ["n"] * (1 + len(kinds)),
            "Count refers to the number of extracted events. Request failures include rate limits and remain in the denominator for pass rates.",
        )

        f = frame(
            "Throughput and reported cost",
            "Rates use the full request time. Cost totals cover measured calls with reported usage, excluding warm-ups.",
        )
        throughput = sorted(
            stats, key=lambda t: -stats[t]["p50_completion_tokens_per_s"]
        )
        for j, (x, width, field, scale, label) in enumerate(
            [
                (
                    0.202,
                    0.319,
                    "p50_completion_tokens_per_s",
                    1,
                    "Median completion tokens per second",
                ),
                (0.598, 0.337, "total_cost_usd", 100, "Total reported cost (US cents)"),
            ]
        ):
            ax = chart(f, [x, 0.492, width, 0.322])
            models_axis(ax, throughput)
            if j:
                ax.tick_params(labelleft=False)
            nums = [stats[t][field] * scale for t in throughput]
            bars = ax.barh(
                range(len(nums)),
                nums,
                height=0.54,
                color=[BLUE if t == REF else TEAL for t in throughput],
            )
            ax.set_xlim(0, max(nums) * 1.21)
            ax.bar_label(bars, fmt="%.3f" if j else "%.1f", padding=5, size=10)
            ax.set_xlabel(label)
        save(
            f,
            "Usage",
            "Token totals, median output rates and measured costs",
            [
                "Model",
                "Input",
                "Output",
                "Reasoning",
                "Tokens/s",
                "Chars/s",
                "Cost rows",
                "USD total",
            ],
            [
                [
                    NAMES[t],
                    s["total_prompt_tokens"],
                    s["total_completion_tokens"],
                    s["total_reasoning_tokens"],
                    s["p50_completion_tokens_per_s"],
                    s["p50_chars_per_s"],
                    s["cost_samples"],
                    s["total_cost_usd"],
                ]
                for t in throughput
                for s in [stats[t]]
            ],
            ["", "n", "n", "n", "rate", "rate", "n", "usd"],
            "Output tokens can include hidden reasoning. Character rates use visible text only. Tokenizers, caching and provider routing vary.",
        )

        f = frame(
            "Response time differences vs. GPT-OSS 20B",
            "Dots pair replies from the same scenario and round. Negative values favor the smaller model. Diamonds show medians.",
        )
        completed_rows = {
            (r["target"], r["case"], r["round"]): r for r in rows if r["status"] == "ok"
        }
        paired = {}
        for t in order:
            if t == REF:
                continue
            matches = [
                (r, completed_rows[REF, c, i])
                for (model, c, i), r in completed_rows.items()
                if model == t and (REF, c, i) in completed_rows
            ]
            delta = [(a["elapsed_ms"] - b["elapsed_ms"]) / 1000 for a, b in matches]
            paired[t] = (
                delta,
                [[a["check"] == "pass", b["check"] == "pass"] for a, b in matches],
            )
        by_gap = sorted(paired, key=lambda t: median(paired[t][0]))
        ax = chart(f, [0.20, 0.497, 0.744, 0.313])
        models_axis(ax, by_gap)
        ax.axvline(0, c=INK, lw=1.2)
        values = []
        for j, t in enumerate(by_gap):
            delta, pairs = paired[t]
            ax.scatter(
                delta,
                j + rng.uniform(-0.22, 0.22, len(delta)),
                color=[TEAL if x < 0 else "#C96A29" for x in delta],
                s=16,
                alpha=0.57,
                lw=0,
            )
            ax.scatter(
                median(delta),
                j,
                marker="D",
                s=70,
                color=INK,
                edgecolor="white",
                zorder=4,
            )
            values.append(
                [
                    NAMES[t],
                    len(delta),
                    median(delta),
                    sum(d < 0 for d in delta),
                    sum(a and b for a, b in pairs),
                    sum(a and not b for a, b in pairs),
                    sum(b and not a for a, b in pairs),
                    sum(not (a or b) for a, b in pairs),
                ]
            )
        ax.set_xlabel("Smaller model minus GPT-OSS full response time (seconds)")
        save(
            f,
            "Matched",
            "Matched completions and scheduling outcomes",
            [
                "Smaller model",
                "Pairs",
                "Δ time (s)",
                "Faster",
                "Both pass",
                "Small only",
                "GPT only",
                "Neither",
            ],
            values,
            ["", "n", "delta", "n", "n", "n", "n", "n"],
            "Δ time is the median paired difference. Faster counts pairs where the smaller model finished first. Only completed pairs are included.",
        )

    workbook(out / "Halo-tables.xlsx", all_tables, trials, source)
    for name, _, headers, data, fmts, _ in all_tables:
        path = out / (name.lower().replace(" ", "-") + ".csv")
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    h + " (fraction)" if fmt == "%" else h
                    for h, fmt in zip(headers, fmts)
                ]
            )
            writer.writerows(data)
        files.append(path)
    with ZipFile(
        out / "Halo-figures-and-tables.zip", "w", compression=ZIP_DEFLATED
    ) as bundle:
        for path in [out / "Halo-study.pdf", out / "Halo-tables.xlsx", *files]:
            bundle.write(path, path.name)
        bundle.write(Path(__file__).with_name("README.md"), "study-guide.md")
    print(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    with mpl.rc_context(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Lato", "DejaVu Sans"],
            "text.color": INK,
            "axes.labelcolor": INK,
            "axes.labelsize": 11,
            "xtick.color": MUTED,
            "ytick.color": INK,
            "axes.labelpad": 8,
            "axes.spines.top": False,
            "axes.spines.bottom": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "pdf.fonttype": 42,
            "svg.fonttype": "path",
            "svg.hashsalt": "scheduling-study",
            "text.parse_math": False,
        }
    ):
        export(parser.parse_args().folder)
