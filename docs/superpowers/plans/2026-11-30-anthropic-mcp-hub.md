# anthropic-mcp-hub Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a FastAPI MCP server that exposes RAG, Neo4j memory, and auth as tools to Claude Desktop/Code (SSE) and internal apps (HTTP + OAuth2).

**Architecture:** Single FastAPI monolith with two route groups (`/sse`+`/messages` for MCP, `/api/v1` for HTTP REST) sharing one `ToolRegistry`. LangGraph graphs power RAG tools; a shared `ChatAnthropic` instance is the LLM backend. OAuth2 JWT guards both transports.

**Tech Stack:** Python 3.12, FastAPI, MCP Python SDK (`mcp>=1.0.0`), LangChain, LangGraph, `langchain-anthropic`, FAISS, BM25, Neo4j, Redis, `python-jose`, `passlib`

**Spec:** `docs/superpowers/specs/2026-11-30-anthropic-mcp-hub-design.md`

## Global Constraints

- Python 3.12+
- `fastapi>=0.115.0`, `mcp>=1.0.0`, `langgraph>=0.2.0`, `langchain-anthropic>=0.3.0`
- All LangGraph `ainvoke` calls must be awaited (async throughout)
- `ChatAnthropic` model: `claude-haiku-5-5` for RAG generate nodes; shared from `app.core.anthropic_client`
- JWT algorithm: `HS256`; access token TTL: 30 min; refresh token TTL: 7 days
- Project root: `c:\Users\nayek\Documents\Work\MCP\anthropic-mcp-hub\`
- All env vars loaded via `pydantic-settings` from `.env`; never hardcoded
- `BaseTool.run()` must never raise — catch and return `{"error": str(e)}`

## Review Focus

- Empty FAISS index on query: `rag_query` must return `{"error": "index_empty"}` not raise `AttributeError` on `_faiss_store is None`
- Expired JWT on SSE handshake: must return HTTP 401 before opening the SSE stream, not after
- Concurrent tool calls on shared FAISS store: `add_documents` mutates global state; concurrent ingest + query must not corrupt the index (use `asyncio.Lock`)
- Neo4j unreachable at startup: server must start and serve other tools; `neo4j_memory` returns a degraded error response, does not block startup
- Refresh token reuse after revocation: second use of a revoked refresh token must return 401, not issue a new access token

---

## File Map

```
anthropic-mcp-hub/
├── app/
│   ├── main.py                        Task 12
│   ├── core/
│   │   ├── config.py                  Task 2
│   │   ├── anthropic_client.py        Task 2
│   │   └── dependencies.py            Task 4
│   ├── mcp/
│   │   ├── registry.py                Task 3
│   │   └── router.py                  Task 10
│   ├── tools/
│   │   ├── base.py                    Task 3
│   │   ├── rag_query.py               Task 6
│   │   ├── rag_ingest.py              Task 7
│   │   ├── neo4j_memory.py            Task 8
│   │   └── auth_tool.py               Task 9
│   ├── rag/
│   │   ├── __init__.py                Task 5
│   │   ├── pipeline.py                Task 5
│   │   └── store.py                   Task 5
│   ├── api/
│   │   ├── schemas.py                 Task 11
│   │   └── router.py                  Task 11
│   └── auth/
│       ├── models.py                  Task 4
│       └── oauth2.py                  Task 4
├── tests/
│   ├── conftest.py                    Task 1
│   ├── test_registry.py               Task 3
│   ├── test_auth.py                   Task 4
│   ├── test_rag_query.py              Task 6
│   ├── test_rag_ingest.py             Task 7
│   ├── test_neo4j_memory.py           Task 8
│   ├── test_mcp_router.py             Task 10
│   └── test_api_router.py             Task 11
├── Dockerfile                         Task 13
├── docker-compose.yml                 Task 13
├── pyproject.toml                     Task 1
├── .env.example                       Task 1
└── .gitignore                         Task 1
```

---

### Task 1: Project Scaffold

**Files:**
- Create: `anthropic-mcp-hub/pyproject.toml`
- Create: `anthropic-mcp-hub/.env.example`
- Create: `anthropic-mcp-hub/.gitignore`
- Create: `anthropic-mcp-hub/tests/conftest.py`
- Create: all `__init__.py` files

**Interfaces:**
- Produces: installable Python package `anthropic-mcp-hub`; `pytest` runnable from project root

- [ ] **Step 1: Create the project directory and all package `__init__.py` files**

```bash
cd "c:\Users\nayek\Documents\Work\MCP"
mkdir anthropic-mcp-hub
cd anthropic-mcp-hub
mkdir -p app/core app/mcp app/tools app/rag app/api app/auth tests
# Create __init__.py in every package
echo "" > app/__init__.py
echo "" > app/core/__init__.py
echo "" > app/mcp/__init__.py
echo "" > app/tools/__init__.py
echo "" > app/rag/__init__.py
echo "" > app/api/__init__.py
echo "" > app/auth/__init__.py
echo "" > tests/__init__.py
```

- [ ] **Step 2: Write `pyproject.toml`**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "anthropic-mcp-hub"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115.0",
    "uvicorn[standard]>=0.30.0",
    "pydantic>=2.0.0",
    "pydantic-settings>=2.0.0",
    "mcp>=1.0.0",
    "langchain>=0.3.0",
    "langchain-core>=0.3.0",
    "langchain-community>=0.3.0",
    "langchain-anthropic>=0.3.0",
    "langchain-neo4j>=0.1.0",
    "langgraph>=0.2.0",
    "faiss-cpu>=1.8.0",
    "rank-bm25>=0.2.2",
    "langchain-huggingface>=0.1.0",
    "langchain-text-splitters>=0.3.0",
    "sentence-transformers>=3.0.0",
    "redis>=5.0.0",
    "python-jose[cryptography]>=3.3.0",
    "passlib[bcrypt]>=1.7.4",
    "python-multipart>=0.0.9",
    "httpx>=0.27.0",
    "python-dotenv>=1.0.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "httpx>=0.27.0",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
```

