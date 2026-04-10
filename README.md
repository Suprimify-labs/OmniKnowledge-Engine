## Enterprise Search & Knowledge Management (RAG)

Full-stack Enterprise RAG platform (FastAPI + React) with:
- **Multi-turn conversational search** with citations and provenance trail
- **Document upload/management + ingestion** (text + optional visual/PDF processing)
- **Knowledge graph (Neo4j)** + multi-hop reasoning routes
- **Hybrid retrieval** (vector + keyword) with semantic cache in PostgreSQL/pgvector
- **Guardrails + conversation episodic memory**
- **Evaluation utilities** (e.g. TruLens / DeepEval)

This README is a complete guide to:
- **Running locally with Docker Compose**
- **Running each service locally without Docker (dev mode)**
- **Shipping to production** on any cloud or server

---

## 1. Architecture Overview

- **Frontend (React + Vite)**: conversational UI for search, documents, and admin.
- **Backend (FastAPI)**: orchestrates retrieval-augmented generation:
  - `Runtime` wires together configuration, `PostgresStore`, `Neo4jStore`, `VectorStore`, and all services.
  - `DocumentsService` handles ingestion, chunking, and storing embeddings.
  - `HybridRetriever` does hybrid keyword + vector retrieval from Postgres/pgvector.
  - `SemanticCache` stores/looks up semantic cache entries in Postgres.
  - `MemoryStore` persists conversation history.
  - `GuardrailsService` enforces safety and policy configuration.
  - `AnalyticsStore` logs and aggregates usage metrics.
- **PostgreSQL + pgvector**:
  - Stores documents, chunks, vector embeddings, semantic cache, sessions/messages, guardrails config, and analytics.
  - Accessed via the shared `PostgresStore` abstraction.
- **Neo4j**:
  - Stores the knowledge graph (entities/relations) to support multi-hop reasoning and graph search.
- **ML components (`ml/`)**:
  - `text_embedder` and related utilities generate embeddings and process text for ingestion and retrieval.

By default, **all development uses PostgreSQL** via the shared `PostgresStore` abstraction.

### 1.1 High-level architecture diagram

The diagram below is a thick-line, animated-style visual of how the main components connect end-to-end (frontend → backend services → Postgres/pgvector + Neo4j → ML & embeddings → back to the user).  
Open this image to see the flowing, neon-style paths that represent data movement from the user request all the way through the system:

`assets/enterprise-search-thickline-flow.png`

### 1.2 How a query flows through the system

1. **User asks a question** in the React UI (`frontend`).
2. The frontend calls the FastAPI backend (`/search` endpoint) with the query and session id.
3. `Runtime`:
   - Ensures a session exists in `MemoryStore` (Postgres).
   - Uses `HybridRetriever` to:
     - Retrieve relevant chunks from `documents/chunks` and `chunk_embeddings` in Postgres (pgvector).
     - Optionally incorporate Neo4j knowledge graph context.
   - Checks `SemanticCache` in Postgres to see if a high-confidence answer already exists.
4. **Generator + guardrails**:
   - `Generator` calls the LLM with retrieved context and conversation history.
   - `GuardrailsService` enforces policy (blocked terms, PII redaction, max answer length) on the LLM output.
5. **Response & logging**:
   - The final answer and citations are returned to the frontend.
   - `AnalyticsStore` logs the query into `query_logs` in Postgres.
   - `SemanticCache` may store the answer + context for future hits.

From this picture alone, you can see:
- The **frontend** is a thin UI talking to a **service-oriented backend**.
- The backend’s **Runtime** coordinates **services** that talk to **Postgres + pgvector**, **Neo4j**, and **ML components**.
- Queries and documents move through clear layers: **UI → API → services → data/ML → answer + guardrails → UI**.

---

## 2. Quickstart: Run Everything with Docker Compose

Recommended for first-time setup or demoing the full system.

### 2.1 Prerequisites

- Docker
- Docker Compose (v2+)

### 2.2 Start the stack

From the `enterprise-search/infrastructure/` directory:

If you need to set LLM provider settings (OpenAI/Gemini/Claude/local) without using any shell, copy the template:

- `enterprise-search/infrastructure/.env.example` → `enterprise-search/infrastructure/.env`

Then edit `enterprise-search/infrastructure/.env` (Compose auto-loads it when you run from `infrastructure/`).

```bash
cd infrastructure
docker compose up --build
```

Services started:
- **PostgreSQL (pgvector image)**: `postgres`
- **Neo4j**: `neo4j`
- **Backend (FastAPI)**: `backend` on port `8000`
- **Frontend (React)**: `frontend` on port `5173`

