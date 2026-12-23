# Design Spec: anthropic-mcp-hub

**Date:** 2026-11-30  
**Status:** Approved  
**Location:** `c:\Users\nayek\Documents\Work\MCP\anthropic-mcp-hub`

---

## 1. Purpose & Success Criteria

Build a single FastAPI service that implements the **Model Context Protocol (MCP)** and acts as a unified hub exposing all existing AI capabilities (RAG, Neo4j memory, auth) to any MCP-compatible client and to internal HTTP consumers.

**Success looks like:**
- Claude Desktop and Claude Code can call RAG, Neo4j memory, and auth tools via natural language with zero extra configuration beyond adding the server URL
- Internal FastAPI apps can call the same tools over HTTP with OAuth2 JWT auth
- Adding a new tool requires creating one file and one registry line — no other changes
- Runs locally with `uvicorn`, packages into Docker, deploys to AWS ECS without code changes

---

## 2. Architecture

### 2.1 Approach

**Single FastAPI monolith** with two route groups sharing one `ToolRegistry`:

| Route group | Transport | Auth | Consumers |
|---|---|---|---|
| `/sse` + `/messages` | MCP SSE | Bearer token (JWT) on handshake | Claude Desktop, Claude Code, any MCP client |
| `/api/v1/*` | HTTP REST | OAuth2 JWT (FastAPI dependency) | Internal apps, curl, Postman |

A single `ChatAnthropic` instance (Claude) is shared across all LangGraph generate nodes.

### 2.2 High-Level Diagram

```
                        anthropic-mcp-hub  (FastAPI)
┌───────────────────────────────────────────────────────────┐
│                                                           │
│  ┌────────────────┐   ┌───────────────────────────────┐  │
│  │   MCP Layer    │   │        Tool Registry          │  │
│  │  /sse          │◄──►  rag_query    (LangGraph)     │  │
│  │  /messages     │   │  rag_ingest   (LangGraph)     │  │
│  └────────────────┘   │  neo4j_memory (LangChain)     │  │
│         ▲             │  auth_tool    (OAuth2+Redis)   │  │
│  ┌──────┴─────────┐   │  [future tools plug in here]  │  │
│  │   HTTP API     │◄──►                               │  │
│  │  /api/v1       │   └───────────────────────────────┘  │
│  │  (OAuth2 JWT)  │               ▲                       │
│  └────────────────┘               │                       │
│                        ChatAnthropic (Claude)             │
│                        single shared instance             │
└───────────────────────────────────────────────────────────┘
         ▲                          ▲
  Claude Desktop/Code          Internal apps
  (SSE transport)              (HTTP + OAuth2)
```

---

## 3. Project Structure

```
anthropic-mcp-hub/
├── app/
│   ├── main.py                   # App factory, router mounts, tool registration
│   ├── core/
│   │   ├── config.py             # Pydantic Settings (env vars)
│   │   ├── dependencies.py       # get_current_user OAuth2 dependency
│   │   └── anthropic_client.py   # Shared ChatAnthropic instance
│   │
│   ├── mcp/
│   │   ├── router.py             # GET /sse, POST /messages
│   │   ├── registry.py           # ToolRegistry: register(), get(), list_tools()
│   │   └── session.py            # SSE session lifecycle (open/close/stream)
│   │
│   ├── tools/
│   │   ├── base.py               # BaseTool ABC: name, description, schema, run()
│   │   ├── rag_query.py          # Calls query_graph from Rags/rag_pipeline.py
│   │   ├── rag_ingest.py         # Calls ingest_graph from Rags/rag_pipeline.py
│   │   ├── neo4j_memory.py       # Wraps Neo4jMemoryPipeline (LangChain + Neo4j)
│   │   └── auth_tool.py          # Token issue/validate via Redis
│   │
│   ├── api/
│   │   ├── router.py             # /api/v1/tools/{tool_name} REST endpoints
│   │   └── schemas.py            # Pydantic request/response models
│   │
│   └── auth/
│       ├── oauth2.py             # OAuth2 password flow, JWT issue + refresh
│       └── models.py             # User, Token pydantic models
│
├── tests/
│   ├── test_tools/               # Unit tests per tool (mocked LangGraph)
│   └── test_integration/         # httpx.AsyncClient against live test app
├── Dockerfile
├── docker-compose.yml            # app + redis + neo4j for local dev
├── pyproject.toml
├── .env.example
└── .gitignore
```