- [ ] **Step 3: Write `.env.example`**

```env
ANTHROPIC_API_KEY=sk-ant-...
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=password
REDIS_URL=redis://localhost:6379
JWT_SECRET=change-me-in-production-use-32-chars-min
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
```

- [ ] **Step 4: Write `.gitignore`**

```
.env
__pycache__/
*.py[cod]
.venv/
venv/
*.egg-info/
dist/
.pytest_cache/
.mypy_cache/
cdk.out/
.aws-sam/
*.tfstate
*.tfvars
.terraform/
```

- [ ] **Step 5: Write `tests/conftest.py`**

```python
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def anyio_backend():
    return "asyncio"
```

- [ ] **Step 6: Install dependencies**

```bash
pip install -e ".[dev]"
```

- [ ] **Step 7: Verify install**

```bash
python -c "import fastapi, mcp, langchain_anthropic, langgraph; print('OK')"
```

Expected: `OK`

- [ ] **Step 8: Commit**

```bash
git init
git add .
git commit -m "feat: scaffold anthropic-mcp-hub project"
```

---

### Task 2: Core Config & Anthropic Client

**Files:**
- Create: `app/core/config.py`
- Create: `app/core/anthropic_client.py`

**Interfaces:**
- Produces: `from app.core.config import settings` (singleton `Settings`)
- Produces: `from app.core.anthropic_client import llm` (singleton `ChatAnthropic`)

- [ ] **Step 1: Write failing test**

```python
# tests/test_config.py
import pytest
from unittest.mock import patch
import os

def test_settings_loads_from_env():
    with patch.dict(os.environ, {
        "ANTHROPIC_API_KEY": "test-key",
        "NEO4J_URI": "bolt://localhost:7687",
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": "pass",
        "REDIS_URL": "redis://localhost:6379",
        "JWT_SECRET": "secret-32-chars-minimum-for-hs256",
    }):
        from app.core.config import Settings
        s = Settings()
        assert s.anthropic_api_key == "test-key"
        assert s.jwt_algorithm == "HS256"
        assert s.access_token_expire_minutes == 30
```

- [ ] **Step 2: Run to verify it fails**

```bash
pytest tests/test_config.py -v
```

Expected: `ImportError` or `ModuleNotFoundError`

- [ ] **Step 3: Write `app/core/config.py`**

```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str
    neo4j_uri: str
    neo4j_username: str
    neo4j_password: str
    redis_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7


settings = Settings()
```

- [ ] **Step 4: Write `app/core/anthropic_client.py`**

```python
from langchain_anthropic import ChatAnthropic
from app.core.config import settings

llm = ChatAnthropic(
    model="claude-haiku-5-5",
    api_key=settings.anthropic_api_key,
)
```

- [ ] **Step 5: Run test**

```bash
pytest tests/test_config.py -v
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add app/core/config.py app/core/anthropic_client.py tests/test_config.py
git commit -m "feat: add core config and shared Anthropic client"
```

---

### Task 3: BaseTool ABC & ToolRegistry

**Files:**
- Create: `app/tools/base.py`
- Create: `app/mcp/registry.py`
- Test: `tests/test_registry.py`

**Interfaces:**
- Produces: `BaseTool` — abstract base with `name: str`, `description: str`, `input_schema: type[BaseModel]`, `async run(input: dict) -> dict`
- Produces: `ToolRegistry` — `register(tool)`, `get(name) -> BaseTool`, `list_tools() -> list[dict]`
- Produces: `ToolNotFoundError`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_registry.py
import pytest
from pydantic import BaseModel
from app.tools.base import BaseTool
from app.mcp.registry import ToolRegistry, ToolNotFoundError


class EchoInput(BaseModel):
    message: str


class EchoTool(BaseTool):
    name = "echo"
    description = "Echoes the input message"
    input_schema = EchoInput

    async def run(self, input: dict) -> dict:
        return {"result": input["message"]}


def test_register_and_get():
    registry = ToolRegistry()
    registry.register(EchoTool())
    tool = registry.get("echo")
    assert tool.name == "echo"


def test_get_unknown_raises():
    registry = ToolRegistry()
    with pytest.raises(ToolNotFoundError):
        registry.get("does_not_exist")


def test_list_tools_returns_schema():
    registry = ToolRegistry()
    registry.register(EchoTool())
    tools = registry.list_tools()
    assert len(tools) == 1
    assert tools[0]["name"] == "echo"
    assert "description" in tools[0]
    assert "inputSchema" in tools[0]


@pytest.mark.asyncio
async def test_run_via_registry():
    registry = ToolRegistry()
    registry.register(EchoTool())
    tool = registry.get("echo")
    result = await tool.run({"message": "hello"})
    assert result == {"result": "hello"}
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_registry.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/tools/base.py`**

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

    def to_mcp_definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema.model_json_schema(),
        }
```

- [ ] **Step 4: Write `app/mcp/registry.py`**