Environment snippets (from `docker-compose.yml`):

- **Postgres**:
  - `POSTGRES_USER=postgres`
  - `POSTGRES_PASSWORD=postgres`
  - `POSTGRES_DB=enterprise_search`
- **Backend**:
  - `DATA_DIR=/data`
  - `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`
  - `DATABASE_URL=postgresql://postgres:postgres@postgres:5432/enterprise_search`
  - `NEO4J_URI=bolt://neo4j:7687`
  - `NEO4J_USER=neo4j`
  - `NEO4J_PASSWORD=neo4jpassword`
  - Optional:
    - `OPENAI_API_KEY=...`
    - `OPENAI_MODEL=gpt-4o-mini`
    - `EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2`
    - `EMBED_DIM=256`

### 2.3 Access the services

- **Backend OpenAPI docs**: `http://localhost:8000/docs`
- **Frontend UI**: `http://localhost:5173`
- **Neo4j Browser**: `http://localhost:7474` (user: `neo4j`, password: `neo4jpassword`)
- **Postgres**: host `localhost`, port `5432`, DB `enterprise_search`

To stop:

```bash
cd infrastructure
docker compose down
```

To stop and remove volumes (including data):

```bash
cd infrastructure
docker compose down -v
```

---

## 3. Local Development (Backend + Frontend Without Docker)

Use this mode when iterating on backend or frontend code directly.

### 3.1 Prerequisites

- Python 3.11+ (recommended)
- Node.js 18+ and npm (or pnpm/yarn)
- Local PostgreSQL with pgvector extension installed
- Local Neo4j instance

You can either:
- Use the **Docker Postgres and Neo4j** services and only run backend/frontend locally, or
- Run Postgres + Neo4j locally yourself and point the app at them.

#### 3.1.1 Using Docker for DBs only

From `enterprise-search/infrastructure/`:

```bash
cd infrastructure
docker compose up postgres neo4j
```

This starts just `postgres` and `neo4j` and leaves backend/frontend for local dev.

---

### 3.2 Backend: FastAPI

From `enterprise-search/backend/`:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate  # Windows PowerShell
pip install -r requirements.txt
```

Set environment variables (PowerShell syntax):

```powershell
$env:DATA_DIR = "C:\path\to\enterprise-search-data"
$env:DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/enterprise_search"
$env:NEO4J_URI = "bolt://localhost:7687"
$env:NEO4J_USER = "neo4j"
$env:NEO4J_PASSWORD = "neo4jpassword"

# Optional:
$env:OPENAI_API_KEY = "sk-..."
$env:OPENAI_MODEL = "gpt-4o-mini"
$env:EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
$env:EMBED_DIM = "256"
```

Run the backend:

```bash
uvicorn app.main:app --reload --port 8000
```

On first start:
- The `Runtime` will connect to PostgreSQL and Neo4j.
- `PostgresStore.migrate()` will create tables and pgvector indexes if needed.

You can check health:

- `http://localhost:8000/healthz`
- `http://localhost:8000/docs`

---

### 3.3 Frontend: React + Vite

From `enterprise-search/frontend/`:

```bash
cd frontend
npm install
```

Ensure API base is set (for local dev talking to backend at `http://localhost:8000`):

In `.env.local` (or via environment):

```bash
VITE_API_BASE=http://localhost:8000
```

Run the dev server:

```bash
npm run dev
```

Open the UI:

- `http://localhost:5173`

---

## 4. Database & Storage Details

- **Primary store**: PostgreSQL via `PostgresStore` (`app/db/postgres_store.py`).
  - Tables:
    - `documents`, `chunks`, `chunk_embeddings`
    - `sessions`, `messages`
    - `semantic_cache`
    - `guardrails_config`
    - `query_logs`
  - Uses pgvector:
    - `chunk_embeddings.embedding` and `semantic_cache.embedding` are `vector` columns.
- **Legacy SQLite**:
  - `SqliteStore` exists for historical reasons but the runtime wiring uses `PostgresStore` for:
    - `DocumentsService`
    - `SemanticCache`
    - `MemoryStore`
    - `AnalyticsStore`
    - `GuardrailsService`
- **Vector store on disk**:
  - `VectorStore` may use on-disk indexes under `DATA_DIR/indexes`.

---

## 5. Verifying the Postgres Migration

The current codebase is wired to use **Postgres only** in runtime:
- `Runtime.from_env()` (in `app/services/runtime.py`) constructs a `PostgresStore` from `DATABASE_URL`.
- All services that previously referenced `SqliteStore` now import and type against `PostgresStore`.
- SQL that still uses `?` placeholders is automatically translated to `$1..$n` by `PostgresStore._qmark_to_asyncpg`, so it is safe and Postgres-native at runtime.

