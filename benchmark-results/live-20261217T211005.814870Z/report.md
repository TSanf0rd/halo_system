# Halo LLM study — Cloud measurements

Latencies in ms for completed streams only. Warm-ups are excluded. Scheduling field checks count errors as failures. Voice replies are unscored.

| Group | Target | Task | Memory | Completed / tried | First p50 | First p95 | Total mean | Total p50 | Total p95 | Plain JSON % | Schema failures | Field pass % |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4-8B | command | scheduling | off | 60/60 | 208.905 | 376.927 | 1973.632 | 2196.195 | 3060.12 | 100.0 | 0 | 48.33 |
| 4-8B | gemma | scheduling | off | 60/60 | 324.995 | 1676.546 | 1644.438 | 1042.089 | 4974.667 | 100.0 | 13 | 61.67 |
| 4-8B | granite | scheduling | off | 60/60 | 208.871 | 586.824 | 1983.859 | 1876.308 | 3770.097 | 100.0 | 0 | 71.67 |
| 4-8B | llama | scheduling | off | 60/60 | 481.591 | 834.279 | 589.363 | 493.406 | 843.916 | 100.0 | 4 | 56.67 |
| 4-8B | ministral | scheduling | off | 60/60 | 415.24 | 852.685 | 1980.905 | 1990.378 | 3032.671 | 100.0 | 0 | 80.0 |
| 4-8B | qwen | scheduling | off | 59/60 | 305.806 | 615.925 | 1541.466 | 1709.202 | 2486.812 | 98.33 | 0 | 51.67 |
| reference | gptoss | scheduling | off | 60/60 | 1048.984 | 2214.197 | 1860.503 | 1967.936 | 3442.602 | 100.0 | 0 | 90.0 |

## Response quality and throughput

| Target | Task | Memory | Pass ≤1s | Pass ≤2s | Pass ≤3s | Median tokens/s | Cost samples | Reported USD |
|---|---|---|---:|---:|---:|---:|---:|---:|
| command | scheduling | off | 9 | 17 | 28 | 72.514 | 60 | 0.0034578 |
| gemma | scheduling | off | 17 | 28 | 32 | 87.176 | 60 | 0.002769485 |
| granite | scheduling | off | 9 | 21 | 35 | 96.139 | 60 | 0.00272625 |
| llama | scheduling | off | 34 | 34 | 34 | 226.562 | 60 | 0.00309869 |
| ministral | scheduling | off | 9 | 26 | 45 | 90.672 | 60 | 0.006129 |
| qwen | scheduling | off | 9 | 23 | 31 | 97.621 | 59 | 0.01363463 |
| gptoss | scheduling | off | 16 | 30 | 48 | 92.046 | 60 | 0.005498107 |

Deadline counts include only replies passing the field checks. Rates use all attempts.
Tokens per second include provider-reported reasoning tokens and the full request time.
Costs include only reported amounts on measured requests. Missing values are left blank.

See `by_case.csv`, `by_round.csv`, `by_upstream.csv` and `outcomes.csv` for breakdowns.
See `vs_gptoss.csv` for matched comparisons against GPT-OSS 20B.

See `paired.csv` for matched differences. Negative values mean faster responses.

See `trials.csv` for individual requests and `run.json` for run settings.