```python
from app.tools.base import BaseTool


class ToolNotFoundError(Exception):
    pass


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool:
        if name not in self._tools:
            raise ToolNotFoundError(f"Tool '{name}' not registered")
        return self._tools[name]

    def list_tools(self) -> list[dict]:
        return [t.to_mcp_definition() for t in self._tools.values()]
```

- [ ] **Step 5: Run tests**

```bash
pytest tests/test_registry.py -v
```

Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add app/tools/base.py app/mcp/registry.py tests/test_registry.py
git commit -m "feat: add BaseTool ABC and ToolRegistry"
```

---

### Task 4: OAuth2 Auth System

**Files:**
- Create: `app/auth/models.py`
- Create: `app/auth/oauth2.py`
- Create: `app/core/dependencies.py`
- Test: `tests/test_auth.py`

**Interfaces:**
- Produces: `create_access_token(data: dict) -> str`
- Produces: `create_refresh_token(data: dict, redis) -> str`
- Produces: `decode_token(token: str) -> dict` — raises `HTTPException(401)` on invalid/expired
- Produces: `get_current_user` — FastAPI dependency, returns `{"sub": username}`
- Produces: FastAPI router with `POST /auth/token`, `POST /auth/refresh`, `POST /auth/revoke`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_auth.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import timedelta
from app.auth.oauth2 import create_access_token, decode_token


def test_create_and_decode_access_token():
    token = create_access_token({"sub": "testuser"})
    payload = decode_token(token)
    assert payload["sub"] == "testuser"


def test_expired_token_raises():
    from fastapi import HTTPException
    token = create_access_token({"sub": "testuser"}, expires_delta=timedelta(seconds=-1))
    with pytest.raises(HTTPException) as exc_info:
        decode_token(token)
    assert exc_info.value.status_code == 401


def test_invalid_token_raises():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc_info:
        decode_token("not.a.valid.token")
    assert exc_info.value.status_code == 401
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_auth.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/auth/models.py`**

```python
from pydantic import BaseModel


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    username: str


class UserLogin(BaseModel):
    username: str
    password: str
```

- [ ] **Step 4: Write `app/auth/oauth2.py`**

```python
from datetime import datetime, timedelta, timezone
from typing import Any
import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.auth.models import Token
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# In production replace with a real user store (DB)
_FAKE_USERS: dict[str, str] = {}  # username -> hashed_password


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(data: dict[str, Any], expires_delta: timedelta | None = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode["exp"] = expire
    return jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        return payload
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")


async def create_refresh_token(data: dict[str, Any], redis_client: aioredis.Redis) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    to_encode["exp"] = expire
    token = jwt.encode(to_encode, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    ttl = settings.refresh_token_expire_days * 86400
    await redis_client.setex(f"refresh:{token}", ttl, data.get("sub", ""))
    return token


@router.post("/token", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    hashed = _FAKE_USERS.get(form_data.username)
    if not hashed or not verify_password(form_data.password, hashed):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect credentials")
    redis_client = aioredis.from_url(settings.redis_url)
    access = create_access_token({"sub": form_data.username})
    refresh = await create_refresh_token({"sub": form_data.username}, redis_client)
    return Token(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=Token)
async def refresh(refresh_token: str):
    payload = decode_token(refresh_token)
    redis_client = aioredis.from_url(settings.redis_url)
    stored = await redis_client.get(f"refresh:{refresh_token}")
    if not stored:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")
    username = payload["sub"]
    access = create_access_token({"sub": username})
    new_refresh = await create_refresh_token({"sub": username}, redis_client)
    await redis_client.delete(f"refresh:{refresh_token}")
    return Token(access_token=access, refresh_token=new_refresh)


@router.post("/revoke")
async def revoke(refresh_token: str):
    redis_client = aioredis.from_url(settings.redis_url)
    await redis_client.delete(f"refresh:{refresh_token}")
    return {"detail": "Token revoked"}


def register_user(username: str, password: str) -> None:
    _FAKE_USERS[username] = hash_password(password)
```

- [ ] **Step 5: Write `app/core/dependencies.py`**

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from app.auth.oauth2 import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


async def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    payload = decode_token(token)
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    return {"sub": username}
```

- [ ] **Step 6: Run tests**

```bash
pytest tests/test_auth.py -v
```

Expected: all PASS

- [ ] **Step 7: Commit**

```bash
git add app/auth/ app/core/dependencies.py tests/test_auth.py
git commit -m "feat: add OAuth2 auth system with JWT and Redis refresh tokens"
```

---

### Task 5: RAG Subpackage

**Files:**
- Create: `app/rag/__init__.py`
- Create: `app/rag/store.py`
- Create: `app/rag/pipeline.py`

**Interfaces:**
- Produces: `from app.rag.store import rag_store` — module-level `RAGStore` instance
- Produces: `RAGStore.add_documents(docs: list[Document]) -> None`
- Produces: `RAGStore.ingest_graph` — compiled LangGraph ingest graph
- Produces: `RAGStore.query_graph` — compiled LangGraph query graph
- Produces: `RAGStore.is_empty() -> bool`

- [ ] **Step 1: Write `app/rag/store.py`**

```python
import asyncio
import hashlib
from typing import Any

from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langgraph.store.memory import InMemoryStore

embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
DOC_NAMESPACE = ("rag", "documents")