---

## 4. Component Specifications

### 4.1 `core/config.py`

Pydantic `BaseSettings` loading from environment / `.env`:

```python
class Settings(BaseSettings):
    anthropic_api_key: str
    neo4j_uri: str
    neo4j_username: str
    neo4j_password: str
    redis_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
```

### 4.2 `core/anthropic_client.py`

Single module-level `ChatAnthropic` instance imported by all LangGraph generate nodes:

```python
from langchain_anthropic import ChatAnthropic
from app.core.config import settings

llm = ChatAnthropic(
    model="claude-opus-4-5",
    api_key=settings.anthropic_api_key,
)
```

### 4.3 `tools/base.py`

```python
from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel

class BaseTool(ABC):
    name: str
    description: str
    input_schema: type[BaseModel]

    @abstractmethod
    async def run(self, input: dict[str, Any]) -> dict[str, Any]: ...
```

### 4.4 `mcp/registry.py`

```python
class ToolRegistry:
    def register(self, tool: BaseTool) -> None: ...
    def get(self, name: str) -> BaseTool: ...          # raises ToolNotFoundError
    def list_tools(self) -> list[MCPToolDefinition]: ...
```

### 4.5 Tool Implementations

| Tool | Input | Output | Backing system |
|---|---|---|---|
| `rag_query` | `{query: str, top_k: int = 5}` | `{answer: str, sources: list[str]}` | `query_graph` (LangGraph, FAISS+BM25+Claude) |
| `rag_ingest` | `{text: str, metadata: dict}` | `{doc_id: str, chunks: int}` | `ingest_graph` (LangGraph, FAISS+BM25) |
| `neo4j_memory` | `{action: "store"\|"retrieve", content: str, user_id: str}` | `{result: str}` | `Neo4jMemoryPipeline` (LangChain + Neo4j) |
| `auth_tool` | `{action: "issue"\|"validate", username?: str, token?: str}` | `{token?: str, valid?: bool}` | Redis + JWT |

### 4.6 MCP Router (`mcp/router.py`)

- `GET /sse` — SSE handshake. Checks `Authorization: Bearer <jwt>`. Streams `tools/list` event on connect. Keeps connection alive.
- `POST /messages` — Receives MCP `CallToolRequest`, dispatches to `registry.get(tool_name).run(input)`, streams `tool_result` or `tool_error` back over the open SSE connection.

### 4.7 HTTP API Router (`api/router.py`)

- `POST /api/v1/tools/{tool_name}` — Protected by `get_current_user` dependency. Calls same registry. Returns JSON.
- `GET /api/v1/tools` — Lists all registered tools with their schemas.

### 4.8 Auth (`auth/oauth2.py`)

- `POST /auth/token` — OAuth2 password flow. Issues `access_token` (JWT, 30 min) + `refresh_token` (JWT, 7 days, stored in Redis for revocation).
- `POST /auth/refresh` — Accepts refresh token, issues new access token.
- `POST /auth/revoke` — Deletes refresh token from Redis.

---

## 5. Data & State

| Store | Contents | Library | Lifetime |
|---|---|---|---|
| FAISS (in-memory) | RAG vector index | `faiss-cpu` | Process lifetime, re-seeded on startup |
| BM25 (in-memory) | Sparse keyword index | `rank-bm25` | Process lifetime |
| Neo4j | Long-term memory graph | `langchain-neo4j` | Persistent external DB |
| Redis | Refresh tokens, session revocation list | `redis-py` | Persistent external store |

