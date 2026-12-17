# Halo System

A tracking and assistance system for dementia patients.

## Components

| Component | Directory | Description |
|---|---|---|
| **Backend** | `backend/` | Central hub: APIs, database, event bus, calendar sync, deterministic rules. All subsystems go through here. |
| **Executive Agent** | `executive/` | Agentic orchestrator that coordinates between subsystems |
| **Frontend** | `frontend/` | React + Vite + TypeScript SPA. Runs as its own service; talks to the backend over HTTP. |
| **Memory** | `memory/` | Long-term knowledge store and semantic retrieval for patient context |
| **MoZo** | `mozo/` | Tag-anchor proximity monitoring for patient location |
| **Scheduling** | `scheduling/` | Scheduling decision tool used by the executive agent |
| **Transcription** | `transcription/` | 24/7 audio transcription with speaker diarization |
| **Shared** | `shared/` | Common types, event schemas, and utilities |

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed design notes.

## Getting Started

The backend (FastAPI on `:8000`) and frontend (Vite on `:5173`) are independent services. You can run either alone — for full-stack work, run both in separate terminals.

### Prerequisites

- **Docker path:** Docker Engine 20.10+ with the Compose V2 plugin (`docker compose`).
- **Bare-metal path:**
  - Backend: Python 3.11+ and `pip`.
  - Frontend: Node.js 20+ and `npm`.

## Backend — `:8000`

### Docker (recommended)

Builds the backend image, applies migrations, and starts `uvicorn --reload` with the repo bind-mounted for hot reload.

```bash
./scripts/docker-dev.sh            # equivalent to: docker compose up --build
```

Then open <http://localhost:8000/docs> for the OpenAPI explorer.

The SQLite database lives on a named Docker volume (`halo_data`) so it survives `docker compose down` + `docker compose up`. To wipe it:

```bash
docker compose down -v
```

### Bare metal

No Docker required. Uses a local `halo.db` file in the repo root by default.

```bash
./scripts/dev.sh
```

This installs the backend in editable mode, runs `alembic upgrade head`, and starts `uvicorn --reload` on <http://127.0.0.1:8000>.

## Frontend — `:5173`

### Docker (recommended)

```bash
cd frontend
docker compose up --build
```

Then open <http://localhost:5173>. The compose file bind-mounts `frontend/` into the container so edits hot-reload via Vite.

### Bare metal

```bash
cd frontend
npm install
npm run dev
```

Useful scripts (all from `frontend/`):

- `npm run dev` — Vite dev server with HMR on `:5173`.
- `npm run build` — production build into `frontend/dist/`.
- `npm run preview` — serve the production build locally.

## Cloud LLM study

The [benchmark guide](benchmarks/llm/README.md) covers the 4B–8B comparison,
the GPT-OSS 20B reference, latency and usage metrics, and optional memory ablation. Run from the repository
root with Python 3.11+ in a virtual environment.

```bash
python -m pip install -r benchmarks/llm/requirements.txt
python -m benchmarks.llm --check
python -m benchmarks.llm --comparison --repeat 10 --warmups 1
python -m pytest tests/test_llm_benchmark.py -q
```

These commands simulate the study offline after installation. Only `--live`
sends prompts to cloud providers. The benchmark leaves Halo's production
scheduling configuration, calendar and memory store unchanged.

## Tests

### Backend

```bash
# Docker (matches CI):
docker compose run --rm app pytest backend/tests/

# Bare metal:
pytest backend/tests/
```

### Frontend

End-to-end tests use Playwright. The config auto-starts the Vite dev server on `:5173` for you.

```bash
cd frontend
npx playwright install --with-deps   # one-time, downloads browsers
npm run test:e2e
```

Add `npm run test:e2e:ui` for the interactive runner.

## Environment variables

Copy `.env.example` to `.env` to override defaults for bare-metal backend runs. `scripts/dev.sh` sources `.env` automatically before invoking Alembic and Uvicorn, so variables defined there take effect (unless already exported in your shell, which wins).

The main knob is `DATABASE_URL`. Note that the Docker Compose backend service sets `DATABASE_URL` explicitly on the `app` container (pointing at the named volume), so `.env` values are **not** used inside the container by design — overriding the DB URL there would bypass the persistent volume. If you need per-developer Compose overrides, use a `docker-compose.override.yml`.
