# Halo cloud LLM latency study

Measure how quickly each cloud model starts and finishes a reply on the same Halo tasks. The primary comparison uses models marketed in the 4B–8B size range. A separate reference group covers popular hosted APIs. The optional memory ablation changes one input while holding the model and case fixed.

## Start offline

From the repository root use Python 3.11 or later. The first two commands create a fresh environment. Skip them if you already have one active.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r benchmarks/llm/requirements.txt
test -f .env || install -m 600 .env.example .env
python -m benchmarks.llm --check
python -m pytest tests/test_llm_benchmark.py -q
python -m benchmarks.llm --suite both --ablate-memory --repeat 2 --warmups 1
```

The final command simulates 396 requests using canned replies. Mock reports leave latency and aggregate field pass rates blank. The tests exercise the HTTP streaming parser and timing with synthetic responses. No local model, Ollama daemon, backend, Google Calendar login or audio service is needed.

## Choose targets

Put keys in the root `.env` and leave unused keys blank. Exported environment variables take precedence. `--check` shows key presence only. The runner also accepts `GOOGLE_API_KEY` as a fallback for `GEMINI_API_KEY`.

| Group | CLI name | Default cloud model | Key |
|---|---|---|---|
| 4B–8B | `gemma` | [Gemma 3 4B](https://openrouter.ai/google/gemma-3-4b-it) | `OPENROUTER_API_KEY` |
| 4B–8B | `llama` | [Llama 3.1 8B Instruct](https://openrouter.ai/meta-llama/llama-3.1-8b-instruct) | `OPENROUTER_API_KEY` |
| 4B–8B | `ministral` | [Ministral 3 8B](https://openrouter.ai/mistralai/ministral-8b-2512) | `OPENROUTER_API_KEY` |
| 4B–8B | `granite` | [IBM Granite 4.2 8B](https://openrouter.ai/ibm-granite/granite-4.2-8b) | `OPENROUTER_API_KEY` |
| 4B–8B | `qwen` | [Qwen3 VL 8B Instruct](https://openrouter.ai/qwen/qwen3-vl-8b-instruct) | `OPENROUTER_API_KEY` |
| 4B–8B | `command` | [Cohere Command R7B](https://openrouter.ai/cohere/command-r7b-12-2024) | `OPENROUTER_API_KEY` |
| Reference | `gptoss` | [GPT-OSS 20B](https://openrouter.ai/openai/gpt-oss-20b) | `OPENROUTER_API_KEY` |
| Reference | `gemini` | [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) | `GEMINI_API_KEY` |
| Reference | `ollama` | [Ollama Cloud](https://docs.ollama.com/cloud) with `gpt-oss:20b` | `OLLAMA_API_KEY` |
| Reference | `claude` | [Claude Haiku 4.5](https://openrouter.ai/anthropic/claude-haiku-4.5) | `OPENROUTER_API_KEY` |
| Reference | `openai` | [GPT-5.4 mini](https://openrouter.ai/openai/gpt-5.4-mini) | `OPENROUTER_API_KEY` |
| Reference | `grok` | [Grok 4.7](https://openrouter.ai/x-ai/grok-4.7) | `OPENROUTER_API_KEY` |

Three keys cover all twelve targets. The [OpenRouter account](https://openrouter.ai/settings/keys) handles the 4B–8B group plus GPT-OSS, Claude, GPT and Grok. Check credits and model access before running. OpenRouter timings include routing to the upstream provider. Gemini and [Ollama Cloud](https://ollama.com/api/tags) use their own endpoints. Reference models have unverified sizes or fall outside the range.

Use `--comparison` to keep the same gateway and JSON mode across all six smaller models and the GPT-OSS 20B reference. `--small` keeps only the six 4B–8B models. The label 20B follows the model name. [OpenRouter's specification](https://openrouter.ai/openai/gpt-oss-20b) lists 21B total parameters and 3.6B active per forward pass. The separate `ollama` option runs through Ollama Cloud and is excluded from `--comparison`.

The optional `*_MODEL` settings in `.env.example` change unpinned reference model IDs. To change the size-controlled set, edit `TARGETS` in [cloud.py](cloud.py) after checking the size and availability of the replacement. These choices only affect the study.

## Run live

**Live requests consume quota and may cost money.** The runner sends the selected fixture text and Halo prompts to the selected providers. Review [the three example transcripts](../../tests/transcripts/) and [the fixed cases](cases.py) before running. Keep patient information out of these fixtures. The runner reads no live calendar, personal memory records or recordings.

```bash
# Check configuration offline, then make one request per named model.
python -m benchmarks.llm --check
python -m benchmarks.llm --live --models gemini ollama llama --smoke

# Six scheduling cases per model, 12 requests total with both keys.
python -m benchmarks.llm --live --models gemini ollama --delay 5

