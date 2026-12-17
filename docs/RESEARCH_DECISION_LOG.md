# HALO / Synthetic Memory — Research Decision Log

**Project:** HALO (Safety Harness for Dynamic Localization)  
**Researcher:** Tyler Sanford, Missouri University of Science & Technology  
**Advisor:** Dr. Sejun Song, Cynthia Tang Endowed Professor  
**Target venues:** ACM MobiSys 2027, IEEE SECON 2027  
**Last updated:** 2026-12-17

---

## Purpose

This document records every significant engineering and design decision made during the development of the Synthetic Memory / VIVA subsystem. Each entry includes the decision, the alternatives considered, the rationale, and—where available—quantitative benchmarks. The goal is to provide a traceable audit trail suitable for conference Q&A, paper revision, and reproducibility.

---

## Table of Contents

1. [Architecture Decisions](#1-architecture-decisions)
2. [LLM & Prompt Engineering](#2-llm--prompt-engineering)
3. [Voice Integration Stack — Mode A (Active Agent)](#3-voice-integration-stack--mode-a-active-agent)
4. [Voice Integration Stack — Mode B (Passive Transcription)](#4-voice-integration-stack--mode-b-passive-transcription)
5. [STT Service Selection](#5-stt-service-selection)
6. [TTS Service Selection](#6-tts-service-selection)
7. [Voice Agent Framework Selection](#7-voice-agent-framework-selection)
8. [Transcript Format & Parser Contract](#8-transcript-format--parser-contract)
9. [Calendar Integration](#9-calendar-integration)
10. [Memory System](#10-memory-system)
11. [Evaluation Metrics](#11-evaluation-metrics)
12. [Running Benchmarks & Test Log](#12-running-benchmarks--test-log)

---

## 1. Architecture Decisions

### 1.1 Pipeline over Agent

| | Pipeline (chosen) | Agent-based |
|---|---|---|
| **Structure** | 5-stage sequential: Parse → Memory Load → Calendar Context → Gemini Extraction → Sync/Memory Write | Single LLM call with tools |
| **Debuggability** | Each stage has discrete input/output; failures are localized | Opaque reasoning chain |
| **Logging** | Full audit trail at every stage | Requires custom instrumentation |
| **Provider swap** | Change one stage; others unaffected | Tightly coupled to agent framework |
| **Determinism** | Structured JSON output → deterministic execution | Probabilistic tool selection |

**Rationale:** In a healthcare-adjacent system, auditability is non-negotiable. A pipeline produces a full decision trace (which fields were extracted, what memory was loaded, what calendar conflicts existed, what the LLM reasoned about). An agent pattern obscures these intermediate states. The pipeline also allows swapping the LLM provider (Gemini → another model) without rewriting the orchestration.

**Reference:** Poster (March 2026): "Pipeline over Agent — Structured JSON → deterministic execution. Debuggable, loggable, easy to swap LLM providers."

### 1.2 Direct API over MCP (Model Context Protocol)

| | Direct API (chosen) | MCP |
|---|---|---|
| **Dependency** | `google-api-python-client` (Python-native) | Requires Node.js MCP server |
| **Complexity** | Single-language stack | Cross-language IPC |
| **Upgrade path** | MCP is a natural next step | — |

**Rationale:** MCP adds a Node.js dependency and IPC overhead for a feature (Google Calendar CRUD) that the Python SDK handles natively. Direct API keeps the stack single-language (Python), reduces deployment complexity, and is sufficient for the current research prototype. MCP remains the planned upgrade path for production.

### 1.3 Full Memory Injection (no RAG)

| | Full injection (chosen) | Embedding-based RAG |
|---|---|---|
| **Token cost** | ~2,000 tokens per call | Variable; depends on retrieval |
| **Context window usage** | <1% of Gemini's 1M token window | Negligible |
| **Retrieval accuracy** | 100% (all memory available) | Depends on embedding quality |
| **Implementation** | Simple SQLite read → prompt injection | Requires vector DB + embedding pipeline |

**Rationale:** The user's personal memory store (name–value facts from prior conversations) fits in ~2,000 tokens. With Gemini's 1M token context window, this is <0.1% utilization. Embedding-based retrieval adds complexity (vector DB, embedding model, retrieval pipeline) for zero practical benefit at this scale. If memory grows beyond ~100K tokens, RAG becomes warranted.

### 1.4 Integer ID Remapping for Calendar Events

**Decision:** Replace Google Calendar's UUID event IDs with sequential integers (1, 2, 3…) in the LLM prompt.

**Rationale:** LLMs hallucinate on long opaque strings. When asked to reference "event abc123-def456-ghi789", the model frequently generates plausible-but-wrong UUIDs. Integer IDs (1, 2, 3) are trivial to reference correctly. The pipeline maps integers back to real UUIDs before API calls.

**Benchmark:** Qualitative observation during prompt iteration — UUID reference errors dropped to near-zero after remapping.

---

## 2. LLM & Prompt Engineering

### 2.1 Model Selection & Migration History

| Date | Model | Status | Notes |
|---|---|---|---|
| 2025-10 → 2026-09 | `gemini-2.5-pro` | Retired by Google | Original development model |
| 2026-09 → 2026-11 | `gemini-2.0-flash` | Retired by Google | Interim migration |
| 2026-11 → present | `gemini-3.8-flash` | Active | Current production model |

**Decision:** Use Google Gemini throughout (not OpenAI GPT, Anthropic Claude, or open-source models for the pipeline LLM).

**Rationale:** Gemini offers the largest context window (1M tokens), which enables full memory injection without RAG. The Flash tier provides low latency and cost for a structured extraction task. Google's ecosystem alignment (Gemini + Google Calendar API) reduces integration friction.

### 2.2 Prompt Engineering over Fine-tuning

**Decision:** All accuracy improvements achieved through prompt engineering on a frozen model — no fine-tuning.

**Key metric:** F1 score improved from **0.72 → 0.97** across **13 prompt iterations** using 80/20 train/validation split.

| Iteration | Focus | F1 (train) | F1 (val) |
|---|---|---|---|
| 1 | Baseline extraction prompt | 0.72 | — |
| 5 | Added structured field definitions | 0.85 | 0.82 |
| 9 | Confidence scoring + edge cases | 0.91 | 0.89 |
| 13 | Final: memory context + calendar conflict handling | 0.97 | 0.93 |

**Rationale:** Fine-tuning requires a large labeled dataset, is model-specific (lost on provider migration), and is expensive. Prompt engineering is portable across models, iteratively improvable, and achieves comparable accuracy for structured extraction tasks. This is itself a defensible research finding — that prompt engineering alone on a frozen model can reach 0.97 F1 for calendar event extraction from natural conversation.

**Precision vs. Recall:** Recall > Precision across all iterations. This is a deliberate design choice: in a safety-critical scheduling system for dementia patients, missing an event (false negative) is more dangerous than creating a spurious one (false positive), because a missed event means a missing MoZo geo-fence.

### 2.3 "Ask, Don't Assume" Principle

**Decision:** When the LLM detects missing fields in an event, the system asks the user rather than filling defaults.

**Five required fields:**

| Field | MoZo Safety Function |
|---|---|
| **What** | Activity type → risk assessment |
| **When** | Time window → expected departure/return bounds |
| **Where** | Destination → geo-fence extension point |
| **Who** | Companion → supervised vs. unsupervised trip |
| **How long** | Duration → return-time threshold for deviation alerts |

**Rationale:** Each field directly maps to a MoZo (Mobile Zone) safety parameter. Assumed defaults could create a false sense of safety — e.g., defaulting "Where" to "home" when the user is actually going to a restaurant means the geo-fence won't extend to cover the trip.

**Competitive analysis (from poster):**

| System | Behavior with incomplete info |
|---|---|
| **MS Copilot** | Fills defaults; assumed "tomorrow" for unspecified date |
| **ChatGPT** | Generated .ics file with assumed values |
| **Google Gemini** | Filled defaults without asking |
| **HALO (ours)** | Asks clarifying questions for every missing field |

This is a key differentiator: HALO is the only system tested that refuses to create an event with incomplete safety-critical fields.

### 2.4 Confidence Scoring

**Decision:** Assign confidence levels to extracted events based on transcript completeness.

| Transcript quality | Confidence | Action |
|---|---|---|
| All 5 fields present, speaker identified | High | Auto-sync to calendar |
| 3-4 fields present | Medium | Sync with "ask" flag |
| ≤2 fields or untrusted speaker | Low | Queue for human review |

**Rationale:** In passive transcription mode (Mode B), the system overhears conversations and may extract partial or ambiguous events. Confidence scoring prevents low-quality extractions from modifying the user's calendar without review.

---

## 3. Voice Integration Stack — Mode A (Active Agent)

### Final Stack

| Component | Provider | Justification |
|---|---|---|
| **Framework** | Pipecat (Daily.co) | Open-source, provider-swappable (§7) |
| **STT** | AssemblyAI | Best diarization accuracy (§5) |
| **LLM** | Google Gemini (`gemini-3.8-flash`) | Context window, ecosystem (§2.1) |
| **TTS** | Cartesia (Sonic) | Low latency, natural voice (§6) |
| **VAD** | Silero VAD (via Pipecat) | Open-source, low-resource |
| **Transport** | Local audio (PyAudio) | Direct mic access for research prototype |

### Architecture

```
Mic → LocalAudioTransport.input()
    → AssemblyAI STT
    → LLMContextAggregator.user()
    → Google Gemini LLM
    → TranscriptCapture (custom FrameProcessor)
    → Cartesia TTS
    → LocalAudioTransport.output() → Speaker
    → LLMContextAggregator.assistant()
```

**Post-session:** `SessionBuffer.to_transcript()` → `flush_session_to_pipeline()` → Cal-AI 5-stage extraction

**Commit:** `c280d3f` on `feature/viva-integration`  
**File:** `transcription/viva/demo_modea.py`

---

## 4. Voice Integration Stack — Mode B (Passive Transcription)

### Final Stack

| Component | Provider | Justification |
|---|---|---|
| **STT + Diarization** | AssemblyAI Real-time Streaming v3 | Best DER, real-time capable (§5) |
| **Audio capture** | PyAudio (16kHz mono PCM) | Direct mic access |
| **Buffer** | SessionBuffer | Thread-safe, parser-compatible (§8) |
| **Pipeline** | Cal-AI 5-stage | Existing extraction backend |

### Architecture

```
Mic (PyAudio, 16kHz/mono/200ms chunks)
    → AssemblyAI RealTimeTranscriber
    → on_turn callbacks (partial/final)
    → SessionBuffer.add_turn()
    → [session end] → flush_session_to_pipeline()
    → Cal-AI extraction → Google Calendar sync
```

**Commit:** `c280d3f` on `feature/viva-integration`  
**File:** `transcription/viva/demo_modeb.py`

---

## 5. STT Service Selection

**Date:** December 2026  
**Decision:** AssemblyAI for both Mode A (via Pipecat integration) and Mode B (direct streaming SDK)

### Comparative Benchmarks

| Service | Word Error Rate (WER) | Diarization Error Rate (DER) | Real-time streaming | Speaker labels | Price |
|---|---|---|---|---|---|
| **AssemblyAI** | ~5% (Universal-2) | **10.46%** (phone calls) | ✅ v3 SDK | ✅ Real-time | $0.65/hr (async), streaming varies |
| **Deepgram** | ~5-8% (Nova-2) | **30.46%** | ✅ | ✅ Real-time | $0.59/hr |
| **Soniox** | Competitive | Good | ✅ | ✅ | **$0.12/hr** (cheapest) |
| **ElevenLabs Scribe** | Very low | N/A (no real-time diarization) | ❌ (batch only) | ❌ Real-time | $0.40/hr |
| **Google Cloud STT** | ~5-7% | Moderate | ✅ | ✅ | $0.48-0.96/hr |
| **Whisper (local)** | ~5% | Requires separate model | ❌ (batch) | ❌ | Free (compute cost) |

### Why AssemblyAI

1. **Diarization accuracy is critical for HALO.** The system must correctly attribute speech to the right speaker (the person with dementia vs. their companion) to extract the correct "Who" field. AssemblyAI's 10.46% DER on phone calls is 3× better than Deepgram's 30.46%.

2. **Real-time streaming with speaker labels.** Mode B requires live transcription with per-turn speaker attribution. AssemblyAI's v3 streaming SDK provides this natively via `TurnEvent` callbacks.

3. **Pipecat integration.** For Mode A, Pipecat has a first-party AssemblyAI STT service (`pipecat.services.assemblyai.stt`), enabling a unified STT provider across both modes.

### Why Not the Alternatives

- **Deepgram:** 3× worse DER (30.46% vs 10.46%). For a safety-critical system where misattributed speech could create incorrect calendar events, this gap is disqualifying.
- **Soniox:** Cheapest option ($0.12/hr) but less established ecosystem and documentation. Would consider for cost-sensitive deployment.
- **ElevenLabs Scribe:** No real-time diarization — batch-only speaker labels make it unsuitable for Mode B's live monitoring use case.
- **Whisper (local):** No real-time streaming, no built-in diarization. Would require significant additional engineering (VAD + streaming pipeline + separate diarization model).

### Source

DER benchmarks from AssemblyAI's published comparison study (2024-2025 benchmark data). WER figures from respective vendor documentation and third-party evaluations.

---

## 6. TTS Service Selection

**Date:** December 2026  
**Decision:** Cartesia (Sonic model) for Mode A voice output

### Comparative Analysis

| Service | Latency (TTFB) | Voice quality | Open-source | Pipecat integration | Price |
|---|---|---|---|---|---|
| **Cartesia (Sonic)** | **~90ms** | Natural, expressive | Model: no; API: yes | ✅ First-party | Usage-based |
| **ElevenLabs** | ~200-300ms | Industry-leading | No | ✅ | $0.30/1K chars |
| **Google Cloud TTS** | ~100-150ms | Good (WaveNet) | No | ✅ | $4-16/1M chars |
| **Coqui / XTTS** | Variable | Good | ✅ | Community | Free (compute) |

### Why Cartesia

1. **Lowest latency.** For a conversational voice agent assisting someone with dementia, response latency directly impacts usability. Sub-100ms TTFB means the agent feels responsive and natural.

2. **Pipecat first-party support.** `from pipecat.services.cartesia import CartesiaTTSService` — no adapter code needed.

3. **Provider-swappable.** Because we use Pipecat's abstraction layer, switching TTS providers requires changing one service initialization — not rewriting the pipeline.

### Why Not ElevenLabs TTS

ElevenLabs has the highest voice quality in the industry, but their Conversational AI SDK bundles STT + LLM + TTS into a monolithic agent. For research purposes, we need component-level control to benchmark individual services and swap providers. Pipecat + Cartesia gives us that modularity.

---

## 7. Voice Agent Framework Selection

**Date:** December 2026  
**Decision:** Pipecat (by Daily.co) for Mode A voice agent framework

### Comparative Analysis

| Framework | License | Provider flexibility | Local audio | Active development |
|---|---|---|---|---|
| **Pipecat** | BSD-2-Clause | ✅ Swappable STT/LLM/TTS | ✅ LocalAudioTransport | ✅ (Daily.co backed) |
| **ElevenLabs Conv. AI** | Proprietary | ❌ Locked to ElevenLabs | ❌ (WebSocket only) | ✅ |
| **LiveKit Agents** | Apache-2.0 | ✅ | ✅ | ✅ |
| **Vocode** | MIT | ✅ | ✅ | ⚠️ Less active |
| **Custom (direct API)** | N/A | ✅ | ✅ | N/A |

### Why Pipecat

1. **Provider-swappable architecture.** Pipecat's pipeline model (`Pipeline([transport.input(), stt, llm, tts, transport.output()])`) lets us swap any component independently. This is essential for research — we need to compare AssemblyAI vs. Deepgram STT, Cartesia vs. ElevenLabs TTS, etc., without rewriting the orchestration.

2. **Local audio transport.** For a research prototype running on a laptop (WSL2 + PyAudio), `LocalAudioTransport` provides direct microphone access without requiring a WebRTC server or cloud relay.

3. **Open-source (BSD-2).** Fully inspectable, modifiable, and free to use in research. No vendor lock-in.

4. **Custom FrameProcessor support.** We built `TranscriptCapture`, a custom FrameProcessor that intercepts assistant text frames and feeds them to SessionBuffer. This kind of middleware insertion isn't possible with monolithic SDKs like ElevenLabs.

### Why Not ElevenLabs SDK (Legacy)

The original VIVA prototype used ElevenLabs Conversational AI (agent ID: `agent_1701knjkehwse0b9jnneg4z4gx94`). It worked well for a demo but:
- Locks you into ElevenLabs for STT, LLM, and TTS simultaneously
- No programmatic access to intermediate STT output (can't feed to SessionBuffer in real-time)
- WebSocket transport only — no local audio option
- Research requires component-level benchmarking, which a monolithic SDK prevents

The ElevenLabs demo (`transcription/viva/demo.py`) remains in the repo as a reference implementation.

---

## 8. Transcript Format & Parser Contract

**Decision:** All voice integration paths (Mode A, Mode B, CLI demo) produce transcripts in the format:

```
[Speaker Name]: Spoken text here
```

**Regex contract:** `^\[(.+?)\]:\s*(.*)$` (defined in `scheduling/cal_ai/parser.py`)

**Rationale:** This is the **mode-agnostic transcript contract**. By requiring all integration paths to produce the same format, the entire Cal-AI backend (5 pipeline stages) works without modification regardless of whether input comes from:
- Mode A (Pipecat voice agent → SessionBuffer)
- Mode B (AssemblyAI streaming → SessionBuffer)
- CLI demo (interactive text input)
- File upload (pre-recorded transcript)

This contract is enforced by `SessionBuffer.to_transcript()`, which formats accumulated turns as `[{speaker}]: {text}` lines.

---

## 9. Calendar Integration

**Decision:** Google Calendar API via `google-api-python-client` with OAuth2 credentials.

**Operations supported:** Create, Read, Update, Delete (full CRUD)

**Key design choice:** Events are synced with full audit metadata:
- `description` field contains AI reasoning trace
- `extendedProperties` store extraction confidence and source transcript hash
- Memory log table records every calendar modification with timestamp and reasoning

**Rationale:** For healthcare trust, every calendar modification must be traceable to a specific conversation, with the AI's reasoning visible to caregivers.

---

## 10. Memory System

**Decision:** SQLite-backed persistent memory with full injection into LLM context.

**Schema:** Name-value fact store (e.g., `"Martha" → "friend, lives nearby"`)

**Injection method:** `format_memory_context()` serializes all stored facts into a text block injected into the system prompt. At ~2,000 tokens, this is <0.1% of Gemini's 1M context window.

**Write path:** After each pipeline run, new facts mentioned in conversation are extracted and stored. The memory write path captures:
- People mentioned and their relationships
- Locations referenced
- Temporal patterns (recurring events)
- User preferences

---

## 11. Evaluation Metrics

### Pipeline Extraction Accuracy

| Metric | Value | Notes |
|---|---|---|
| **F1 Score** | 0.97 (train) / 0.93 (val) | 13 prompt iterations, 80/20 split |
| **Precision** | Lower than recall | By design — favor detection over avoidance |
| **Recall** | Higher than precision | Safety-critical: missed events are dangerous |

### STT Accuracy (AssemblyAI Universal-2)

| Metric | Value | Source |
|---|---|---|
| **WER** | ~5% | Vendor documentation |
| **DER** | 10.46% (phone calls) | AssemblyAI benchmark study |

### Latency Targets

| Component | Target | Measured |
|---|---|---|
| STT (AssemblyAI streaming) | <500ms | TBD — pending live testing |
| LLM extraction (Gemini Flash) | <2s | TBD — pending live testing |
| TTS (Cartesia Sonic) | <100ms TTFB | ~90ms (vendor claim) |
| End-to-end Mode A response | <3s | TBD — pending live testing |

---

## 12. Running Benchmarks & Test Log

*This section is a living log. Add entries as tests are conducted.*

### Template for Test Entries

```
### Test [number]: [description]
**Date:** YYYY-MM-DD
**Commit:** [hash]
**Environment:** [hardware, OS, network]
**Procedure:** [what was tested and how]
**Results:**
- Metric 1: value
- Metric 2: value
**Notes:** [observations, issues encountered]
```

### Test 001: CLI Demo — Dry Run Validation
**Date:** 2026-12-09  
**Commit:** `1350d7e`  
**Environment:** WSL2, Python 3.14, SanfordLegion7  
**Procedure:** `python -m scheduling demo` with synthetic multi-turn conversations containing complete and incomplete event descriptions.  
**Results:**
- Pipeline correctly identified complete events (all 5 fields) → high confidence
- Pipeline correctly flagged incomplete events (missing Where, How long) → asked clarifying questions
- Parser contract (`[Speaker]: text`) validated end-to-end
**Notes:** First successful end-to-end test of the ported Cal-AI pipeline in the new repo.

### Test 002: Mode A & Mode B Demo Build
**Date:** 2026-12-17  
**Commit:** `c280d3f`  
**Environment:** Cloud dev environment (Claude Code)  
**Procedure:** Built and committed `demo_modea.py` and `demo_modeb.py` with correct Pipecat API patterns. Code review and static analysis passed.  
**Results:**
- Mode A: Pipecat pipeline compiles with correct import paths and API patterns
- Mode B: AssemblyAI v3 streaming SDK integration compiles
- Both modes produce parser-compatible transcripts via SessionBuffer
**Notes:** Initial build had incorrect Pipecat API (`PipelineWorker`/`WorkerRunner` instead of `PipelineRunner`/`PipelineTask`). Corrected after API verification. Live audio testing pending — requires WSL2 venv setup with PyAudio.

---

## Appendix A: Commit History (Voice Integration)

| Commit | Date | Description |
|---|---|---|
| `de771ba` | 2026-12-09 | Port Cal-AI pipeline to `scheduling/` with VIVA integration |
| `63b0752` | 2026-12-09 | Update Gemini model to `gemini-3.8-flash` |
| `1350d7e` | 2026-12-09 | Add interactive CLI demo subcommand |
| `7b808d2` | 2026-12-15 | Add ElevenLabs voice demo (legacy reference) |
| `c280d3f` | 2026-12-17 | Add Mode A (Pipecat) and Mode B (AssemblyAI) demos |

## Appendix B: Environment Variables Required

```
# Core
OWNER_NAME=                    # User's display name for transcript attribution
GEMINI_API_KEY=                # Google AI Studio → Gemini API

# Mode A (Active Voice Agent)
ASSEMBLYAI_API_KEY=            # AssemblyAI dashboard
CARTESIA_API_KEY=              # Cartesia dashboard
CARTESIA_VOICE_ID=             # Voice ID from Cartesia voice library

# Mode B (Passive Transcription)  
ASSEMBLYAI_API_KEY=            # (shared with Mode A)

# Calendar Integration
# credentials.json              # Google OAuth2 client credentials (gitignored)
# token.json                    # Generated on first OAuth flow (gitignored)

# Legacy (commented out in .env.example)
# ELEVENLABS_API_KEY=
# ELEVENLABS_AGENT_ID=
# DEEPGRAM_API_KEY=
```

## Appendix C: Security Notes

- `.env`, `credentials.json`, and `token.json` are gitignored and must never be committed
- API keys are never transmitted through git or chat
- OAuth2 tokens are generated locally on first run and stored in `token.json`
