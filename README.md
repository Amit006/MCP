# anthropic-mcp-hub

A FastAPI server that implements the **Model Context Protocol (MCP)** and acts as a unified hub for all your AI capabilities — RAG, Neo4j memory, and auth — accessible from Claude Desktop, Claude Code, or any HTTP client.

## What it does

Connect once, access everything:

```
Claude Desktop / Claude Code          Your own apps
       │  (SSE transport)                │  (HTTP + OAuth2)
       └──────────────┬──────────────────┘
                      ▼
           anthropic-mcp-hub  (FastAPI)
                      │
         ┌────────────┼────────────┐
         ▼            ▼            ▼
     rag_query    neo4j_memory  auth_tool
     rag_ingest   (LangChain)   (JWT/Redis)
     (LangGraph
      FAISS+BM25)
```

## Tools

| Tool | What it does |
|---|---|
| `rag_query` | Ask a question — answers from your document store with citations |
| `rag_ingest` | Add a document into the RAG index (FAISS + BM25 hybrid) |
| `neo4j_memory` | Store or retrieve long-term memory in a Neo4j knowledge graph |
| `auth_tool` | Issue or validate JWT access tokens |

## Quick start

**1. Install dependencies**

```bash
pip install -e ".[dev]"
```

**2. Configure environment**

```bash
cp .env.example .env
# Edit .env — set your ANTHROPIC_API_KEY at minimum
```

**3. Run**

```bash
uvicorn app.main:app --reload --port 8000
```

- Interactive docs: http://localhost:8000/docs
- MCP SSE endpoint: http://localhost:8000/sse
- HTTP API: http://localhost:8000/api/v1

## Connect from Claude Desktop / Claude Code

**Get a token first:**
```bash
curl -X POST http://localhost:8000/auth/token \
  -d "username=admin&password=changeme" \
  -H "Content-Type: application/x-www-form-urlencoded"
```

**Add to `claude_desktop_config.json`:**
```json
{
  "mcpServers": {
    "anthropic-mcp-hub": {
      "command": "curl",
      "args": ["-N", "-H", "Authorization: Bearer YOUR_TOKEN", "http://localhost:8000/sse"]
    }
  }
}
```

**Or via Claude Code CLI:**
```bash
claude mcp add anthropic-mcp-hub http://localhost:8000/sse \
  --header "Authorization: Bearer YOUR_TOKEN"
```

## HTTP API (for your own apps)

```bash
# 1. Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/token \
  -d "username=admin&password=changeme" \
  -H "Content-Type: application/x-www-form-urlencoded" | jq -r .access_token)

# 2. Ingest a document
curl -X POST http://localhost:8000/api/v1/tools/rag_ingest \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text": "Your document text here", "metadata": {"source": "my-doc.pdf"}}'

# 3. Query it
curl -X POST http://localhost:8000/api/v1/tools/rag_query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "What does the document say about X?"}'

# 4. Store memory
curl -X POST http://localhost:8000/api/v1/tools/neo4j_memory \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action": "store", "content": "User prefers dark mode", "user_id": "user_123"}'

# 5. List all tools
curl http://localhost:8000/api/v1/tools -H "Authorization: Bearer $TOKEN"
```

## Run with Docker

```bash
cp .env.example .env
# Set ANTHROPIC_API_KEY in .env

docker compose up --build
```

Starts the app, Redis (token store), and Neo4j (memory graph) together.

## Run tests

```bash
pytest tests/ -v
```

28 tests, no live services required (Redis and Neo4j are mocked in tests).

## Add a new tool

1. Create `app/tools/my_tool.py` extending `BaseTool`:

```python
from pydantic import BaseModel
from app.tools.base import BaseTool

class MyInput(BaseModel):
    query: str

class MyTool(BaseTool):
    name = "my_tool"
    description = "Does something useful"
    input_schema = MyInput

    async def run(self, input: dict) -> dict:
        return {"result": f"processed: {input['query']}"}
```

2. Register it in `app/main.py`:

```python
from app.tools.my_tool import MyTool
registry.register(MyTool())
```

That's it — the tool is immediately available on both the SSE endpoint (Claude Desktop/Code) and the HTTP API.

## Stack

- **FastAPI** — HTTP server and SSE transport
- **LangGraph** — RAG ingest and query pipelines
- **LangChain + Anthropic** — Claude as the generation LLM
- **FAISS + BM25** — Hybrid dense + sparse retrieval (Reciprocal Rank Fusion)
- **Neo4j** — Long-term memory knowledge graph
- **Redis** — Refresh token store and session revocation
- **python-jose + passlib** — JWT and password hashing

## Deployment

The app is stateless beyond its in-memory FAISS index. To deploy to AWS ECS:

```bash
# Build and push
docker build -t anthropic-mcp-hub .
docker tag anthropic-mcp-hub YOUR_ECR_URI
docker push YOUR_ECR_URI

# ECS Fargate task + ALB — set env vars via task definition or Secrets Manager
# No code changes required
```

## Environment variables

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `NEO4J_URI` | Neo4j Bolt URI (e.g. `bolt://localhost:7687`) |
| `NEO4J_USERNAME` | Neo4j username |
| `NEO4J_PASSWORD` | Neo4j password |
| `REDIS_URL` | Redis URL (e.g. `redis://localhost:6379`) |
| `JWT_SECRET` | Secret for signing JWTs (32+ chars) |
| `JWT_ALGORITHM` | JWT algorithm (default: `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token TTL (default: `30`) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL (default: `7`) |