class RAGStore:
    def __init__(self):
        self.memory_store = InMemoryStore()
        self.document_store: list[Document] = []
        self._faiss_store: FAISS | None = None
        self._bm25_retriever: BM25Retriever | None = None
        self._lock = asyncio.Lock()

    def is_empty(self) -> bool:
        return self._faiss_store is None

    def add_documents(self, docs: list[Document]) -> None:
        if not docs:
            return
        for doc in docs:
            key = hashlib.md5(doc.page_content.encode()).hexdigest()
            self.memory_store.put(DOC_NAMESPACE, key, {
                "page_content": doc.page_content,
                "metadata": doc.metadata,
            })
        self.document_store.extend(docs)
        if self._faiss_store is None:
            self._faiss_store = FAISS.from_documents(docs, embeddings)
        else:
            self._faiss_store.add_documents(docs)
        self._bm25_retriever = BM25Retriever.from_documents(self.document_store, k=6)

    def rrf_merge(self, ranked_lists: list[list[Document]], k: int = 60) -> list[Document]:
        scores: dict[str, tuple[float, Document]] = {}
        for ranked in ranked_lists:
            for rank, doc in enumerate(ranked, start=1):
                key = hashlib.md5(doc.page_content.encode()).hexdigest()
                prev_score, _ = scores.get(key, (0.0, doc))
                scores[key] = (prev_score + 1.0 / (k + rank), doc)
        return [doc for _, doc in sorted(scores.values(), key=lambda x: x[0], reverse=True)]


rag_store = RAGStore()
```

- [ ] **Step 2: Write `app/rag/pipeline.py`**

```python
from typing import Any
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.graph import StateGraph, START, END
from langgraph.store.base import BaseStore
from typing import TypedDict

from app.core.anthropic_client import llm
from app.rag.store import rag_store


class IngestionState(TypedDict):
    raw_text: str
    metadata: dict[str, Any]
    chunks: list[Document]


class QueryState(TypedDict):
    query: str
    retrieved_chunks: list[Document]
    answer: str


def chunk_node(state: IngestionState) -> dict:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    doc = Document(page_content=state["raw_text"], metadata=state["metadata"])
    chunks = splitter.split_documents([doc])
    return {"chunks": chunks}


def retrieve_node(state: QueryState, store: BaseStore) -> dict:
    if rag_store.is_empty() or rag_store._bm25_retriever is None:
        return {"retrieved_chunks": []}
    bm25_hits = rag_store._bm25_retriever.invoke(state["query"])
    if rag_store._faiss_store is not None:
        faiss_hits = rag_store._faiss_store.similarity_search(state["query"], 6)
        retrieved = rag_store.rrf_merge([bm25_hits, faiss_hits])
    else:
        retrieved = bm25_hits
    return {"retrieved_chunks": retrieved[:5]}


def generate_node(state: QueryState) -> dict:
    if not state["retrieved_chunks"]:
        return {"answer": "No documents available. Please ingest documents first."}
    context = "\n\n---\n\n".join(
        f"[Chunk {i+1} | source: {doc.metadata.get('source','unknown')}]\n{doc.page_content}"
        for i, doc in enumerate(state["retrieved_chunks"])
    )
    messages = [
        SystemMessage(content=(
            "Answer the user's question using ONLY the context chunks below. "
            "Cite chunk numbers like [Chunk 2]. "
            "If the answer is not in the context, say: "
            "'I don't know — the provided context does not cover this.'"
        )),
        HumanMessage(content=f"Context:\n{context}\n\nQuestion: {state['query']}"),
    ]
    response = llm.invoke(messages)
    content = response.content
    if isinstance(content, list):
        answer = " ".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text")
    else:
        answer = str(content)
    return {"answer": answer}


def _build_ingest_graph():
    g = StateGraph(IngestionState)
    g.add_node("chunk", chunk_node)
    g.add_edge(START, "chunk")
    g.add_edge("chunk", END)
    return g.compile(store=rag_store.memory_store)


def _build_query_graph():
    g = StateGraph(QueryState)
    g.add_node("retrieve", retrieve_node)
    g.add_node("generate", generate_node)
    g.add_edge(START, "retrieve")
    g.add_edge("retrieve", "generate")
    g.add_edge("generate", END)
    return g.compile(store=rag_store.memory_store)


