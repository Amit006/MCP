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
| `llm_inference` | Send a prompt directly to the configured chat model |
| `neo4j_memory` | Store or retrieve long-term memory in a Neo4j knowledge graph |
| `auth_tool` | Issue or validate JWT access tokens |
| `word_count` | Counts the words in a block of text (demo tool — see DEMO.md) |

## Quick start

**1. Install dependencies**

```bash
pip install -r requirements.txt
```

For development and tests, install the project with its development dependencies:

```bash
pip install -e ".[dev]"
```

**2. Configure environment**

```bash
cp .env.example .env
```

On the Linux Ollama host, download the default local model:

```bash
ollama pull qwen3.5:4b
```

If this app runs on Windows and Ollama runs on Linux, keep Ollama bound to
localhost on Linux and open an SSH tunnel from Windows PowerShell:

```powershell
ssh -N -L 11434:127.0.0.1:11434 <linux-user>@<linux-host>
```

Leave that terminal open while using the app. The default
`OLLAMA_BASE_URL=http://localhost:11434` will then use the tunnel. Avoid
exposing Ollama's unauthenticated API directly to an untrusted network.

The stdio server preloads its local embedding model and FAISS native backend
before accepting requests. The first server start may take longer (and may
download the embedding model); later `rag_ingest` calls avoid that cold-start
delay.

For Anthropic instead, set `LLM_PROVIDER=anthropic` and add a valid
`ANTHROPIC_API_KEY` to `.env`. Set `LLM_PROVIDER=ollama` to switch back.
Set `OLLAMA_MODEL=qwen3.5:4b` when using the Ubuntu model, and restart the MCP
server after changing provider or model settings.

**3. Run**

```bash
uvicorn app.main:app --reload --port 8000
```

- Interactive docs: http://localhost:8000/docs
- Legacy MCP SSE endpoint: http://localhost:8000/sse
- Real MCP Streamable HTTP endpoint: http://localhost:8000/mcp
- HTTP API: http://localhost:8000/api/v1

## Connect from Claude Code

**Recommended: stdio transport (no HTTP auth needed)**

```bash
claude mcp add anthropic-mcp-hub -e PYTHONPATH="/absolute/path/to/anthropic-mcp-hub" -- python -m app.mcp.stdio_server
claude mcp list   # should show anthropic-mcp-hub as connected
```

Replace `/absolute/path/to/anthropic-mcp-hub` with this repo's absolute path, and `python` with your interpreter's path if it's not on `PATH` (e.g. a venv's `python.exe`).

In Windows PowerShell, use `claude.cmd` so the PowerShell shim does not parse `-m` as a Claude CLI option:

```powershell
claude.cmd mcp add anthropic-mcp-hub -e "PYTHONPATH=C:\path\to\anthropic-mcp-hub" -- "C:\path\to\anthropic-mcp-hub\.venv\Scripts\python.exe" -m app.mcp.stdio_server
```

**Alternative: Streamable HTTP (JWT-protected, if you want the server running as a long-lived process)**

```bash
# 1. Start the server
uvicorn app.main:app --port 8000

# 2. Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/auth/token \
  -d "username=admin&password=changeme" \
  -H "Content-Type: application/x-www-form-urlencoded" | jq -r .access_token)

# 3. Register it
claude mcp add --transport http anthropic-mcp-hub http://localhost:8000/mcp \
  --header "Authorization: Bearer $TOKEN"
```

**Legacy:** `/sse` + `/messages` still work but are a pre-MCP-spec custom transport, not real JSON-RPC MCP — Claude Code cannot connect to them. They exist only for whatever already depends on them; use the transports above for anything new.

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

## Free web lookup tools (optional)

Six LangChain tools that need no API key: `wikipedia`, `wikidata`, `arxiv`, `pubmed`, `stack_exchange` (Stack Overflow) and `duckduckgo_search`. They are off by default because they send queries to outside sites.

```powershell
pip install -e ".[web]"
$env:MCP_WEB_TOOLS = "true"   # set in the shell, not in .env
uvicorn app.main:app --port 8000
```

Each takes `{"query": "..."}` (up to 300 characters) and returns `{"source": ..., "result": ...}`. If a site fails, throttles you or takes over 30 seconds, you get an error with the reason (HTTP 502 on `/api/v1`). Wikipedia throttles after a few quick lookups.

## Run with Docker

```bash
cp .env.example .env
# Pull the local model on the Linux host before starting the app:
ollama pull qwen3.5:4b
# When the app runs inside Docker, set OLLAMA_BASE_URL to a URL reachable
# from that container (for example, http://host.docker.internal:11434).

docker compose up --build
```

Starts the app, Redis (token store), and Neo4j (memory graph) together.

## Run tests

```bash
pytest tests/ -v
```

54 tests, no live services required (Redis and Neo4j are mocked in tests).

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

That's it — the tool is immediately available on the stdio transport, the `/mcp` Streamable HTTP transport, and the `/api/v1` HTTP API.

## Stack

- **FastAPI** — HTTP server and SSE transport
- **LangGraph** — RAG ingest and query pipelines
- **LangChain + Ollama / Anthropic** — local generation by default, with an API provider option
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
| `LLM_PROVIDER` | `ollama` (default) or `anthropic` |
| `OLLAMA_BASE_URL` | Ollama server URL (default: `http://localhost:11434`) |
| `OLLAMA_MODEL` | Local Ollama model (default: `qwen3.5:4b`) |
| `ANTHROPIC_API_KEY` | Required only when `LLM_PROVIDER=anthropic` |
| `NEO4J_URI` | Neo4j Bolt URI (e.g. `bolt://localhost:7687`) |
| `NEO4J_USERNAME` | Neo4j username |
| `NEO4J_PASSWORD` | Neo4j password |
| `REDIS_URL` | Redis URL (e.g. `redis://localhost:6379`) |
| `JWT_SECRET` | Secret for signing JWTs (32+ chars) |
| `JWT_ALGORITHM` | JWT algorithm (default: `HS256`) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access token TTL (default: `30`) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Refresh token TTL (default: `7`) |

## Security notes

- **Change the default login before using this anywhere but a local demo.** `app/main.py` seeds a default `admin` / `changeme` user on startup — replace `register_user("admin", "changeme")` with your own credential setup (or wire it to a real user store) before deploying.
- **Never commit `.env`.** It may hold `ANTHROPIC_API_KEY`, Neo4j credentials, and `JWT_SECRET`. `.gitignore` already excludes it; don't override that.
- **What the JWT protects:** `/api/v1/*` (the REST tool API) and the `/mcp` Streamable HTTP transport both require a valid Bearer token, checked by the same `decode_token()`. The stdio transport (`python -m app.mcp.stdio_server`) has no auth of its own — it's a local subprocess, not a network listener, so the trust boundary is "who can launch this process on your machine," the same as any other local MCP server.
