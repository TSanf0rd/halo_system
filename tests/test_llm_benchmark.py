"""Offline tests. No credentials, API calls, Google Calendar, or local LLM required."""

import csv
import json
from zipfile import ZipFile

import httpx
import pytest

from benchmarks.llm import __main__ as runner
from benchmarks.llm import cloud
from benchmarks.llm.cases import cases
from benchmarks.llm.report import summarize


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "ROOT", tmp_path)
    for name, target in cloud.TARGETS.items():
        monkeypatch.delenv(target.key_name, raising=False)
        monkeypatch.delenv(f"{name.upper()}_MODEL", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)

    def forbid(*args, **kwargs):
        pytest.fail("Unexpected network request")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbid)


def sse(content=None, finish=None):
    delta = {"content": content}
    data = {"choices": [{"delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(data)}\n\n"


@pytest.mark.parametrize("name", cloud.TARGETS)
def test_streaming_request_and_timing(name, monkeypatch):
    target = cloud.TARGETS[name]
    messages = cases("scheduling")[0].messages(False)

    def handler(request):
        assert str(request.url) == cloud.BASES[target.provider] + "/chat/completions"
        assert request.url.scheme == "https"
        assert request.headers["Authorization"] == "Bearer test-secret"
        body = json.loads(request.content)
        assert body["model"] == target.model
        assert body["stream"] and body["messages"] == messages
        assert body["max_tokens"] == 128
        stream = (
            ': keepalive\n\ndata: {"choices":[{"delta":{"reasoning":"hidden"}}]}\n\n'
            + sse(" ")
            + sse("Hello")
            + sse(" world", "stop")
            + 'data: {"model":"version","provider":"host","choices":[]}\n\ndata: [DONE]\n\n'
        )
        return httpx.Response(200, text=stream)

    clock = iter([1, 1.0625, 1.125, 1.875, 2])
    monkeypatch.setattr(cloud, "perf_counter", lambda: next(clock))
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reply = cloud.measure(client, target, "test-secret", messages, 128)
    assert reply == cloud.Reply(
        "ok", " Hello world", 125, 1000, "version", "host", 62.5, 875, 750, 2
    )


@pytest.mark.parametrize(
    ("stream", "status"),
    [
        ("data: invalid\n", "invalid_stream"),
        ('data: {"error":{"message":"secret"}}\n', "stream_error"),
        (sse("partial"), "incomplete"),
        (sse("partial", "length") + "data: [DONE]\n", "truncated"),
        (sse("") + "data: [DONE]\n", "empty"),
    ],
)
def test_broken_streams(stream, status):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=stream))
    with httpx.Client(transport=transport) as client:
        reply = cloud.measure(client, cloud.TARGETS["llama"], "key", [], 100)
    assert reply.status == status


def test_timeout():
    def timeout(request):
        raise httpx.ReadTimeout("test-secret")

    with httpx.Client(transport=httpx.MockTransport(timeout)) as client:
        reply = cloud.measure(client, cloud.TARGETS["ollama"], "key", [], 100)
    assert reply.status == "timeout"
    assert "test-secret" not in repr(reply)


def test_case_checks_and_pairing():
    complete, partial, midnight, negative, change, delete = cases("scheduling")
    assert "[Alice]:" in complete.messages(False)[1]["content"]
    assert complete.messages(False)[1] == complete.messages(True)[1]
    assert "Known information" not in complete.messages(False)[0]["content"]
    assert "Known information" in complete.messages(True)[0]["content"]
    assert "ID 7" in change.messages(False)[0]["content"]
    assert negative.score("{}") == "invalid_schema"
    assert negative.score('{"events":[]}') == "pass"
    assert midnight.score('{"events":[]}') == "wrong_count"
    assert complete.score("garbage") == "invalid_json"
    event = {
        "action": "update",
        "title": "Club",
        "existing_event_id": 7,
        "start_time": "2026-12-15T23:00:00Z",
    }
    data = json.dumps({"events": [event]})
    assert change.score(data) == "pass"
    assert delete.score(data) == "wrong_action"
    event["existing_event_id"] = 8
    assert change.score(json.dumps({"events": [event]})) == "wrong_id"
    event.update(existing_event_id=None, action="create")
    assert partial.score(json.dumps({"events": [event]})) == "wrong_confidence"
    assert complete.score(json.dumps({"events": [event]})) == "wrong_start"


def test_statistics_do_not_reward_errors_or_include_warmup():
    base = {
        "mode": "live",
        "group": "4-8B",
        "target": "llama",
        "provider": "openrouter",
        "model": "test",
        "size": "8B",
        "task": "scheduling",
        "memory": "off",
        "status": "ok",
        "check": "pass",
        "reply_format": "json",
        "warmup": False,
    }
    rows = [dict(base, first_ms=n, elapsed_ms=2 * n) for n in range(1, 21)]
    rows += [dict(rows[0], status="timeout", check="error"), dict(rows[0], warmup=True)]
    (result,) = summarize(rows)
    assert result["completed"] == 20 and result["errors"] == 1
    assert result["p95_elapsed_ms"] == 38 and result["mean_elapsed_ms"] == 21
    assert result["p50_first_ms"] == 10.5 and result["field_pass_pct"] == 95.24


def test_mock_study(tmp_path):
    assert (
        runner.main(
            [
                "--small",
                "--suite",
                "both",
                "--repeat",
                "2",
                "--warmups",
                "1",
                "--ablate-memory",
            ]
        )
        == 0
    )
    (folder,) = (tmp_path / "benchmark-results").glob("mock-*")
    with (folder / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 6 * (1 + 2 * 8 * 2)
    assert all(not r["first_ms"] and not r["elapsed_ms"] for r in rows)
    assert all(r["check"] in ("pass", "unscored") for r in rows)
    assert len({r["prompt_sha256"] for r in rows}) == 16
    with (folder / "summary.csv").open() as f:
        summary = list(csv.DictReader(f))
    assert len(summary) == 24
    assert sum(int(r["attempts"]) for r in summary) == len(rows) - 6
    assert "simulation" in (folder / "report.md").read_text()


def test_missing_keys_and_explicit_live_selection(tmp_path):
    with pytest.raises(SystemExit):
        runner.main(["--live"])
    assert runner.main(["--live", "--small"]) == 2
    assert not (tmp_path / "benchmark-results").exists()


def test_fake_live_run_redaction_and_rate_limit(tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text(
        "GEMINI_API_KEY=old-secret\nOLLAMA_API_KEY=other-secret\n"
    )
    monkeypatch.setenv("GEMINI_API_KEY", "new-secret")
    monkeypatch.setenv("GEMINI_MODEL", "replacement")
    assert runner.main(["--check"]) == 0

    def handler(self, request):
        assert "response_format" not in json.loads(request.content)
        if request.url.host == "ollama.com":
            assert request.headers["Authorization"] == "Bearer other-secret"
            return httpx.Response(429, text="sensitive-error")
        assert request.headers["Authorization"] == "Bearer new-secret"
        assert json.loads(request.content)["model"] == "replacement"
        return httpx.Response(200, text=sse("private-reply", "stop") + "data: [DONE]\n")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handler)
    assert (
        runner.main(
            [
                "--live",
                "--models",
                "gemini",
                "ollama",
                "grok",
                "--suite",
                "voice",
                "--delay",
                "0",
            ]
        )
        == 1
    )
    (folder,) = (tmp_path / "benchmark-results").glob("live-*")
    info = json.loads((folder / "run.json").read_text())
    assert info["attempted"] == 3
    assert info["missing_keys_for"] == ["grok"]
    assert info["stopped"] == {"ollama": "http_429"}
    with (folder / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert sum(r["status"] == "ok" and bool(r["first_ms"]) for r in rows) == 2
    logged = capsys.readouterr().out + "".join(
        p.read_text() for p in folder.iterdir() if p.suffix != ".zip"
    )
    with ZipFile(folder / "halo-study.zip") as bundle:
        logged += "".join(bundle.read(name).decode() for name in bundle.namelist())
        assert "comparison.html" not in bundle.namelist()
        assert str(tmp_path) not in bundle.read("run.json").decode()
    for sensitive in ("secret", "private-reply", "sensitive-error"):
        assert sensitive not in logged


def test_smoke_is_one_per_target(tmp_path):
    assert runner.main(["--models", "gemini", "ollama", "--smoke"]) == 0
    (folder,) = (tmp_path / "benchmark-results").glob("mock-*")
    assert json.loads((folder / "run.json").read_text())["attempted"] == 2
    with pytest.raises(SystemExit):
        runner.main(["--smoke", "--repeat", "2"])


def test_paired_differences_match_case_round_group_and_context():
    from benchmarks.llm.report import paired_deltas

    def row(target, ms, **kwargs):
        return {
            "mode": "live",
            "task": "voice",
            "case": "clarify",
            "round": 1,
            "target": target,
            "group": cloud.TARGETS[target].group,
            "memory": "off",
            "warmup": False,
            "status": "ok",
            "first_ms": ms,
            "elapsed_ms": 2 * ms,
            **kwargs,
        }

    trials = [
        row("gemma", 10),
        row("llama", 6),
        row("llama", 9, memory="on"),
        row("gemini", 500),
        row("llama", 300, case="confirm"),
        row("gemma", 500, status="timeout", round=2),
        row("llama", 400, round=2),
        row("gemma", 1000, warmup=True),
    ]
    model, context = paired_deltas(trials, cloud.TARGETS)
    assert model["baseline"] == "gemma" and model["pairs"] == 1
    assert model["median_delta_elapsed_ms"] == -8
    assert context["baseline"] == "llama" and context["pairs"] == 1
    assert context["median_delta_first_ms"] == 3


def test_three_keys_cover_all_models(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "GOOGLE_API_KEY=google-test\nOLLAMA_API_KEY=ollama-test\nOPENROUTER_API_KEY=router-test\n"
    )
    expected = {
        "generativelanguage.googleapis.com": "Bearer google-test",
        "ollama.com": "Bearer ollama-test",
        "openrouter.ai": "Bearer router-test",
    }
    routes = {}

    def handler(self, request):
        assert request.headers["Authorization"] == expected[request.url.host]
        payload = json.loads(request.content)
        if request.url.host == "openrouter.ai":
            assert payload["response_format"] == {"type": "json_object"}
        else:
            assert "response_format" not in payload
        if payload["model"] == cloud.TARGETS["granite"].model:
            assert payload["reasoning"] == {"effort": "none"}
        elif payload["model"] == cloud.TARGETS["gptoss"].model:
            assert payload["reasoning"] == {"effort": "low"}
        else:
            assert "reasoning" not in payload
        routes[payload["model"]] = request.url.host
        return httpx.Response(200, text=sse('{"events":[]}', "stop") + "data: [DONE]\n")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handler)
    assert (
        runner.main(["--live", "--models", *cloud.TARGETS, "--smoke", "--delay", "0"])
        == 0
    )
    assert len(routes) == 12
    for name in (
        "gemma",
        "llama",
        "ministral",
        "granite",
        "command",
        "qwen",
        "gptoss",
        "claude",
        "openai",
        "grok",
    ):
        assert routes[cloud.TARGETS[name].model] == "openrouter.ai"


@pytest.mark.parametrize(
    ("template", "form"),
    [
        ("%s", "json"),
        ("  ```JSON\n%s\n```  ", "fenced"),
        ("The result is\n```json\n%s\n```\nDone.", "prose"),
    ],
)
def test_json_wrappers_preserve_field_checks(template, form):
    complete = cases("scheduling")[0]
    event = {
        "action": "create",
        "title": "Test {meeting}",
        "start_time": "2026-12-17T14:00",
    }

    def evaluate():
        return complete.evaluate(template % json.dumps({"events": [event]}))

    result = evaluate()
    assert (result.check, result.reply_format) == ("pass", form)
    event["start_time"] = "2026-12-18T14:00"
    assert evaluate().check == "wrong_start" and evaluate().detail == "day"
    event["start_time"] = "2026-12-17T17:00"
    assert evaluate().check == "wrong_start" and evaluate().detail == "clock"
    event["attendees"] = ["Sensitive name"]
    result = evaluate()
    assert result.check == "invalid_schema"
    assert "attendees" in result.detail and "Sensitive" not in repr(result)


@pytest.mark.parametrize(
    "text",
    [
        '{"events":[]} {"events":[]}',
        'Here is an array [{"events":[]}]',
        'Here is an unfinished object {"inner":{"events":[]}',
        'here is the JSON ```json\n{"events":[]}\n``` and another {"events":[]}',
    ],
)
def test_ambiguous_or_malformed_json_does_not_pass(text):
    negative = cases("scheduling")[3]
    assert negative.evaluate(text).check == "invalid_json"


def test_date_alone_cannot_pass_midnight_case():
    midnight = cases("scheduling")[2]
    assert (
        midnight.score(
            '{"events":[{"title":"Walk","start_time":"2026-12-15","action":"create"}]}'
        )
        == "missing_time"
    )


def test_summary_separates_format_from_correctness():
    base = {
        "warmup": False,
        "mode": "live",
        "group": "4-8B",
        "target": "llama",
        "provider": "openrouter",
        "model": "test",
        "size": "8B",
        "task": "scheduling",
        "memory": "off",
        "status": "ok",
        "first_ms": 10,
        "elapsed_ms": 20,
    }
    records = [
        dict(base, reply_format="fenced", check="pass"),
        dict(base, reply_format="json", check="wrong_start"),
        dict(base, reply_format="json", check="invalid_schema"),
        dict(base, reply_format="invalid", check="invalid_json"),
        dict(base, reply_format="", check="error", status="truncated"),
    ]
    (summary,) = summarize(records)
    assert summary["field_pass_pct"] == 20
    assert summary["plain_json_pct"] == 40
    assert summary["wrapped_replies"] == 1
    assert summary["schema_failures"] == 2
    assert summary["errors"] == 1


def test_resume_keeps_rate_limit_and_sends_only_unattempted_cases(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    attempts = []

    def fake_measure(client, target, key, messages, limit, **kwargs):
        attempts.append((target.model, messages[1]["content"]))
        if (
            target == cloud.TARGETS["qwen"]
            and len([a for a in attempts if a[0] == target.model]) == 2
        ):
            return cloud.Reply("http_429", elapsed_ms=10)
        return cloud.Reply("ok", "Hi.", 20, 100)

    monkeypatch.setattr(runner, "measure", fake_measure)
    args = [
        "--live",
        "--models",
        "llama",
        "qwen",
        "--suite",
        "voice",
        "--warmups",
        "1",
        "--delay",
        "0",
    ]
    assert runner.main(args) == 1
    output = tmp_path / "benchmark-results"
    (original,) = output.glob("live-*")
    original_bytes = (original / "trials.csv").read_bytes()
    assert len(attempts) == 5
    assert runner.main([*args, "--resume", str(original), "--seed", "99"]) == 2
    assert len(attempts) == 5
    assert runner.main([*args, "--resume", str(original)]) == 1
    assert len(attempts) == 6
    assert attempts[-1][0] == cloud.TARGETS["qwen"].model
    (continued,) = set(output.glob("live-*")) - {original}
    assert (original / "trials.csv").read_bytes() == original_bytes
    info = json.loads((continued / "run.json").read_text())
    assert info["carried_forward"] == 5 and info["attempted"] == 6
    with (continued / "trials.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert sum(r["status"] == "http_429" for r in rows) == 1
    assert len({(r["target"], r["case"]) for r in rows if r["warmup"] == "False"}) == 4
    with (continued / "summary.csv").open() as f:
        summary = list(csv.DictReader(f))
    assert sum(int(r["completed"]) for r in summary) == 3
    assert runner.main([*args, "--resume", str(continued)]) == 0
    assert len(attempts) == 6


def test_usage_and_buffering(monkeypatch):
    usage = {
        "prompt_tokens": 1064,
        "completion_tokens": 210,
        "completion_tokens_details": {"reasoning_tokens": 73},
        "prompt_tokens_details": {"cached_tokens": 0},
        "cost": 0.00025648,
    }

    def handler(request):
        body = json.loads(request.content)
        assert body["stream_options"]["include_usage"]
        meta = json.dumps({"usage": usage, "choices": []})
        return httpx.Response(
            200, text=sse("hello", "stop") + f"data: {meta}\n\ndata: [DONE]\n"
        )

    clock = iter([0, 0.25, 1.5, 2])
    monkeypatch.setattr(cloud, "perf_counter", lambda: next(clock))
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        reply = cloud.measure(client, cloud.TARGETS["gptoss"], "fake", [], 1024)
    metrics = reply.metrics()
    assert metrics["headers_ms"] == 250
    assert metrics["last_text_ms"] == metrics["first_ms"] == 1500
    assert metrics["max_gap_ms"] is None and metrics["visible_chunks"] == 1
    assert metrics["completion_tokens_per_s"] == 105
    assert metrics["chars_per_s"] == 2.5
    assert metrics["reasoning_tokens"] == 73 and metrics["cached_tokens"] == 0
    assert metrics["cost_usd"] == usage["cost"]
    assert cloud.Reply("ok", "x", 1, 2).metrics()["completion_tokens_per_s"] is None


def test_truncation_preserves_late_usage():
    stream = (
        sse("partial", "length")
        + 'data: {"usage":{"completion_tokens":128},"choices":[]}\n\ndata: [DONE]\n'
    )
    with httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=stream))
    ) as client:
        reply = cloud.measure(client, cloud.TARGETS["gptoss"], "key", [], 128)
    assert reply.status == "truncated" and reply.completion_tokens == 128
    assert reply.metrics()["completion_tokens_per_s"] is None


def test_deadline_summary_and_no_cost_imputation():
    base = {
        "warmup": False,
        "mode": "live",
        "group": "reference",
        "target": "gptoss",
        "provider": "openrouter",
        "model": "test",
        "size": "20B",
        "task": "scheduling",
        "memory": "off",
        "status": "ok",
        "first_ms": 50,
        "reply_format": "json",
        "check": "pass",
    }
    rows = [
        dict(base, elapsed_ms=1000, cost_usd=0.01),
        dict(base, elapsed_ms=2000, cost_usd=0.0),
        dict(base, elapsed_ms=2000.1, cost_usd=None),
        dict(base, elapsed_ms=100, check="wrong_id"),
        dict(base, elapsed_ms=1, status="timeout", check="error"),
        dict(base, elapsed_ms=1, warmup=True, cost_usd=1),
    ]
    (result,) = summarize(rows)
    assert [result[f"passed_within_{n}s_pct"] for n in [1, 2, 3]] == [20, 40, 60]
    assert result["p50_passed_elapsed_ms"] == 2000
    assert result["completion_pct"] == 80 and result["p50_elapsed_ms"] == 1500
    assert result["min_elapsed_ms"] == 100 and result["p99_elapsed_ms"] == 2000.1
    assert result["cost_samples"] == 2 and result["total_cost_usd"] == 0.01


def test_comparison_outputs_and_offline_rebuild(tmp_path, monkeypatch):
    from benchmarks.llm import report

    monkeypatch.setenv("OPENROUTER_API_KEY", "fake-credential")

    def fake_measure(client, target, key, messages, limit, **kwargs):
        return cloud.Reply(
            "ok",
            '{"events":[],"summary":"fake-completion"}',
            90,
            500 if target.size == "20B" else 800,
            completion_tokens=10,
            cost_usd=0.0002,
        )

    monkeypatch.setattr(runner, "measure", fake_measure)
    assert (
        runner.main(["--comparison", "--live", "--delay", "0", "--warmups", "1"]) == 0
    )
    (folder,) = (tmp_path / "benchmark-results").glob("live-*")
    rows = report.read_trials(folder)
    assert len(rows) == 49
    assert {r["target"] for r in rows if r["group"] == "reference"} == {"gptoss"}
    with (folder / "vs_gptoss.csv").open() as f:
        pairs = list(csv.DictReader(f))
    assert len(pairs) == 6 and all(
        r["pairs"] == "6" and r["median_delta_elapsed_ms"] == "300.0" for r in pairs
    )
    with ZipFile(folder / "halo-study.zip") as z:
        assert z.testzip() is None
        assert {
            "comparison.html",
            "by_round.csv",
            "by_upstream.csv",
            "by_cache.csv",
            "outcomes.csv",
            "by_case.csv",
            "vs_gptoss.csv",
        } <= set(z.namelist())
        assert b"fake-completion" not in z.read("comparison.html")
        assert b"fake-credential" not in z.read("comparison.html")
        assert b"__BENCHMARK_DATA__" not in z.read("comparison.html")
    before = (folder / "summary.csv").read_bytes()
    monkeypatch.setattr("sys.argv", ["report", str(folder)])
    report.main()
    assert (folder / "summary.csv").read_bytes() == before


def test_interrupted_trial_continues_only_missing_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    sent = []

    def simulate(client, target, key, messages, limit, **kwargs):
        if len(sent) == 2:
            raise KeyboardInterrupt
        sent.append(target.model)
        return cloud.Reply("ok", '{"events":[]}', 10, 50, completion_tokens=3)

    monkeypatch.setattr(runner, "measure", simulate)
    args = ["--live", "--comparison", "--smoke", "--delay", "0"]
    with pytest.raises(KeyboardInterrupt):
        runner.main(args)
    out = tmp_path / "benchmark-results"
    (original,) = out.glob("live-*")
    assert "attempted" not in json.loads((original / "run.json").read_text())

    def finish(client, target, key, messages, limit, **kwargs):
        sent.append(target.model)
        return cloud.Reply("ok", '{"events":[]}', 10, 50, completion_tokens=3)

    monkeypatch.setattr(runner, "measure", finish)
    assert runner.main([*args, "--resume", str(original)]) == 0
    (continued,) = set(out.glob("live-*")) - {original}
    config = json.loads((continued / "run.json").read_text())
    assert config["attempted"] == 7 and config["carried_forward"] == 2
    assert len(set(sent)) == len(sent) == 7
    with (original / "trials.csv").open("a") as f:
        f.write("incomplete,row\n")
    assert runner.main([*args, "--resume", str(original)]) == 2
    assert len(sent) == 7
