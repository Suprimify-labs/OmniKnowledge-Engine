import os
import subprocess
import time

def run(cmd):
    subprocess.run(cmd, shell=True, check=True)

# List of individual files/directories to introduce incrementally
commits_main = [
    (["README.md", "rd.md"], "docs: Initializing project structure and README"),
    (["backend/requirements.txt"], "chore: Setup Python backend requirements"),
    (["backend/Dockerfile"], "chore(docker): Add backend Dockerfile"),
    (["frontend/package.json"], "chore: Initialize frontend project"),
    (["frontend/vite.config.js"], "chore(ui): Setup Vite builder"),
    (["frontend/index.html"], "feat(ui): Setup frontend index"),
    (["infrastructure/.env"], "infra: Initial environment variables"),
    (["infrastructure/docker-compose.yml"], "infra: Add initial docker-compose definition"),
    (["infrastructure/kubernetes/namespace.yaml"], "infra(k8s): Add namespace manifest"),
    (["infrastructure/terraform/main.tf"], "infra: Setup terraform main config"),
    (["backend/app/__init__.py", "backend/app/main.py"], "feat: Create FastAPI entrypoint"),
    (["backend/app/services/settings.py", "backend/app/services/__init__.py"], "feat: Implement settings service"),
    (["backend/app/db/__init__.py", "backend/app/db/postgres_store.py"], "feat(db): Implement Postgres store abstraction"),
    (["backend/app/services/memory.py"], "feat: Add conversation episodic memory store"),
    (["backend/ml/__init__.py", "backend/ml/ingestion/__init__.py"], "chore: Scaffold ML ingestion module"),
    (["backend/ml/ingestion/text_embedder.py"], "feat(ml): Implement TextEmbedder module"),
    (["backend/app/db/vector_store.py"], "feat(db): Implement custom Vector store logic"),
    (["backend/app/services/cache.py"], "feat: Add pgvector semantic caching functionality"),
    (["backend/app/services/analytics.py"], "feat: Implement analytics logging store"),
    (["backend/app/services/guardrails.py"], "feat: Implement enterprise guardrails service"),
    (["backend/ml/ingestion/chunking.py"], "feat(ml): Implement paragraph-aware text chunking"),
    (["backend/ml/ingestion/document_processor.py"], "feat(ml): Setup document ingestion and parsing"),
    (["backend/ml/ingestion/colpali_embedder.py"], "feat(ml): Add ColPali visual documents embedder"),
    (["backend/app/api/__init__.py", "backend/app/api/routes/__init__.py"], "chore: Scaffold main API routes"),
    (["backend/app/api/routes/admin.py"], "feat(api): Add administrative endpoints"),
    (["backend/app/api/routes/documents.py"], "feat(api): Add document management endpoints"),
    (["backend/app/api/routes/search.py"], "feat(api): Add search query routes"),
    (["tests/__init__.py", "tests/conftest.py"], "test: Setup pytest configuration"),
    (["tests/test_chunking.py"], "test: Add unit tests for text chunking"),
    (["tests/test_vector_store.py"], "test: Add unit tests for vector store"),
]

commits_feature_graph = [
    (["backend/app/db/neo4j_store.py"], "feat(db): Implement Neo4j knowledge graph store"),
    (["backend/ml/knowledge/__init__.py", "backend/ml/knowledge/entity_extractor.py"], "feat(kg): Entity extraction heuristics"),
    (["backend/ml/knowledge/tree_kg_builder.py"], "feat(kg): Tree-KG builder with community detection"),
    (["backend/app/api/routes/knowledge_graph.py"], "feat(api): Knowledge graph query and subgraph endpoints"),
    (["frontend/src/pages/KnowledgeGraph.jsx"], "feat(ui): Interactive 3D Knowledge Graph explorer page"),
    (["infrastructure/kubernetes/neo4j.yaml"], "infra(k8s): Add Neo4j persistent deployment"),
]

commits_feature_frontend = [
    (["frontend/src/main.jsx"], "feat(ui): Create main react entrypoint and routing"),
    (["frontend/src/App.jsx"], "feat(ui): Setup main App routing component"),
    (["frontend/src/styles.css"], "style: Add application wide CSS utility classes"),
    (["frontend/src/api.js"], "feat(ui): Frontend API client binding and SSE handling"),
    (["frontend/src/pages/SearchChat.jsx"], "feat(ui): Add multi-turn chat interface with citations UI"),
    (["frontend/src/pages/DocumentManager.jsx"], "feat(ui): Document upload and management dashboard"),
    (["frontend/src/pages/Analytics.jsx"], "feat(ui): Admin query analytics dashboard page"),
    (["frontend/Dockerfile"], "chore(docker): Add highly optimized frontend Dockerfile"),
    (["assets/"], "docs: Add architecture diagrams and graph assets"),
    (["infrastructure/kubernetes/frontend.yaml"], "infra(k8s): Add frontend deployment manifest"),
]

commits_core_logic = [
    (["backend/app/services/generator.py"], "feat: Answer generator supporting multi-provider LLMs"),
    (["backend/app/services/retriever.py"], "feat: Hybrid retriever logic implementing jaccard & vector search"),
    (["backend/app/services/documents_service.py"], "feat: Orchestrate ingestion to pgvector and Neo4j stores"),
    (["backend/app/services/pipeline.py"], "feat: Agentic RAG search pipeline with query routing"),
    (["backend/app/services/runtime.py"], "feat: Application runtime container binding all services"),
    (["backend/ml/evaluation/__init__.py", "backend/ml/evaluation/deepeval_tests.py"], "test(eval): Add DeepEval automated testing cases"),
    (["backend/ml/evaluation/trulens_eval.py"], "test(eval): Setup TruLens tracing metrics pipeline"),
    (["infrastructure/kubernetes/backend.yaml"], "infra(k8s): Add robust backend deployment definition"),
]

def main():
    run("git init")
    
    # 1. MAIN BRANCH
    run("git checkout -b main")
    for files, msg in commits_main:
        for f in files:
            if os.path.exists(f):
                run(f'git add "{f}"')
        run(f'git commit -m "{msg}"')
        
    # 2. FEATURE: KNOWLEDGE GRAPH
    run("git checkout -b feature/knowledge-graph-integration")
    for files, msg in commits_feature_graph:
        for f in files:
            if os.path.exists(f):
                run(f'git add "{f}"')
        run(f'git commit -m "{msg}"')
        
    # 3. FEATURE: FRONTEND
    run("git checkout main")
    run("git checkout -b feature/interactive-frontend")
    for files, msg in commits_feature_frontend:
        for f in files:
            if os.path.exists(f):
                run(f'git add "{f}"')
        run(f'git commit -m "{msg}"')
        
    # BACK TO MAIN to finish core logic and merge
    run("git checkout main")
    for files, msg in commits_core_logic:
        for f in files:
            if os.path.exists(f):
                run(f'git add "{f}"')
        run(f'git commit -m "{msg}"')
        
    # Add any remaining unadded files
    run('git add .')
    run('git commit -m "docs: Final architecture polishing and documentation update"')
    
    # Add Remote
    run('git remote add origin https://github.com/Suprimify-labs/OmniKnowledge-Engine.git')
    
    count = subprocess.check_output("git rev-list --all --count", shell=True).decode().strip()
    print(f"Total commits generated: {count}")

if __name__ == "__main__":
    main()