To sanity-check:

1. Ensure `DATABASE_URL` points to a running PostgreSQL instance.
2. Start the backend (`uvicorn app.main:app --reload`).
3. Hit `GET /healthz` → should return `{"ok": true}`.
4. Upload a document via the frontend or `/documents` APIs.
5. Confirm data is written to Postgres tables (`documents`, `chunks`, `chunk_embeddings`, etc.).

If you previously had data in SQLite, you would need a **one-off migration script** to copy rows into Postgres; by default this project expects Postgres as the source of truth.

---

## 6. Production Deployment Guide

You can deploy in several ways:
- **Option A**: Reuse `docker-compose.yml` (good for a single VM).
- **Option B**: Build and push images, deploy to managed services (Kubernetes, ECS, etc.).
- **Option C**: Use managed Postgres + Neo4j and deploy only backend/frontend containers.

### 6.1 Option A: Single VM with Docker Compose

1. Provision a VM (Linux recommended) with Docker and Docker Compose installed.
2. Copy the `enterprise-search` repo to the server.
3. Edit `infrastructure/docker-compose.yml` as needed:
   - Change Postgres password/DB name.
   - Change Neo4j password.
   - Set environment variables for OpenAI and embedding models.
4. Run:

```bash
cd infrastructure
docker compose up -d --build
```

5. Attach a domain and reverse proxy (optional but recommended):
   - Point your domain to the VM IP.
   - Use Nginx/Caddy/Traefik to:
     - Route `https://your-domain` → `frontend:80`
     - Route `https://your-domain/api` → `backend:8000`
   - Terminate TLS via Let’s Encrypt or your provider.

### 6.2 Option B: Container Registry + Orchestration (Kubernetes/ECS)

1. Build and tag images locally:

```bash
cd backend
docker build -t your-registry/enterprise-search-backend:latest .

cd ../frontend
docker build -t your-registry/enterprise-search-frontend:latest .
```

2. Push to your container registry (e.g. Docker Hub, ECR, GCR).
3. Provision:
   - Managed Postgres with pgvector (or an image that supports pgvector).
   - Managed Neo4j or Neo4j Aura.
4. Create Kubernetes/ECS manifests or services that:
   - Deploy backend and frontend containers.
   - Expose backend via LoadBalancer/Ingress.
   - Expose frontend as public service.
   - Inject environment variables:
     - `DATABASE_URL` pointing to managed Postgres.
     - `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`.
     - `CORS_ORIGINS` with your frontend domain.
     - Secret values for `OPENAI_API_KEY` etc. stored as K8s Secrets / ECS Secrets Manager.

### 6.3 Option C: Managed DBs Only

If you already have:
- Managed Postgres (with pgvector)
- Managed Neo4j

You can:
- Run only the backend and frontend in containers (or even directly with `uvicorn`/`node`).
- Set `DATABASE_URL` and `NEO4J_*` to point at the managed instances.

---

## 7. Environment Variables Reference

**Backend:**
- **Required:**
  - `DATABASE_URL` – Postgres connection string, e.g. `postgresql://user:pass@host:5432/db`
  - `NEO4J_URI` – e.g. `bolt://host:7687`
  - `NEO4J_USER`
  - `NEO4J_PASSWORD`
- **Recommended:**
  - `DATA_DIR` – directory to store indexes and other local data.
  - `CORS_ORIGINS` – comma-separated list of allowed frontend origins.
- **Optional:**
  - **Embeddings:**
    - `EMBED_MODEL`, `EMBED_DIM`
  - **LLM provider selection:**
    - `LLM_PROVIDER` – one of `openai`, `gemini`, `claude`, `local` (default: `openai`)
  - **OpenAI (when `LLM_PROVIDER=openai`):**
    - `OPENAI_API_KEY`
    - `OPENAI_MODEL` (default: `gpt-4o-mini`)
  - **Gemini (when `LLM_PROVIDER=gemini`):**
    - `GEMINI_API_KEY`
    - `GEMINI_MODEL` (e.g. `gemini-1.5-pro`)
  - **Claude / Anthropic (when `LLM_PROVIDER=claude`):**
    - `ANTHROPIC_API_KEY`
    - `CLAUDE_MODEL` (e.g. `claude-3-5-sonnet-latest`)
  - **Local LLM (when `LLM_PROVIDER=local`):**
    - `LOCAL_LLM_BASE_URL` – base URL of an OpenAI-compatible chat API (e.g. `http://localhost:11434/v1`)
    - `LOCAL_LLM_MODEL` – model name to send in the payload