# Size-controlled smoke test, then 186 requests including six warm-ups.
python -m benchmarks.llm --live --small --smoke
python -m benchmarks.llm --live --small --repeat 5 --warmups 1

# Seven models, six cases and ten rounds. 420 measured requests and seven warm-ups.
python -m benchmarks.llm --live --comparison --repeat 10 --warmups 1

# Optional memory ablation for scheduling and voice, 192 requests.
python -m benchmarks.llm --live --small --suite both --repeat 2 --ablate-memory

# Optional hosted references, one request each.
python -m benchmarks.llm --live --models gemini claude openai grok ollama --smoke
```

Use `--models llama gemma` to select a subset and make Llama the baseline. Every live command requires `--models`, `--comparison` or `--small`. Without `--live` the same options preview the request count offline. Each selected model gets the specified number of warm-ups plus one call per case, round and memory condition. Warm-ups use the first case without memory.

The runner skips missing keys. HTTP 400, 401, 402, 403, 404 or 429 stops that target for the rest of the run. Check model access, credentials and credits, or increase `--delay` for rate limits. Calls are sequential, with a default one-second pause, no automatic retries and a 60-second HTTP inactivity timeout. Partial runs exit with code 1. No usable keys or invalid arguments exit with code 2. Failed field checks alone do not change the exit code.

After a rate limit clears or an interrupted process exits, repeat the original live command with `--resume` pointing to the earlier run directory. Never resume an active run. Each finished request is flushed to the trial CSV. A request interrupted before it was recorded could be billed again. For example, with `RUN_DIR` set to the directory printed by the five-round size-controlled trial, run

```bash
python -m benchmarks.llm --live --small --repeat 5 --warmups 1 --resume "$RUN_DIR" --delay 5
```

Use `--model-delay 5` to leave at least five seconds between the end of a request and the next one to the same target while keeping the ordinary inter-request delay for other models.

The runner checks the trial settings and earlier prompt fingerprints, copies all attempted rows into a new directory and sends only missing requests. Earlier failures stay in the denominator, so a complete run with a carried-over HTTP 429 still exits with code 1. Check `attempted`, `planned` and `carried_forward` in the new manifest. Continued requests run later, which can affect latency comparisons.

## What the study measures

- **Scheduling** uses Halo's transcript parser and [extraction prompts](../../scheduling/prompts.py) with a fixed Chicago clock on Monday, December 14, 2026 at 10 a.m. Cases cover a confirmed appointment, incomplete outing, midnight walk, vague non-event, rescheduling and cancellation. The last two use a synthetic calendar entry.
- **Voice** uses the [VIVA system prompt](../../transcription/viva/viva_prompts.py) for clarification and confirmation. It measures the text-generation stage. Audio capture, speech synthesis and voice quality are outside this study.
- **Memory ablation** pairs the default prompt with one containing the synthetic fact that Bob is Alice's son. It measures the effect of including this context. Database retrieval time is excluded.
- **Controls** include identical messages per case and condition, a common streaming Chat Completions interface, a requested 1,024-token cap and a fresh HTTP connection per call. A seeded shuffle varies case order and the order of models and memory settings within a case. Providers control caching and decoding defaults. We request [reasoning effort](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) `none` for Granite and `low` for GPT-OSS so both have room for a visible answer within the shared cap. Halo's production Gemini path additionally enforces a response schema and retries malformed responses.

## Scheduling output protocol

Starting with `scheduling-json-v2`, each scheduling prompt specifies the local weekday, timezone, missing-time convention and JSON-only output. OpenRouter scheduling requests also request JSON object mode. Voice prompts remain free text. The original benchmark used prompt-only output and a stricter wrapper check. Changes across those versions reflect both the output protocol and model behavior. Keep the original results separate.

The scorer accepts a single JSON object, optionally enclosed by a Markdown fence or surrounded by prose. It rejects ambiguous multiple objects and invalid field types. The `reply_format` column distinguishes plain JSON, fenced JSON, prose and invalid output. The `check` column records the first failure or a pass. The `check_detail` column identifies schema fields and distinguishes day versus clock errors without storing the reply.

`plain_json_pct` measures how often the full reply parses as JSON before removing wrappers, divided by all measured attempts. `schema_failures` counts completed replies that failed JSON decoding or the structural checks. A parseable response can still have an incorrect time, action or ID. Use `field_pass_pct` to include those checks. Transport errors and truncations are reported separately and count against both percentages.

## Read the results

Each run creates a timestamped directory under `benchmark-results/`. It contains no saved request headers, prompts, raw completions or HTTP error bodies.

| File | How to use it |
|---|---|
| `halo-study.zip` | Live results bundle including the guide and a manifest with local directory paths removed. |
| `comparison.html` | Open this self-contained report locally for live scheduling results. Filter by case, time budget, metric and memory condition. |
| `report.md` | Compare completion counts, median and p95 latency, and scheduling checks by task and condition. |
| `trials.csv` | Audit each attempt, including warm-ups, failures, response length in characters, prompt hash and served model or upstream when reported. |
| `summary.csv` | Use mean, median and nearest-rank p95 for completed streams. Failed attempts remain in the counts. Created when measured attempts exist. |
| `by_case.csv`, `by_round.csv`, `by_upstream.csv` | Break down the same metrics by scenario, round or reported upstream. A blank upstream means the service provided no name. |
| `by_cache.csv` | Compare replies with positive, zero or unknown cached input tokens on the same upstream. Provider routing and cache use are observational. |
| `outcomes.csv` | Counts of passes, field failures and request errors by target and case. Only the first failure per attempt is recorded. |
| `vs_gptoss.csv` | Compare each model directly with GPT-OSS on the same completed case, round and memory setting. Negative latency deltas favor the smaller model. |
| `paired.csv` | Compare successful live trials matched by case and round. The baseline is the first configured target in each group. Memory comparisons use the same model with memory off. Negative median differences mean faster replies. Created when pairs exist. |
| `run.json` | Check settings, models, planned and attempted requests, skipped keys and stopped targets. |

`first_ms` measures time until the first non-whitespace reply text. Hidden reasoning and stream metadata do not count as visible output. `elapsed_ms` measures time to stream completion or failure. Both include network setup and provider queueing. Prompt construction, scoring and the delay between requests are excluded.

`field_pass_pct` counts the fraction of measured scheduling attempts passing the selected field checks. Errors count as failures. The scorer requires a JSON events array and checks count, a nonempty title for events, explicit action, existing ID and local start minute. The incomplete case checks only the day and low confidence for timing. Integer IDs are normalized to strings for Halo's schema. The score leaves title meaning, end time, location, attendees and overall safety unevaluated.

## Export plots and tables

For a completed seven-model `--comparison` scheduling run with memory off, set `RUN_DIR` to the run directory containing `trials.csv` and `summary.csv`. From the repository root, run

```bash
python -m pip install -r benchmarks/llm/requirements-plots.txt
python -m benchmarks.llm.plots "$RUN_DIR"
```

The exporter checks the trial grid, prompt hashes and summary values offline. It writes a seven-page PDF, an Excel workbook, individual PNG and SVG figures and tables, eight CSV tables and a ZIP to `$RUN_DIR/plots/`. The Trials sheet keeps the warm-ups for auditing. All charts and summaries exclude them. Rates in the CSV tables are fractions. The workbook displays them as percentages.

## Reading the expanded metrics

- `headers_ms` measures time until response headers arrive. `last_text_ms` measures time to the last non-whitespace text chunk. `max_gap_ms` is the longest gap between visible text chunks. It stays blank for a single buffered reply. Chunks can contain many tokens.
- `first_ms` and `elapsed_ms` summaries include minimum, mean, sample standard deviation, median, nearest-rank p25, p75, p90, p95, p99 and maximum. With 60 samples the p99 is the maximum. Compare p95 alongside the median and sample count.
- `p50_passed_elapsed_ms` and `p50_passed_first_ms` restrict latency to passing replies. Compare these with the pass count because a model that succeeds only on easy cases can appear faster.
- `passed_within_1s`, `passed_within_2s` and `passed_within_3s` count completed replies passing the field checks by each inclusive deadline. Their percentage columns divide by all measured attempts. These thresholds are exploratory. Voice replies have no field score.
- `completion_tokens_per_s` divides the provider's completion token count by full client-observed seconds. This includes reasoning when counted by the provider, network overhead and waiting. `chars_per_s` uses visible output length. Neither measures isolated decoder speed. Providers use different tokenizers.
- `cost_usd`, prompt, completion, cached and reasoning tokens come from [reported API usage](https://openrouter.ai/docs/cookbook/administration/usage-accounting). Totals include all measured attempts with data. The median uses completed requests with data. Missing values stay blank. `cost_samples` and `usage_samples` indicate coverage. Summaries exclude warm-ups, which can still incur charges. Use the trial rows to inspect warm-up usage.
- Matched comparisons count successful streams on both sides even when field checks fail. `faster_pairs` counts lower full response times, `both_pass` counts two passing responses, and `target_only_pass` and `baseline_only_pass` count disagreements. Absolute per-model rates still include failed requests.
- To rebuild reports offline for a finished metrics version 2 run, set `RUN_DIR` to its directory and run `python -m benchmarks.llm.report "$RUN_DIR"`. This refreshes the derived tables, report and bundle without editing the trial rows or contacting a provider.

For a study, report the number of paired completions, failure counts and field pass rates alongside latency. With fewer than 20 completions, nearest-rank p95 equals the maximum. Repeat at different times and keep the machine, network, prompt hashes and settings consistent. Cloud routing, model revisions, load, caching, output length and reasoning can all affect latency. These measurements support comparisons of deployed configurations. They cannot isolate the effect of parameter count alone.