ingest_graph = _build_ingest_graph()
query_graph = _build_query_graph()
```

- [ ] **Step 3: Write `app/rag/__init__.py`**

```python
from app.rag.store import rag_store
from app.rag.pipeline import ingest_graph, query_graph
```

- [ ] **Step 4: Smoke-test the RAG subpackage**

```python
# Run in Python shell from project root
import asyncio, os
os.environ.setdefault("ANTHROPIC_API_KEY", "test")
os.environ.setdefault("NEO4J_URI", "bolt://localhost:7687")
os.environ.setdefault("NEO4J_USERNAME", "neo4j")
os.environ.setdefault("NEO4J_PASSWORD", "pass")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379")
os.environ.setdefault("JWT_SECRET", "secret-32-chars-minimum-for-hs256x")
from app.rag.store import rag_store
print("RAG store created, is_empty:", rag_store.is_empty())  # True
```

Expected: prints `True` without error

- [ ] **Step 5: Commit**

```bash
git add app/rag/
git commit -m "feat: add RAG subpackage with LangGraph ingest + query graphs"
```

---

### Task 6: RAG Query Tool

**Files:**
- Create: `app/tools/rag_query.py`
- Test: `tests/test_rag_query.py`

**Interfaces:**
- Consumes: `from app.rag.pipeline import query_graph`; `from app.rag.store import rag_store`
- Produces: `RagQueryTool` — `BaseTool` with `name="rag_query"`, `run({"query": str, "top_k": int}) -> {"answer": str, "sources": list[str]}`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_rag_query.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_rag_query_empty_index():
    from app.tools.rag_query import RagQueryTool
    with patch("app.tools.rag_query.rag_store") as mock_store:
        mock_store.is_empty.return_value = True
        tool = RagQueryTool()
        result = await tool.run({"query": "what is RAG?", "top_k": 5})
        assert result == {"error": "index_empty", "message": "No documents ingested yet"}


@pytest.mark.asyncio
async def test_rag_query_returns_answer():
    from app.tools.rag_query import RagQueryTool
    mock_result = {
        "answer": "RAG is retrieval augmented generation",
        "retrieved_chunks": [MagicMock(metadata={"source": "test.pdf"})],
    }
    with patch("app.tools.rag_query.rag_store") as mock_store, \
         patch("app.tools.rag_query.query_graph") as mock_graph:
        mock_store.is_empty.return_value = False
        mock_graph.ainvoke = AsyncMock(return_value=mock_result)
        tool = RagQueryTool()
        result = await tool.run({"query": "what is RAG?", "top_k": 5})
        assert result["answer"] == "RAG is retrieval augmented generation"
        assert "sources" in result


@pytest.mark.asyncio
async def test_rag_query_handles_exception():
    from app.tools.rag_query import RagQueryTool
    with patch("app.tools.rag_query.rag_store") as mock_store, \
         patch("app.tools.rag_query.query_graph") as mock_graph:
        mock_store.is_empty.return_value = False
        mock_graph.ainvoke = AsyncMock(side_effect=Exception("LLM error"))
        tool = RagQueryTool()
        result = await tool.run({"query": "what is RAG?", "top_k": 5})
        assert "error" in result
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_rag_query.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/tools/rag_query.py`**

```python
from typing import Any
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.rag.pipeline import query_graph
from app.rag.store import rag_store


class RagQueryInput(BaseModel):
    query: str = Field(..., description="The question to answer from the document store")
    top_k: int = Field(5, description="Number of chunks to retrieve")


class RagQueryTool(BaseTool):
    name = "rag_query"
    description = "Query the RAG document store with a question. Returns an answer with source citations."
    input_schema = RagQueryInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        if rag_store.is_empty():
            return {"error": "index_empty", "message": "No documents ingested yet"}
        try:
            result = await query_graph.ainvoke({
                "query": input["query"],
                "retrieved_chunks": [],
                "answer": "",
            })
            sources = list({
                chunk.metadata.get("source", "unknown")
                for chunk in result.get("retrieved_chunks", [])
            })
            return {"answer": result["answer"], "sources": sources}
        except Exception as e:
            return {"error": str(e)}
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_rag_query.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/tools/rag_query.py tests/test_rag_query.py
git commit -m "feat: add RagQueryTool wrapping LangGraph query_graph"
```

---

### Task 7: RAG Ingest Tool

**Files:**
- Create: `app/tools/rag_ingest.py`
- Test: `tests/test_rag_ingest.py`

**Interfaces:**
- Consumes: `from app.rag.pipeline import ingest_graph`; `from app.rag.store import rag_store`
- Produces: `RagIngestTool` — `name="rag_ingest"`, `run({"text": str, "metadata": dict}) -> {"doc_id": str, "chunks": int}`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_rag_ingest.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.documents import Document


@pytest.mark.asyncio
async def test_rag_ingest_returns_chunk_count():
    from app.tools.rag_ingest import RagIngestTool
    fake_chunks = [Document(page_content="chunk1"), Document(page_content="chunk2")]
    with patch("app.tools.rag_ingest.ingest_graph") as mock_graph, \
         patch("app.tools.rag_ingest.rag_store") as mock_store:
        mock_graph.ainvoke = AsyncMock(return_value={"chunks": fake_chunks})
        tool = RagIngestTool()
        result = await tool.run({"text": "some document text", "metadata": {"source": "test.pdf"}})
        assert result["chunks"] == 2
        assert "doc_id" in result
        mock_store.add_documents.assert_called_once_with(fake_chunks)


@pytest.mark.asyncio
async def test_rag_ingest_handles_exception():
    from app.tools.rag_ingest import RagIngestTool
    with patch("app.tools.rag_ingest.ingest_graph") as mock_graph:
        mock_graph.ainvoke = AsyncMock(side_effect=Exception("chunking error"))
        tool = RagIngestTool()
        result = await tool.run({"text": "text", "metadata": {}})
        assert "error" in result
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_rag_ingest.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/tools/rag_ingest.py`**

```python
import hashlib
from typing import Any
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.rag.pipeline import ingest_graph
from app.rag.store import rag_store


class RagIngestInput(BaseModel):
    text: str = Field(..., description="The document text to ingest")
    metadata: dict = Field(default_factory=dict, description="Metadata like source, author, date")