**Frontend:**
- `VITE_API_BASE` – base URL for backend, e.g. `http://localhost:8000` or `https://api.your-domain.com`.

---

## 8. Testing & Troubleshooting

- **Backend fails to start with pgvector errors**:
  - Ensure you are using a Postgres image with pgvector (e.g. `pgvector/pgvector:pg16` as in `docker-compose.yml`).
  - On managed Postgres, install the `vector` extension or use a pgvector-enabled plan.
- **CORS issues in browser**:
  - Check `CORS_ORIGINS` env var in backend.
  - Ensure it includes your frontend origin (e.g. `https://your-domain.com`).
- **Neo4j connection errors**:
  - Verify `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`.
  - Check that Neo4j is listening on `bolt://` and reachable from backend.
- **No results / empty search**:
  - Confirm documents are ingested and exist in `documents`, `chunks`, and `chunk_embeddings` tables.
  - Verify embed model is correctly configured and embeddings are created.

With this, you should be able to:
- **Run the app end-to-end locally**.
- **Verify that PostgreSQL (with pgvector) is the active database everywhere**.
- **Confidently deploy the stack to a production environment.**

---

## 9. LLM providers, model choices, and local setup

This section explains **where model configuration is stored**, **why the default models were chosen**, when to consider **larger models**, and exactly **how to run a local LLM**.

### 9.1 Where LLM and embedding configuration is stored

- **Source of truth**: environment variables.
  - `backend/app/services/settings.py` reads all configuration via `Settings.from_env()`.
  - `Runtime.from_env()` passes `Settings` into the pipeline.
  - `Pipeline` constructs `AnswerGenerator` from `runtime.settings`.
- **No secrets or model names are hard-coded** beyond sensible defaults:
  - If you don’t set anything, it defaults to OpenAI with `gpt-4o-mini`.
  - In production, you should set env vars via Docker Compose, `.env`, or your cloud’s secret manager.

Key places to look:

- **Code**:
  - `Settings` class for which env vars are read.
  - `AnswerGenerator` for how providers are used.
- **Config files**:
  - `infrastructure/docker-compose.yml` → commented examples for all providers.
  - This `README` → environment variable reference (section 7).

### 9.2 Why these default model versions?

The system is built as a **high-grade RAG**:

- Primary knowledge comes from:
  - **PostgreSQL + pgvector** (documents, chunks, embeddings, semantic cache, sessions, guardrails, analytics).
  - **Neo4j** (entities/relations, knowledge graph).
- The LLM’s job is:
  - Reason over **already-retrieved context**.
  - Synthesize clear, well-cited answers.
  - Respect guardrails (blocked terms, PII redaction, answer length).

In this architecture:

- **You don’t need the biggest available LLM** for most use cases, because:
  - Retrieval supplies relevant facts.
  - Guardrails and prompts constrain behavior.
  - Multi-hop reasoning can be guided by the pipeline and graph, not just the model weights.
- The defaults favor:
  - **Cost efficiency** (cheaper per token).
  - **Latency** (faster responses).
  - **Sufficient reasoning quality** for RAG with good context.

Default choices:

- **OpenAI (default provider)**:
  - `LLM_PROVIDER=openai`
  - `OPENAI_MODEL=gpt-4o-mini`
  - Rationale: strong reasoning + safety + tooling support, but cheaper and faster than full `gpt-4o`.
- **Gemini example**:
  - `GEMINI_MODEL=gemini-1.5-pro`
  - Rationale: high-quality multimodal model; good for enterprises in Google ecosystems.
- **Claude example**:
  - `CLAUDE_MODEL=claude-3-5-sonnet-latest`
  - Rationale: strong reasoning and long context, good default in Anthropic-based stacks.

You can increase model size if:

- You need more **open-ended reasoning** (complex business logic, multi-document synthesis beyond what retrieval provides).
- You have strict quality requirements and can tolerate higher latency/cost.

You can decrease model size if:

- You prioritize **throughput and cost**.
- Your questions are more **lookup / summarization** style with good retrieval.

Because the provider and model are controlled via environment variables, this is a **runtime decision**, not a code change.

### 9.3 LLM provider matrix

Supported providers and the key env vars:

- **OpenAI**
  - `LLM_PROVIDER=openai`
  - `OPENAI_API_KEY`
  - `OPENAI_MODEL` (default: `gpt-4o-mini`)
- **Gemini**
  - `LLM_PROVIDER=gemini`
  - `GEMINI_API_KEY`
  - `GEMINI_MODEL` (e.g. `gemini-1.5-pro`)
