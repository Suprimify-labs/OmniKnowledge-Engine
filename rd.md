

If you want real animation (e.g. GIF/Lottie/video), you can now import this image into tools like Figma/After Effects/LottieFiles and animate the flows, but structurally the picture already shows every component and connection in one glance.


I generated a thick-line, neon “wiring” diagram that visually shows:
User → React Frontend → FastAPI backend rail (Runtime → DocumentsService → HybridRetriever → SemanticCache → MemoryStore → GuardrailsService → AnalyticsStore → Generator)
Branching thick paths to PostgreSQL + pgvector (documents, chunks, embeddings, semantic cache, sessions/messages, guardrails_config, query_logs), Neo4j Knowledge Graph, and ML & Embeddings.




```mermaid
flowchart LR
    subgraph User
        U[Browser / Client]
    end

    subgraph Frontend[React + Vite (frontend)]
        FE[Search UI<br/>Uploads<br/>Admin views]
    end

    subgraph Backend[FastAPI (backend)]
        API[REST / JSON API<br/>/search, /documents, /admin]

        subgraph Runtime[Runtime & Services]
            RT[Runtime<br/>wires all services]
            DOCS[DocumentsService<br/>ingest + chunk + embed]
            RET[HybridRetriever<br/>keyword + vector]
            CACHE[SemanticCache<br/>pgvector cache]
            MEM[MemoryStore<br/>chat sessions/messages]
            GR[GuardrailsService<br/>policy + PII redaction]
            AN[AnalyticsStore<br/>query logs + metrics]
            GEN[Generator<br/>LLM calls & answer synthesis]
        end
    end

    subgraph DataPlane[Data & Knowledge Stores]
        subgraph PG[PostgreSQL + pgvector]
            PGD[documents / chunks]
            PGE[chunk_embeddings (vector)]
            PGC[semantic_cache (vector)]
            PGS[sessions / messages]
            PGG[guardrails_config]
            PGL[query_logs]
        end

        subgraph NEO4J[Neo4j Graph DB]
            KG[Entities / Relations<br/>Knowledge graph]
        end
    end

    subgraph ML[ML & Embeddings (ml/)]
        EMB[text_embedder<br/>chunking & preprocessing]
    end

    U --> FE
    FE -->|HTTP / JSON| API
    API --> RT

    RT --> DOCS
    RT --> RET
    RT --> CACHE
    RT --> MEM
    RT --> GR
    RT --> AN
    RT --> GEN

    DOCS -->|store docs/chunks| PGD
    DOCS -->|store embeddings| PGE
    RET -->|retrieve chunks + scores| PGD
    RET -->|vector search| PGE
    CACHE -->|lookup/store| PGC
    MEM -->|sessions/messages| PGS
    GR -->|read/write config| PGG
    AN -->|log queries| PGL

    RT -->|multi-hop / KG search| KG

    DOCS --> EMB
    RET --> EMB
    CACHE --> EMB
    GEN --> EMB
```

What I changed
Config (Settings)
Extended Settings with provider-aware fields:
llm_provider
openai_api_key, openai_model
gemini_api_key, gemini_model
anthropic_api_key, claude_model
local_llm_base_url, local_llm_model
from_env() now reads:
LLM_PROVIDER (default openai)
the keys/models above.
Generator (multi-provider LLM)
AnswerGenerator now takes all provider options:
provider, openai_*, gemini_*, anthropic_*, local_llm_*.
Generation flow:
Build the same RAG prompt (question + sources + short conversation window).
Call _call_llm(...), which routes based on provider:
openai → _call_openai (uses AsyncOpenAI with OPENAI_MODEL).
gemini → _call_gemini (direct HTTP to Google’s Generative Language API).
claude → _call_claude (HTTP to Anthropic /v1/messages).
local → _call_local (expects OpenAI-compatible /v1/chat/completions at LOCAL_LLM_BASE_URL).
On any error or missing config, falls back to the existing extractive answer using the retrieved chunks.
The RAG behavior (citations, guardrails, etc.) stays the same; only the final LLM backend is pluggable.
Pipeline wiring
In pipeline.py, AnswerGenerator is now constructed from Runtime.settings:
provider=settings.llm_provider
plus all the API keys/model names (OpenAI, Gemini, Claude, local).
Docs & compose
README.md:
Updated Environment Variables to document:
LLM_PROVIDER (openai | gemini | claude | local).
Provider-specific vars (OPENAI_API_KEY, GEMINI_API_KEY, ANTHROPIC_API_KEY, LOCAL_LLM_BASE_URL, etc.).
infrastructure/docker-compose.yml:
Commented examples for setting LLM_PROVIDER and the various provider env vars.