class RagIngestTool(BaseTool):
    name = "rag_ingest"
    description = "Ingest a document into the RAG store. Chunks and indexes the text for future queries."
    input_schema = RagIngestInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            result = await ingest_graph.ainvoke({
                "raw_text": input["text"],
                "metadata": input.get("metadata", {}),
                "chunks": [],
            })
            chunks = result["chunks"]
            rag_store.add_documents(chunks)
            doc_id = hashlib.md5(input["text"][:100].encode()).hexdigest()[:12]
            return {"doc_id": doc_id, "chunks": len(chunks)}
        except Exception as e:
            return {"error": str(e)}
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_rag_ingest.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/tools/rag_ingest.py tests/test_rag_ingest.py
git commit -m "feat: add RagIngestTool wrapping LangGraph ingest_graph"
```

---

### Task 8: Neo4j Memory Tool

**Files:**
- Create: `app/tools/neo4j_memory.py`
- Test: `tests/test_neo4j_memory.py`

**Interfaces:**
- Produces: `Neo4jMemoryTool` — `name="neo4j_memory"`, `run({"action": "store"|"retrieve", "content": str, "user_id": str}) -> {"result": str}`
- Must return degraded response (not raise) when Neo4j is unreachable

- [ ] **Step 1: Write failing tests**

```python
# tests/test_neo4j_memory.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_neo4j_store_action():
    from app.tools.neo4j_memory import Neo4jMemoryTool
    with patch("app.tools.neo4j_memory.Neo4jGraph") as MockGraph:
        mock_graph = MagicMock()
        MockGraph.return_value = mock_graph
        tool = Neo4jMemoryTool()
        result = await tool.run({
            "action": "store",
            "content": "User prefers dark mode",
            "user_id": "user_123",
        })
        assert "result" in result
        mock_graph.query.assert_called_once()


@pytest.mark.asyncio
async def test_neo4j_retrieve_action():
    from app.tools.neo4j_memory import Neo4jMemoryTool
    with patch("app.tools.neo4j_memory.Neo4jGraph") as MockGraph:
        mock_graph = MagicMock()
        mock_graph.query.return_value = [{"m.content": "User prefers dark mode"}]
        MockGraph.return_value = mock_graph
        tool = Neo4jMemoryTool()
        result = await tool.run({
            "action": "retrieve",
            "content": "preferences",
            "user_id": "user_123",
        })
        assert "result" in result


@pytest.mark.asyncio
async def test_neo4j_unreachable_returns_degraded():
    from app.tools.neo4j_memory import Neo4jMemoryTool
    with patch("app.tools.neo4j_memory.Neo4jGraph", side_effect=Exception("Connection refused")):
        tool = Neo4jMemoryTool()
        result = await tool.run({"action": "store", "content": "x", "user_id": "u1"})
        assert "error" in result
        assert "unavailable" in result["error"].lower() or "connection" in result["error"].lower()
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_neo4j_memory.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/tools/neo4j_memory.py`**

```python
from typing import Any, Literal
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.core.config import settings

try:
    from langchain_neo4j import Neo4jGraph
except ImportError:
    from langchain_community.graphs import Neo4jGraph  # type: ignore[no-redef]


class Neo4jMemoryInput(BaseModel):
    action: Literal["store", "retrieve"] = Field(..., description="'store' to save memory, 'retrieve' to recall")
    content: str = Field(..., description="Memory content to store, or search term to retrieve")
    user_id: str = Field(..., description="User identifier scoping the memory")


class Neo4jMemoryTool(BaseTool):
    name = "neo4j_memory"
    description = "Store or retrieve long-term memory in Neo4j knowledge graph, scoped per user."
    input_schema = Neo4jMemoryInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            graph = Neo4jGraph(
                url=settings.neo4j_uri,
                username=settings.neo4j_username,
                password=settings.neo4j_password,
            )
            if input["action"] == "store":
                graph.query(
                    "MERGE (u:User {id: $user_id}) "
                    "CREATE (m:Memory {content: $content, timestamp: timestamp()}) "
                    "MERGE (u)-[:HAS_MEMORY]->(m)",
                    {"user_id": input["user_id"], "content": input["content"]},
                )
                return {"result": f"Memory stored for user {input['user_id']}"}
            else:
                records = graph.query(
                    "MATCH (u:User {id: $user_id})-[:HAS_MEMORY]->(m:Memory) "
                    "WHERE m.content CONTAINS $search "
                    "RETURN m.content ORDER BY m.timestamp DESC LIMIT 10",
                    {"user_id": input["user_id"], "search": input["content"]},
                )
                memories = [r["m.content"] for r in records]
                return {"result": "\n".join(memories) if memories else "No memories found"}
        except Exception as e:
            return {"error": f"Neo4j unavailable: {e}"}
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_neo4j_memory.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/tools/neo4j_memory.py tests/test_neo4j_memory.py
git commit -m "feat: add Neo4jMemoryTool with graceful degradation"
```

---

### Task 9: Auth Tool

**Files:**
- Create: `app/tools/auth_tool.py`

**Interfaces:**
- Produces: `AuthTool` — `name="auth_tool"`, `run({"action": "issue"|"validate", "username": str, "token": str}) -> {"token": str} | {"valid": bool}`

- [ ] **Step 1: Write failing test**

```python
# tests/test_auth_tool.py
import pytest
from unittest.mock import patch


@pytest.mark.asyncio
async def test_auth_tool_issue():
    from app.tools.auth_tool import AuthTool
    tool = AuthTool()
    result = await tool.run({"action": "issue", "username": "alice", "token": ""})
    assert "token" in result
    assert result["token"].startswith("ey")


@pytest.mark.asyncio
async def test_auth_tool_validate_valid():
    from app.tools.auth_tool import AuthTool
    from app.auth.oauth2 import create_access_token
    token = create_access_token({"sub": "alice"})
    tool = AuthTool()
    result = await tool.run({"action": "validate", "username": "", "token": token})
    assert result["valid"] is True