- **Claude / Anthropic**
  - `LLM_PROVIDER=claude`
  - `ANTHROPIC_API_KEY`
  - `CLAUDE_MODEL` (e.g. `claude-3-5-sonnet-latest`)
- **Local LLM (OpenAI-compatible HTTP)**
  - `LLM_PROVIDER=local`
  - `LOCAL_LLM_BASE_URL` – base URL exposing `/v1/chat/completions`
  - `LOCAL_LLM_MODEL` – model name in the local server

Internally, `AnswerGenerator` routes calls to the right backend (`_call_openai`, `_call_gemini`, `_call_claude`, `_call_local`) and falls back to an **extractive answer** if anything fails.

### 9.4 Detailed local LLM setup (example with Ollama)

This app expects a **local OpenAI-compatible API** for the `local` provider. One concrete way to get that is via **Ollama**.

#### 9.4.1 Install and run Ollama

1. Install Ollama from their site and start the Ollama service.
2. Pull a model, for example:

```bash
ollama pull llama3.1
```

By default Ollama exposes an OpenAI-compatible API at `http://localhost:11434/v1`.

#### 9.4.2 Configure the backend to use the local LLM

Set environment variables (PowerShell example on Windows):

```powershell
$env:LLM_PROVIDER = "local"
$env:LOCAL_LLM_BASE_URL = "http://localhost:11434/v1"
$env:LOCAL_LLM_MODEL = "llama3.1"
```

Or in `infrastructure/docker-compose.yml` (uncomment and adjust):

```yaml
  backend:
    environment:
      - LLM_PROVIDER=local
      - LOCAL_LLM_BASE_URL=http://host.docker.internal:11434/v1
      - LOCAL_LLM_MODEL=llama3.1
```

Then start the backend (locally or via Docker Compose) as described earlier. The RAG pipeline will:

- Use **Ollama’s model** for answer generation.
- Still rely on **Postgres + pgvector** and **Neo4j** for retrieval and knowledge.
- Still pass all answers through **guardrails** and **analytics**.

#### 9.4.3 Other local servers (LM Studio, vLLM, etc.)

Any server that exposes an **OpenAI-compatible** endpoint can be used:

- Ensure it serves `POST /v1/chat/completions` with the OpenAI-style payload.
- Set:

```bash
LLM_PROVIDER=local
LOCAL_LLM_BASE_URL=http://your-server-host:port/v1
LOCAL_LLM_MODEL=the-model-name-your-server-expects
```

You do **not** need to change any application code; the provider selection and URLs are entirely driven by these env vars.

#### 9.4.4 Alternative local option: LM Studio (step-by-step)

LM Studio can run local models and expose an **OpenAI-compatible** API that works with this project’s `LLM_PROVIDER=local` mode.

1. Install LM Studio and download a model (inside LM Studio).
2. Start LM Studio’s **OpenAI-compatible server**.
3. Point the backend at LM Studio (update the port to match LM Studio’s server port):

```powershell
$env:LLM_PROVIDER = "local"
$env:LOCAL_LLM_BASE_URL = "http://localhost:1234/v1"
$env:LOCAL_LLM_MODEL = "lmstudio-model-id"
```

Notes:
- `LOCAL_LLM_BASE_URL` must end with `/v1` and must expose `POST /v1/chat/completions`.
- `LOCAL_LLM_MODEL` should match the model identifier LM Studio expects (as shown by LM Studio’s server / model UI).
- If the backend runs in Docker but LM Studio runs on your host machine, use `http://host.docker.internal:<port>/v1` instead of `localhost`.

#### 9.4.5 No-shell setup: use `infrastructure/.env` for Docker Compose

If you don’t want to configure anything in PowerShell (or any shell), Docker Compose can load variables from a file:

1. Copy:
   - `enterprise-search/infrastructure/.env.example` → `enterprise-search/infrastructure/.env`
2. Edit `enterprise-search/infrastructure/.env` and set:
   - `LLM_PROVIDER`
   - `LOCAL_LLM_BASE_URL`
   - `LOCAL_LLM_MODEL`
3. Start the stack:

```bash
cd infrastructure
docker compose up -d --build
```

On Windows/macOS, when the backend runs in Docker and your local LLM runs on the host, the base URL should typically use:
- `http://host.docker.internal:<port>/v1`

With this configuration, you can:

- Start on **OpenAI** for convenience.
- Move to **Gemini** or **Claude** as business or compliance needs change.
- Switch to a **self-hosted local LLM** for data residency or cost reasons.