---

## 6. Data Flow

### MCP SSE Path (Claude Desktop → RAG tool)
```
Claude Desktop
  → GET /sse  (Bearer JWT)
  ← SSE open + tools/list event
  → POST /messages {tool: "rag_query", input: {query: "..."}}
  → registry.get("rag_query").run(input)
  → query_graph.ainvoke(state)
      → retrieve_node  (FAISS + BM25 hybrid)
      → generate_node  (ChatAnthropic / Claude)
  ← SSE tool_result event {answer, sources}
```

### HTTP Path (Internal app → RAG tool)
```
Internal app
  → POST /auth/token {username, password}
  ← {access_token, refresh_token}
  → POST /api/v1/tools/rag_query  (Bearer access_token)
  → JWT decode (FastAPI dependency)
  → registry.get("rag_query").run(input)
  ← {answer, sources}
```

---

## 7. Error Handling

| Scenario | Behaviour |
|---|---|
| Tool `run()` raises | Caught in dispatcher → `tool_error` MCP event (SSE) or `422` JSON (HTTP) |
| Anthropic rate limit / timeout | LangGraph node: retry once with backoff, then structured error |
| FAISS index empty | `rag_query` returns `{"error": "index_empty", "message": "No documents ingested yet"}` |
| Invalid / expired JWT | 401 before tool is called |
| Neo4j unreachable | `neo4j_memory` returns degraded response; other tools unaffected |
| Unknown tool name | `ToolNotFoundError` → `tool_not_found` MCP event or 404 JSON |

---

## 8. Deployment

### Local
```bash
uvicorn app.main:app --reload --port 8000
```
- MCP SSE: `http://localhost:8000/sse`
- HTTP API: `http://localhost:8000/api/v1`
- Docs: `http://localhost:8000/docs`

### Docker Compose (local dev with dependencies)
```yaml
services:
  app:   # FastAPI MCP hub
  redis: # Token store
  neo4j: # Memory graph
```

### AWS ECS (future)
- Build Docker image → push to ECR
- ECS Fargate task, ALB terminating HTTPS
- Env vars from ECS task definition or AWS Secrets Manager
- No application code changes required

---

## 9. Testing Strategy

| Level | Approach |
|---|---|
| Unit | Each `Tool.run()` tested with mocked LangGraph graphs via `pytest` + `unittest.mock` |
| Integration | `httpx.AsyncClient` against live FastAPI app with real FAISS/BM25, mocked Neo4j + Redis |
| MCP protocol | Lightweight SSE client fixture: open connection, call tool, assert event shape |
| Auth | Token issue → protected route → 200; expired token → 401; revoked refresh → 401 |

---

## 10. Dependencies

```toml
[project]
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "pydantic>=2.0.0",
    "pydantic-settings>=2.0.0",
    "mcp>=1.0.0",                        # MCP Python SDK
    "langchain>=0.3.0",
    "langchain-core>=0.3.0",
    "langchain-community>=0.3.0",
    "langchain-anthropic>=0.3.0",
    "langchain-neo4j>=0.1.0",
    "langgraph>=0.2.0",
    "faiss-cpu>=1.8.0",
    "rank-bm25>=0.2.2",
    "langchain-huggingface>=0.1.0",
    "sentence-transformers>=3.0.0",
    "redis>=5.0.0",
    "python-jose[cryptography]>=3.3.0",   # JWT
    "passlib[bcrypt]>=1.7.4",             # Password hashing
    "python-multipart>=0.0.9",            # OAuth2 form parsing
    "httpx>=0.27.0",
]
```

---

## 11. Out of Scope (v1)

- Persistent FAISS index (disk-backed) — in-memory is sufficient for local + single-container
- Multi-user FAISS isolation — single shared index for now
- WebSocket transport — SSE covers Claude Desktop/Code needs
- Rate limiting per tool — add in v2 via Redis counters
- Streaming token-by-token responses from Claude — full response returned as one event