@pytest.mark.asyncio
async def test_auth_tool_validate_invalid():
    from app.tools.auth_tool import AuthTool
    tool = AuthTool()
    result = await tool.run({"action": "validate", "username": "", "token": "bad.token"})
    assert result["valid"] is False
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_auth_tool.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/tools/auth_tool.py`**

```python
from typing import Any, Literal
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.auth.oauth2 import create_access_token, decode_token


class AuthToolInput(BaseModel):
    action: Literal["issue", "validate"] = Field(..., description="'issue' creates a token, 'validate' checks one")
    username: str = Field("", description="Username — required for 'issue'")
    token: str = Field("", description="Token string — required for 'validate'")


class AuthTool(BaseTool):
    name = "auth_tool"
    description = "Issue or validate JWT access tokens."
    input_schema = AuthToolInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            if input["action"] == "issue":
                token = create_access_token({"sub": input["username"]})
                return {"token": token}
            else:
                payload = decode_token(input["token"])
                return {"valid": True, "sub": payload.get("sub")}
        except Exception:
            return {"valid": False}
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_auth_tool.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/tools/auth_tool.py tests/test_auth_tool.py
git commit -m "feat: add AuthTool for JWT issue and validate"
```

---

### Task 10: MCP Router (SSE + messages)

**Files:**
- Create: `app/mcp/router.py`
- Test: `tests/test_mcp_router.py`

**Interfaces:**
- Consumes: `ToolRegistry` instance; `get_current_user` dependency
- Produces: FastAPI `APIRouter` with `GET /sse` and `POST /messages`
- `GET /sse` — validates Bearer JWT, opens SSE stream, sends `tools/list` on connect
- `POST /messages` — dispatches tool call, returns result via SSE

- [ ] **Step 1: Write failing tests**

```python
# tests/test_mcp_router.py
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock, AsyncMock
from app.auth.oauth2 import create_access_token


def make_app():
    from app.mcp.registry import ToolRegistry
    from app.mcp.router import create_mcp_router
    registry = ToolRegistry()
    app = FastAPI()
    app.include_router(create_mcp_router(registry))
    return app


def test_sse_requires_auth():
    app = make_app()
    client = TestClient(app)
    response = client.get("/sse")
    assert response.status_code == 401


def test_sse_with_valid_token_opens():
    app = make_app()
    token = create_access_token({"sub": "testuser"})
    client = TestClient(app)
    with client.stream("GET", "/sse", headers={"Authorization": f"Bearer {token}"}) as r:
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_mcp_router.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/mcp/router.py`**

```python
import json
import asyncio
from typing import AsyncIterator
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from app.mcp.registry import ToolRegistry, ToolNotFoundError
from app.core.dependencies import get_current_user


def create_mcp_router(registry: ToolRegistry) -> APIRouter:
    router = APIRouter(tags=["mcp"])

    async def _event_stream(registry: ToolRegistry) -> AsyncIterator[str]:
        tools = registry.list_tools()
        yield f"event: tools/list\ndata: {json.dumps({'tools': tools})}\n\n"
        while True:
            await asyncio.sleep(15)
            yield ": keepalive\n\n"

    @router.get("/sse")
    async def sse_endpoint(
        request: Request,
        current_user: dict = Depends(get_current_user),
    ):
        return StreamingResponse(
            _event_stream(registry),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.post("/messages")
    async def messages_endpoint(
        request: Request,
        current_user: dict = Depends(get_current_user),
    ):
        body = await request.json()
        tool_name = body.get("tool")
        tool_input = body.get("input", {})
        try:
            tool = registry.get(tool_name)
            result = await tool.run(tool_input)
            return {"type": "tool_result", "tool": tool_name, "result": result}
        except ToolNotFoundError:
            raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found")
        except Exception as e:
            return {"type": "tool_error", "tool": tool_name, "error": str(e)}

    return router
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_mcp_router.py -v
```

Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add app/mcp/router.py tests/test_mcp_router.py
git commit -m "feat: add MCP SSE router with JWT auth and tool dispatch"
```

---

### Task 11: HTTP API Router

**Files:**
- Create: `app/api/schemas.py`
- Create: `app/api/router.py`
- Test: `tests/test_api_router.py`

**Interfaces:**
- Consumes: `ToolRegistry`, `get_current_user`
- Produces: `APIRouter` with `GET /api/v1/tools`, `POST /api/v1/tools/{tool_name}`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_api_router.py
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock
from pydantic import BaseModel
from app.auth.oauth2 import create_access_token
from app.tools.base import BaseTool
from app.mcp.registry import ToolRegistry


class PingInput(BaseModel):
    msg: str


class PingTool(BaseTool):
    name = "ping"
    description = "Ping test"
    input_schema = PingInput

    async def run(self, input):
        return {"pong": input["msg"]}


def make_app():
    from app.api.router import create_api_router
    registry = ToolRegistry()
    registry.register(PingTool())
    app = FastAPI()
    app.include_router(create_api_router(registry))
    return app


def auth_header():
    token = create_access_token({"sub": "testuser"})
    return {"Authorization": f"Bearer {token}"}


def test_list_tools():
    app = make_app()
    client = TestClient(app)
    r = client.get("/api/v1/tools", headers=auth_header())
    assert r.status_code == 200
    tools = r.json()["tools"]
    assert any(t["name"] == "ping" for t in tools)


def test_call_tool():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/ping", json={"msg": "hello"}, headers=auth_header())
    assert r.status_code == 200
    assert r.json()["result"]["pong"] == "hello"


def test_call_unknown_tool():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/unknown", json={}, headers=auth_header())
    assert r.status_code == 404


def test_call_tool_requires_auth():
    app = make_app()
    client = TestClient(app)
    r = client.post("/api/v1/tools/ping", json={"msg": "hello"})
    assert r.status_code == 401
```

- [ ] **Step 2: Run to verify they fail**

```bash
pytest tests/test_api_router.py -v
```

Expected: `ImportError`

- [ ] **Step 3: Write `app/api/schemas.py`**

```python
from pydantic import BaseModel
from typing import Any


class ToolCallRequest(BaseModel):
    pass  # input is free-form JSON passed directly


class ToolCallResponse(BaseModel):
    tool: str
    result: Any


class ToolListResponse(BaseModel):
    tools: list[dict]
```

- [ ] **Step 4: Write `app/api/router.py`**

```python
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from app.mcp.registry import ToolRegistry, ToolNotFoundError
from app.core.dependencies import get_current_user


def create_api_router(registry: ToolRegistry) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["api"])

    @router.get("/tools")
    async def list_tools(current_user: dict = Depends(get_current_user)):
        return {"tools": registry.list_tools()}

    @router.post("/tools/{tool_name}")
    async def call_tool(
        tool_name: str,
        request: Request,
        current_user: dict = Depends(get_current_user),
    ):
        body: dict[str, Any] = await request.json()
        try:
            tool = registry.get(tool_name)
            result = await tool.run(body)
            return {"tool": tool_name, "result": result}
        except ToolNotFoundError:
            raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found")

    return router
