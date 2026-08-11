# Arcwise AI Lab

Two working, stateful AI portfolio projects in one FastAPI monorepo:

1. **Adaptive Conversational Learning Assistant** — compact learner state, adaptive explanation modes, memory, feedback, quiz generation, and unsupported-answer guardrails.
2. **Multi-Agent Research & Knowledge Assistant** — document upload, chunking, query decomposition, retrieval, evidence verification, citations, and an inspectable orchestration trace.

Both applications run without an API key. Local mode is intentionally bounded and deterministic so the complete workflow can be demonstrated anywhere. Set `LLM_PROVIDER=openai` to add structured LLM synthesis through the OpenAI Responses API.

## What makes these more than chat wrappers

```mermaid
flowchart LR
  U[User turn] --> API[FastAPI]
  API --> S[(Persistent state)]
  S --> P[Dynamic prompt / plan]
  P --> G[Grounded generation]
  G --> V{Verifier}
  V -->|supported| R[Structured response]
  V -->|unsupported| F[Guardrail response]
  R --> S
```

The tutor stores a compact profile such as:

```json
{
  "topic": "TCP/IP",
  "understands": ["ip address", "mac address"],
  "confused_about": ["arp", "default gateway"],
  "preferred_explanation": "step-by-step",
  "mastery_score": 42
}
```

The research assistant does not give the generator unrestricted access to a transcript. It first creates explicit evidence targets, retrieves source chunks, applies a relevance threshold, and only then releases a cited response.

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open [http://localhost:8000](http://localhost:8000). Interactive API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs).

The research screen automatically indexes three short sample papers so the full plan → retrieve → verify → cite flow is visible immediately.

## Run with Docker + PostgreSQL

```bash
docker compose up --build
```

This starts the API on port `8000` and PostgreSQL 16 with a persistent Docker volume.

## Optional OpenAI structured-output mode

Copy `.env.example` to `.env`, then set:

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=your_api_key_here
OPENAI_MODEL=gpt-5.6-luna
```

The integration uses `client.responses.parse(..., text_format=PydanticModel)` so the LLM result is validated before entering either workflow. If the provider is unavailable, the request falls back to the local grounded engine instead of failing the demo.

- [OpenAI API quickstart](https://developers.openai.com/api/docs/quickstart)
- [Structured model outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

## API surface

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/tutor/chat` | Continue a stateful tutoring session |
| `POST` | `/api/tutor/quiz` | Generate a quiz from the current review queue |
| `POST` | `/api/tutor/sessions/{id}/feedback` | Persist explicit feedback and update mastery |
| `POST` | `/api/research/demo` | Create a ready-to-query three-paper workspace |
| `POST` | `/api/research/upload` | Extract and chunk PDF/TXT/MD/CSV files |
| `POST` | `/api/research/ask` | Run planning, retrieval, verification, and synthesis |
| `GET` | `/api/health` | Report database and provider mode |

## Verification

```bash
pytest
docker compose config
```

The test suite exercises persistence, learner-state transitions, quiz/feedback loops, text ingestion, cited retrieval, web surfaces, and both guardrail paths.

## Stack

Python · FastAPI · SQLAlchemy · PostgreSQL/SQLite · OpenAI Responses API (optional) · JavaScript · HTML/CSS · Docker · GitHub Actions

## Next optimization targets

- Replace lexical TF-IDF with embeddings + pgvector and add retrieval evals.
- Add authentication and per-user profile ownership.
- Add background document ingestion with Redis/Celery.
- Add PDF page/section metadata and citation deep links.
- Add prompt/version telemetry, latency/cost traces, and evaluation dashboards.
- Deploy the Docker image to AWS ECS, GCP Cloud Run, or another container platform.