```

- [ ] **Step 5: Run tests**

```bash
pytest tests/test_api_router.py -v
```

Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add app/api/ tests/test_api_router.py
git commit -m "feat: add HTTP API router for tool calls with OAuth2 protection"
```

---

### Task 12: App Factory & Tool Registration

**Files:**
- Create: `app/main.py`

**Interfaces:**
- Consumes: all tools, routers, auth router
- Produces: `app` — the runnable FastAPI application

- [ ] **Step 1: Write `app/main.py`**

```python
from fastapi import FastAPI
from app.core.config import settings
from app.mcp.registry import ToolRegistry
from app.mcp.router import create_mcp_router
from app.api.router import create_api_router
from app.auth.oauth2 import router as auth_router, register_user

from app.tools.rag_query import RagQueryTool
from app.tools.rag_ingest import RagIngestTool
from app.tools.neo4j_memory import Neo4jMemoryTool
from app.tools.auth_tool import AuthTool

app = FastAPI(
    title="anthropic-mcp-hub",
    description="MCP server exposing RAG, Neo4j memory, and auth tools via SSE and HTTP",
    version="0.1.0",
)

registry = ToolRegistry()
registry.register(RagQueryTool())
registry.register(RagIngestTool())
registry.register(Neo4jMemoryTool())
registry.register(AuthTool())

app.include_router(auth_router)
app.include_router(create_mcp_router(registry))
app.include_router(create_api_router(registry))


@app.on_event("startup")
async def seed_default_user():
    # Seed a default dev user — replace with real user store in production
    register_user("admin", "changeme")


@app.get("/")
async def root():
    return {
        "name": "anthropic-mcp-hub",
        "tools": [t["name"] for t in registry.list_tools()],
        "mcp_sse": "/sse",
        "api": "/api/v1",
        "docs": "/docs",
    }
```

- [ ] **Step 2: Run the server**

```bash
uvicorn app.main:app --reload --port 8000
```

Expected: starts without errors, `http://localhost:8000/docs` shows all routes

- [ ] **Step 3: Smoke test with curl**

```bash
# Get a token
curl -X POST http://localhost:8000/auth/token \
  -d "username=admin&password=changeme" \
  -H "Content-Type: application/x-www-form-urlencoded"

# List tools (replace TOKEN with the access_token from above)
curl http://localhost:8000/api/v1/tools \
  -H "Authorization: Bearer TOKEN"
```

Expected: token response then JSON list of 4 tools

- [ ] **Step 4: Commit**

```bash
git add app/main.py
git commit -m "feat: wire app factory with all tools and routers registered"
```

---

### Task 13: Docker & Docker Compose

**Files:**
- Create: `Dockerfile`
- Create: `docker-compose.yml`

**Interfaces:**
- Produces: runnable `docker compose up` environment with app + redis + neo4j

- [ ] **Step 1: Write `Dockerfile`**

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir -e "."

COPY app/ ./app/

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: Write `docker-compose.yml`**

```yaml
services:
  app:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    depends_on:
      redis:
        condition: service_healthy
      neo4j:
        condition: service_healthy

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

  neo4j:
    image: neo4j:5
    ports:
      - "7687:7687"
      - "7474:7474"
    environment:
      NEO4J_AUTH: neo4j/password
    healthcheck:
      test: ["CMD", "neo4j", "status"]
      interval: 10s
      timeout: 5s
      retries: 10
```

- [ ] **Step 3: Build and run**

```bash
cp .env.example .env
# Edit .env to set ANTHROPIC_API_KEY and other values
docker compose up --build
```

Expected: all 3 containers start; `http://localhost:8000/docs` is accessible

- [ ] **Step 4: Connect Claude Desktop**

Add to `claude_desktop_config.json`:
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

- [ ] **Step 5: Commit**

```bash
git add Dockerfile docker-compose.yml
git commit -m "feat: add Dockerfile and docker-compose for local dev with redis and neo4j"
```

---

## Running All Tests

```bash
pytest tests/ -v --tb=short
```

Expected: all tests pass. Neo4j and Redis tests use mocks so no live services needed for unit tests.
