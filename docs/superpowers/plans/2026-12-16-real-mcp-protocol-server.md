# Real MCP Protocol Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn anthropic-mcp-hub's custom `/sse` + `/messages` HTTP layer into a real Model Context Protocol server (JSON-RPC 2.0, stdio + Streamable HTTP transports) that Claude Code can actually connect to, without touching the existing `/api/v1` HTTP API or JWT auth, and without rewriting any tool.

**Architecture:** One new module, `app/mcp/server.py`, builds an `mcp.server.lowlevel.Server` whose `list_tools`/`call_tool` handlers delegate straight to the existing `ToolRegistry`/`BaseTool` contract (`to_mcp_definition()`, `run()`). Two transports share that one server object: `app/mcp/stdio_server.py` (new process, no auth — this is how Claude Code/Desktop normally connect) and a Streamable HTTP mount at `/mcp` inside the existing FastAPI app (`StreamableHTTPSessionManager`, gated by the same `decode_token()` the REST API's `get_current_user` dependency already uses). The old `/sse`/`/messages` router keeps running unchanged, just marked deprecated in comments.

**Tech Stack:** Python 3.11, `mcp` SDK (installed: 1.27.1 — the low-level `Server`/`FastMCP`/`stdio_server`/`StreamableHTTPSessionManager` API line), FastAPI/Starlette, pytest + pytest-asyncio.

**Spec:** The task list in the user's original request (no separate spec doc — this plan's Global Constraints section below captures its requirements verbatim).

**Verified against official sources before writing this plan (do not re-derive from memory):**
- `modelcontextprotocol.io` spec (2025-06-18, matches the installed SDK's wire format): all messages are JSON-RPC; the two standard transports are **stdio** and **Streamable HTTP** (plain HTTP+SSE is legacy/replaced); `tools/call` params are `{name, arguments}`, result is `{content, isError}`.
- The `python-sdk` GitHub README's `main` branch documents a **different, newer v2 API** (`mcp.server.MCPServer`, `from mcp import Client`, decorator-only). PyPI's latest release is `2.3.0`; a `1.30.0` release also exists on the still-maintained 1.x line. **The installed `mcp==1.27.1` is on the 1.x line and does NOT have that v2 API** — it has `mcp.server.lowlevel.Server`, `mcp.server.fastmcp.FastMCP`, `mcp.server.stdio.stdio_server`, `mcp.server.streamable_http_manager.StreamableHTTPSessionManager`, confirmed by reading the installed source directly. This plan pins `mcp==1.27.1` for that reason — bumping to the `>=1.0.0` range already in `pyproject.toml` would silently pull 2.x and break everything here.
- Every API used below (`Server.list_tools()`/`call_tool()` decorators, `stdio_server()`, `StreamableHTTPSessionManager.run()`/`handle_request()`, `mcp.shared.memory.create_connected_server_and_client_session`, `ClientSession.list_tools()`/`call_tool()`) was exercised in a throwaway smoke script against the real installed package before this plan was written, including a real JWT-gated Streamable HTTP round trip through FastAPI's `TestClient` (401 without a token, a real `initialize` JSON-RPC response with one). Task code below is drawn from those confirmed runs, not guessed.
- `claude mcp add --help` (Claude Code 2.1.285, installed locally): stdio is the default transport; syntax is `claude mcp add <name> -e KEY=value -- <command> [args...]`. There is no `--cwd` flag, which is why Task 4 makes `Settings`' `.env` lookup absolute rather than relying on the subprocess's working directory.
- Port 8000: confirmed via `netstat` that nothing is currently bound to it. `server.err`'s bind-error log is stale, from a previous run. No process needs to be killed before Task 12.

## Global Constraints

- Never open, print, or log `.env` or any secret value; never paste a token/password into output, a commit message, or a doc.
- Do not commit anything — the final output is `git status` + a diff summary for the user to review.
- Do not change existing `/api/v1` behavior or the JWT auth logic (`app/core/dependencies.py`, `app/auth/oauth2.py`).
- Reuse `ToolRegistry`/`BaseTool`/`to_mcp_definition()` as-is — no tool gets rewritten.
- Keep `/sse` and `/messages` (`app/mcp/router.py`) working exactly as before; only add deprecation comments.
- Pin the exact `mcp` version tested (`==1.27.1`) in `pyproject.toml`, not a loose range.
- Tests mock Redis/Neo4j exactly like the existing suite (`unittest.mock.patch`), no live services.
- Fix any place (README) that states a test count to match the real `pytest tests/ -v` output after this plan lands.
- Ask before killing any process — and Task 12 confirms first whether anything is actually running on 8000.

## Review Focus

- **stdio subprocess launched from a different working directory than the repo root** (Claude Code's `claude mcp add` has no `--cwd` flag): `Settings()` must still find `.env`, or the subprocess crashes on import before any tool ever runs. Covered in Task 4 (absolute `env_file` path) with a test that checks the resolved path is absolute.
- **A tool's `run()` raising an arbitrary exception (not just "unknown tool")** must still come back as a normal MCP error result (`isError=True`), never an unhandled exception that kills the server process. Covered in Task 8 with a tool that deliberately raises.
- **The `/mcp` Streamable HTTP mount answering before the app's lifespan has entered `session_manager.run()`** raises `RuntimeError("Task group is not initialized...")` per the SDK's own source. Covered in Task 6's test by using `with TestClient(app) as client:` (which drives the lifespan) and asserting a real 200 JSON-RPC response, not just checking the route exists.
- **README/DEMO.md accidentally showing a real secret** (a JWT, an API key) in a copy-pasteable command, which would violate the "never print a secret" constraint the moment someone follows the doc. Covered in Task 11 by using `$TOKEN`/`YOUR_TOKEN` placeholders throughout and a final grep check for anything that looks like a real token.
- **`rag_query`'s existing "index_empty" dict is returned as the tool's *successful* payload (`isError=False`)**, not as an MCP-level error — a future reader could "fix" this into `isError=True` and silently change behavior the HTTP API already relies on. Covered in Task 8's test, which asserts `isError is False` for that specific case so the existing contract is pinned down, not just "no crash".

---

### Task 1: Repo hygiene — untracked log files in `.gitignore`

**Files:**
- Modify: `.gitignore`

**Interfaces:** None — this task has no code dependents.

- [ ] **Step 1: Add the missing entries**

`.gitignore` currently has `.env`, `__pycache__/`, `.pytest_cache/` etc. but not `server.log` / `server.err`, which is why `git status` shows them as untracked. Add two lines at the top:

```
.env
server.log
server.err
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

- [ ] **Step 2: Verify**

Run: `git status`
Expected: `server.log` and `server.err` no longer appear under "Untracked files".

- [ ] **Step 3: Commit**

```bash
git add .gitignore
git commit -m "chore: ignore server.log and server.err"
```

---

### Task 2: `word_count` tool (TDD)

**Files:**
- Create: `app/tools/word_count.py`
- Test: `tests/test_word_count.py`
- Modify: `app/main.py` (register the tool — see Task 6, which rewrites this file; for now just add the tool itself and its test)

**Interfaces:**
- Produces: `WordCountTool` (class, `app.tools.word_count.WordCountTool`), `name = "word_count"`, `input_schema = WordCountInput` with field `text: str`. `run({"text": ...}) -> {"word_count": int}`. Later tasks (3, 8) register and exercise it through the registry exactly like the other four tools.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_word_count.py
import pytest
from app.tools.word_count import WordCountTool


@pytest.mark.asyncio
async def test_word_count_basic():
    tool = WordCountTool()
    result = await tool.run({"text": "the quick brown fox"})
    assert result == {"word_count": 4}


@pytest.mark.asyncio
async def test_word_count_empty_string():
    tool = WordCountTool()
    result = await tool.run({"text": ""})
    assert result == {"word_count": 0}


def test_word_count_mcp_definition():
    tool = WordCountTool()
    definition = tool.to_mcp_definition()
    assert definition["name"] == "word_count"
    assert "text" in definition["inputSchema"]["properties"]
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_word_count.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.tools.word_count'`

- [ ] **Step 3: Implement**

```python
# app/tools/word_count.py
from typing import Any
from pydantic import BaseModel, Field
from app.tools.base import BaseTool


class WordCountInput(BaseModel):
    text: str = Field(..., description="The text to count words in")


class WordCountTool(BaseTool):
    name = "word_count"
    description = "Counts the number of words in a block of text."
    input_schema = WordCountInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        return {"word_count": len(input["text"].split())}
```

- [ ] **Step 4: Run and confirm it passes**

Run: `pytest tests/test_word_count.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add app/tools/word_count.py tests/test_word_count.py
git commit -m "feat: add word_count tool"
```

---

### Task 3: Neo4j lazy, cached graph connection

**Files:**
- Modify: `app/tools/neo4j_memory.py`
- Modify: `tests/test_neo4j_memory.py` (add one new test; the three existing tests must keep passing unmodified)

**Interfaces:**
- `Neo4jMemoryTool.__init__` now exists and sets `self._graph: Neo4jGraph | None = None`.
- Produces: `Neo4jMemoryTool._get_graph() -> Neo4jGraph`, lazily creates then caches on the **instance** (not module-level — module-level caching would leak a mocked `Neo4jGraph` from one test into the next, since the existing tests each `patch("app.tools.neo4j_memory.Neo4jGraph")` independently and construct a fresh `Neo4jMemoryTool()` per test).

- [ ] **Step 1: Write the failing test for caching**

```python
# add to tests/test_neo4j_memory.py
@pytest.mark.asyncio
async def test_neo4j_graph_is_created_lazily_and_cached():
    from app.tools.neo4j_memory import Neo4jMemoryTool
    with patch("app.tools.neo4j_memory.Neo4jGraph") as MockGraph:
        mock_graph = MagicMock()
        MockGraph.return_value = mock_graph
        tool = Neo4jMemoryTool()
        assert MockGraph.call_count == 0  # not created at construction time

        await tool.run({"action": "store", "content": "a", "user_id": "u1"})
        await tool.run({"action": "store", "content": "b", "user_id": "u1"})

        assert MockGraph.call_count == 1  # created once, reused on the second call
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_neo4j_memory.py::test_neo4j_graph_is_created_lazily_and_cached -v`
Expected: FAIL — `AssertionError: assert 2 == 1` (current code calls `Neo4jGraph(...)` on every `run()`)

- [ ] **Step 3: Implement lazy caching, keeping the "unavailable" degradation path**

```python
# app/tools/neo4j_memory.py
from typing import Any, Literal
from pydantic import BaseModel, Field
from app.tools.base import BaseTool
from app.core.config import settings
from langchain_neo4j import Neo4jGraph


class Neo4jMemoryInput(BaseModel):
    action: Literal["store", "retrieve"] = Field(
        ..., description="'store' to save memory, 'retrieve' to recall"
    )
    content: str = Field(..., description="Memory content to store, or search term to retrieve")
    user_id: str = Field(..., description="User identifier scoping the memory")


class Neo4jMemoryTool(BaseTool):
    name = "neo4j_memory"
    description = "Store or retrieve long-term memory in Neo4j knowledge graph, scoped per user."
    input_schema = Neo4jMemoryInput

    def __init__(self) -> None:
        self._graph: Neo4jGraph | None = None

    def _get_graph(self) -> Neo4jGraph:
        if self._graph is None:
            # Only assign on success: a failed connection must not be cached,
            # so the next call retries instead of staying degraded forever.
            self._graph = Neo4jGraph(
                url=settings.neo4j_uri,
                username=settings.neo4j_username,
                password=settings.neo4j_password,
            )
        return self._graph

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        try:
            graph = self._get_graph()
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

- [ ] **Step 4: Run the whole file and confirm everything passes**

Run: `pytest tests/test_neo4j_memory.py -v`
Expected: 4 passed (3 existing + the new caching test), unmodified existing tests still green.

- [ ] **Step 5: Commit**

```bash
git add app/tools/neo4j_memory.py tests/test_neo4j_memory.py
git commit -m "fix: make neo4j_memory's graph connection lazy and cached per tool instance"
```

---

### Task 4: `app/mcp/server.py` — low-level MCP server wrapping the registry

**Files:**
- Create: `app/mcp/server.py`

**Interfaces:**
- Consumes: `ToolRegistry.list_tools() -> list[dict]` (each dict has `name`, `description`, `inputSchema`), `ToolRegistry.get(name) -> BaseTool` (raises `ToolNotFoundError`), `BaseTool.run(dict) -> dict`. All already exist in `app/mcp/registry.py` / `app/tools/base.py` — unchanged.
- Produces: `build_mcp_server(registry: ToolRegistry) -> mcp.server.lowlevel.Server`, used by Task 5 (stdio) and Task 6 (HTTP mount).

- [ ] **Step 1: Write the failing test**

```python
# tests/test_mcp_server.py
import json
import pytest
from mcp.shared.memory import create_connected_server_and_client_session
from pydantic import BaseModel
from app.tools.base import BaseTool
from app.mcp.registry import ToolRegistry
from app.mcp.server import build_mcp_server


class PingInput(BaseModel):
    msg: str


class PingTool(BaseTool):
    name = "ping"
    description = "ping"
    input_schema = PingInput

    async def run(self, input: dict) -> dict:
        return {"pong": input["msg"]}


@pytest.mark.asyncio
async def test_list_tools_exposes_registry_tools():
    registry = ToolRegistry()
    registry.register(PingTool())
    server = build_mcp_server(registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.list_tools()
        assert [t.name for t in result.tools] == ["ping"]
        assert result.tools[0].inputSchema["properties"]["msg"]["type"] == "string"


@pytest.mark.asyncio
async def test_call_tool_returns_json_text_content():
    registry = ToolRegistry()
    registry.register(PingTool())
    server = build_mcp_server(registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("ping", {"msg": "hello"})
        assert result.isError is False
        assert json.loads(result.content[0].text) == {"pong": "hello"}


@pytest.mark.asyncio
async def test_call_unknown_tool_returns_mcp_error_not_crash():
    registry = ToolRegistry()
    server = build_mcp_server(registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("ghost", {})
        assert result.isError is True
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_mcp_server.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.mcp.server'`

- [ ] **Step 3: Implement**

```python
# app/mcp/server.py
"""Low-level MCP server (JSON-RPC 2.0) wrapping the existing ToolRegistry.

Shared by the stdio transport (app/mcp/stdio_server.py) and the Streamable
HTTP mount in app/main.py, so tool dispatch logic lives in exactly one
place. Tools are not touched: their name/description/inputSchema still
come from BaseTool.to_mcp_definition() via ToolRegistry.list_tools().
"""
import json
from mcp.server.lowlevel import Server
from mcp.types import TextContent, Tool
from app.mcp.registry import ToolRegistry


def build_mcp_server(registry: ToolRegistry) -> Server:
    server = Server("anthropic-mcp-hub")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return [
            Tool(name=d["name"], description=d["description"], inputSchema=d["inputSchema"])
            for d in registry.list_tools()
        ]

    @server.call_tool()
    async def call_tool(name: str, arguments: dict) -> list[TextContent]:
        # registry.get() raises ToolNotFoundError for an unknown name; the SDK's
        # call_tool decorator catches any exception raised here and converts it
        # into a CallToolResult(isError=True) instead of propagating it, so this
        # covers both "unknown tool" and "tool crashed" the same safe way.
        tool = registry.get(name)
        result = await tool.run(arguments)
        return [TextContent(type="text", text=json.dumps(result))]

    return server
```

- [ ] **Step 4: Run and confirm it passes**

Run: `pytest tests/test_mcp_server.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add app/mcp/server.py tests/test_mcp_server.py
git commit -m "feat: add low-level MCP server wrapping ToolRegistry"
```

---

### Task 5: stdio transport entry point

**Files:**
- Create: `app/mcp/stdio_server.py`
- Modify: `app/core/config.py` (absolute `.env` path — see Review Focus)
- Test: `tests/test_config.py` (one new assertion)

**Interfaces:**
- Consumes: `build_mcp_server` (Task 4), `app.main.registry` (the single `ToolRegistry` instance — built in Task 6's rewrite of `app/main.py`; until Task 6 lands, `app/main.py` already exposes a module-level `registry`, so this import works today too).
- Produces: `python -m app.mcp.stdio_server` as a runnable entry point (used by Task 12's `claude mcp add`).

- [ ] **Step 1: Write the failing test for the `.env` path fix**

```python
# add to tests/test_config.py
def test_env_file_path_is_absolute():
    # A stdio subprocess can be launched from any working directory (Claude
    # Code's `claude mcp add` has no --cwd flag), so Settings must not depend
    # on the current process's cwd to find .env.
    import app.core.config as m
    from pathlib import Path
    assert Path(m.Settings.model_config["env_file"]).is_absolute()
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_config.py::test_env_file_path_is_absolute -v`
Expected: FAIL — `assert False` (`.env_file` is currently the relative string `".env"`)

- [ ] **Step 3: Fix `app/core/config.py`**

```python
# app/core/config.py
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(_ENV_FILE), extra="ignore")

    anthropic_api_key: str
    neo4j_uri: str
    neo4j_username: str
    neo4j_password: str
    redis_url: str
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    redis_enabled: bool = True


settings = Settings()
```

- [ ] **Step 4: Run and confirm it passes**

Run: `pytest tests/test_config.py -v`
Expected: 2 passed (existing `test_settings_loads_from_env` is unaffected — explicit env vars still override file values either way)

- [ ] **Step 5: Create the stdio entry point**

```python
# app/mcp/stdio_server.py
"""Stdio transport entry point: `python -m app.mcp.stdio_server`.

No HTTP/JWT auth here — stdio is launched as a trusted local subprocess by
the client itself (this is how Claude Code / Claude Desktop normally
connect), so there is no network boundary to guard.
"""
import anyio
from mcp.server.stdio import stdio_server
from app.mcp.server import build_mcp_server
from app.main import registry


async def _main() -> None:
    server = build_mcp_server(registry)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    anyio.run(_main)


if __name__ == "__main__":
    main()
```

- [ ] **Step 6: Smoke-test it manually (stdio servers can't be pytest'd end-to-end the same way)**

Run: `echo. | python -m app.mcp.stdio_server` (PowerShell: `"" | python -m app.mcp.stdio_server`) with a short timeout, or just:
Run: `python -c "import app.mcp.stdio_server"`
Expected: imports cleanly, no traceback (full interactive proof comes in Task 12 via the real `claude mcp add` / `claude -p` flow).

- [ ] **Step 7: Commit**

```bash
git add app/mcp/stdio_server.py app/core/config.py tests/test_config.py
git commit -m "feat: add stdio MCP transport entry point"
```

---

### Task 6: Streamable HTTP transport mounted in FastAPI, JWT-gated; deprecate old routes

**Files:**
- Modify: `app/main.py`
- Modify: `app/mcp/router.py` (deprecation comments only — behavior unchanged)
- Test: `tests/test_mcp_http.py`

**Interfaces:**
- Consumes: `build_mcp_server` (Task 4), `decode_token` (`app.auth.oauth2`, unchanged), `StreamableHTTPSessionManager` (`mcp.server.streamable_http_manager`).
- Produces: `app.main.registry` (module-level `ToolRegistry`, now including `word_count` from Task 2), `app.main.app` with a new `/mcp` mount. `/sse`, `/messages`, `/api/v1`, `/auth` all unchanged.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_mcp_http.py
from fastapi.testclient import TestClient
from app.auth.oauth2 import create_access_token


def test_mcp_http_requires_auth():
    from app.main import app
    with TestClient(app) as client:
        r = client.get("/mcp")
        assert r.status_code == 401


def test_mcp_http_authed_initialize_round_trip():
    from app.main import app
    token = create_access_token({"sub": "testuser"})
    with TestClient(app) as client:
        r = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "0"},
                },
            },
        )
        assert r.status_code == 200
        assert "anthropic-mcp-hub" in r.text
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_mcp_http.py -v`
Expected: FAIL — no `/mcp` route exists yet (404s instead of 401/200)

- [ ] **Step 3: Rewrite `app/main.py`**

```python
# app/main.py
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from app.mcp.registry import ToolRegistry
from app.mcp.router import create_mcp_router
from app.mcp.server import build_mcp_server
from app.api.router import create_api_router
from app.auth.oauth2 import router as auth_router, register_user, decode_token

from app.tools.rag_query import RagQueryTool
from app.tools.rag_ingest import RagIngestTool
from app.tools.neo4j_memory import Neo4jMemoryTool
from app.tools.auth_tool import AuthTool
from app.tools.word_count import WordCountTool

registry = ToolRegistry()
registry.register(RagQueryTool())
registry.register(RagIngestTool())
registry.register(Neo4jMemoryTool())
registry.register(AuthTool())
registry.register(WordCountTool())

mcp_server = build_mcp_server(registry)
_mcp_session_manager = StreamableHTTPSessionManager(app=mcp_server)


async def _mcp_http_app(scope, receive, send) -> None:
    """Streamable HTTP transport (JSON-RPC 2.0) at /mcp, gated by JWT.

    StreamableHTTPSessionManager is a raw ASGI app, not a FastAPI route
    function, so FastAPI's Depends(get_current_user) can't be attached to
    it directly. This calls the exact same decode_token() that
    get_current_user uses, so the check is identical in substance even
    though it isn't wired through Depends().
    """
    if scope["type"] == "http":
        headers = dict(scope["headers"])
        auth_header = headers.get(b"authorization", b"").decode("latin-1")
        if not auth_header.startswith("Bearer "):
            await JSONResponse({"detail": "Not authenticated"}, status_code=401)(scope, receive, send)
            return
        try:
            decode_token(auth_header.removeprefix("Bearer "))
        except HTTPException as e:
            await JSONResponse({"detail": e.detail}, status_code=e.status_code)(scope, receive, send)
            return
    await _mcp_session_manager.handle_request(scope, receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    register_user("admin", "changeme")
    # StreamableHTTPSessionManager.run() must wrap the app's lifetime, or
    # handle_request() raises RuntimeError("Task group is not initialized").
    async with _mcp_session_manager.run():
        yield


app = FastAPI(
    title="anthropic-mcp-hub",
    description="MCP server exposing RAG, Neo4j memory, auth and word_count tools via stdio, Streamable HTTP, and HTTP",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(create_mcp_router(registry))  # deprecated custom SSE/messages transport — see app/mcp/router.py
app.include_router(create_api_router(registry))
app.mount("/mcp", _mcp_http_app)


@app.get("/")
async def root():
    return {
        "name": "anthropic-mcp-hub",
        "tools": [t["name"] for t in registry.list_tools()],
        "mcp_stdio": "python -m app.mcp.stdio_server",
        "mcp_http": "/mcp (Streamable HTTP, JSON-RPC 2.0, Bearer auth)",
        "mcp_sse_deprecated": "/sse",
        "api": "/api/v1",
        "docs": "/docs",
    }
```

- [ ] **Step 4: Add deprecation comments to `app/mcp/router.py`**

```python
# app/mcp/router.py — add right below the existing imports
"""DEPRECATED: this is a pre-MCP-spec custom transport (a single
"tools/list" SSE event, then plain POST /messages with {"tool", "input"}).
It is NOT the real Model Context Protocol wire format — Claude Code/Desktop
cannot connect to it. Kept only for backward compatibility with whatever
already calls it; new integrations should use the stdio transport
(app/mcp/stdio_server.py) or the Streamable HTTP mount at /mcp
(app/main.py), both of which speak real JSON-RPC 2.0 MCP.
"""
```

(No behavior change — `create_mcp_router`, `/sse`, `/messages` stay exactly as they are.)

- [ ] **Step 5: Run and confirm it passes, and that nothing else broke**

Run: `pytest tests/ -v`
Expected: all tests pass, including the two new ones in `tests/test_mcp_http.py` and the existing `tests/test_mcp_router.py` (unchanged, still exercising the deprecated routes).

- [ ] **Step 6: Commit**

```bash
git add app/main.py app/mcp/router.py tests/test_mcp_http.py
git commit -m "feat: mount JWT-gated Streamable HTTP MCP transport at /mcp; deprecate /sse+/messages"
```

---

### Task 7: Pin the tested `mcp` SDK version

**Files:**
- Modify: `pyproject.toml`

**Interfaces:** None — this only affects what a fresh install resolves to.

- [ ] **Step 1: Pin the version**

```toml
# pyproject.toml — change this one line inside [project] dependencies
    "mcp==1.27.1",  # pinned: python-sdk main/PyPI 2.x is an incompatible rewrite (MCPServer/Client API); this code targets the tested 1.x Server/FastMCP/stdio_server/StreamableHTTPSessionManager API
```

- [ ] **Step 2: Reinstall and confirm resolution**

Run: `pip install -e ".[dev]"`
Expected: succeeds, no resolver conflict; `pip show mcp` still reports `1.27.1`.

- [ ] **Step 3: Commit**

```bash
git add pyproject.toml
git commit -m "build: pin mcp==1.27.1 (tested version; avoid incompatible v2 SDK)"
```

---

### Task 8: MCP server tests against the full real tool set

**Files:**
- Modify: `tests/test_mcp_server.py` (add tests using the app's actual registry, not just the `PingTool` fixture from Task 4)

**Interfaces:**
- Consumes: `app.main.registry` (all 5 real tools, after Task 6), `build_mcp_server`, `mcp.shared.memory.create_connected_server_and_client_session`.

- [ ] **Step 1: Write the failing tests**

```python
# add to tests/test_mcp_server.py
from unittest.mock import AsyncMock, patch
from app.main import registry as app_registry
from app.mcp.server import build_mcp_server as _build  # already imported above


@pytest.mark.asyncio
async def test_real_registry_lists_all_five_tools():
    server = _build(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.list_tools()
        assert {t.name for t in result.tools} == {
            "rag_query", "rag_ingest", "neo4j_memory", "auth_tool", "word_count",
        }


@pytest.mark.asyncio
async def test_rag_query_empty_index_is_a_result_not_a_crash():
    server = _build(app_registry)
    with patch("app.tools.rag_query.rag_store") as mock_store:
        mock_store.is_empty.return_value = True
        async with create_connected_server_and_client_session(server) as client:
            result = await client.call_tool("rag_query", {"query": "How long does a refund take?"})
            assert result.isError is False  # tool-level "no index yet" is a normal result, not an MCP error
            payload = json.loads(result.content[0].text)
            assert payload == {"error": "index_empty", "message": "No documents ingested yet"}


@pytest.mark.asyncio
async def test_word_count_via_real_registry():
    server = _build(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("word_count", {"text": "one two three"})
        assert result.isError is False
        assert json.loads(result.content[0].text) == {"word_count": 3}


@pytest.mark.asyncio
async def test_unknown_tool_is_mcp_error():
    server = _build(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("does_not_exist", {})
        assert result.isError is True


@pytest.mark.asyncio
async def test_tool_internal_crash_is_mcp_error_not_unhandled_exception():
    from app.mcp.registry import ToolRegistry
    from app.tools.base import BaseTool
    from pydantic import BaseModel

    class BoomInput(BaseModel):
        x: str

    class BoomTool(BaseTool):
        name = "boom"
        description = "always raises"
        input_schema = BoomInput

        async def run(self, input: dict) -> dict:
            raise ValueError("deliberate failure")

    registry = ToolRegistry()
    registry.register(BoomTool())
    server = _build(registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("boom", {"x": "y"})
        assert result.isError is True
```

- [ ] **Step 2: Run and confirm it fails**

Run: `pytest tests/test_mcp_server.py -v`
Expected: FAIL until Task 6's `app/main.py` registers all 5 tools (`neo4j_memory` import will also need a reachable `langchain_neo4j` package, already a dependency) — if Task 6 already landed, these should mostly pass already; fix any mismatch (e.g. tool name typo) before continuing.

- [ ] **Step 3: Run and confirm it passes**

Run: `pytest tests/test_mcp_server.py -v`
Expected: 8 passed (3 from Task 4 + 5 new)

- [ ] **Step 4: Commit**

```bash
git add tests/test_mcp_server.py
git commit -m "test: cover tools/list, tools/call, unknown-tool, and tool-crash via real registry"
```

---

### Task 9: Full suite + real pass count

**Files:** none (verification only)

- [ ] **Step 1: Run the whole suite**

Run: `pytest tests/ -v`

- [ ] **Step 2: Record the real total**

Note the final `N passed` line exactly as printed — this number goes into Task 11's README fix and into the final summary to the user. Do not estimate or round.

---

### Task 10: Demo assets

**Files:**
- Create: `demo/sample.txt`
- Create: `DEMO.md`

**Interfaces:** None — `demo/sample.txt` is ingested at runtime via `rag_ingest`; it is plain text, not code.

- [ ] **Step 1: Write the fictional sample policy**

```
# demo/sample.txt
FICTIONAL STORE POLICY — "Nimbus Goods" (this document is made up for a demo; it is not a real company's policy)

1. Standard orders ship within 2 business days of purchase.
2. Refunds are processed within 5 to 7 business days of us receiving the returned item.
3. Refunds are issued to the original payment method only.
4. Gift cards are non-refundable and cannot be redeemed for cash, but unused balances never expire.
5. Returns must be initiated within 30 days of delivery.
6. Items marked "final sale" cannot be returned or exchanged.
7. Shipping costs on returns are the customer's responsibility unless the item arrived damaged.
8. Exchanges for a different size or color follow the same 30-day window as refunds.
9. Order status and tracking are available at nimbus-goods.example/track (fictional domain).
10. Support can be reached at support@nimbus-goods.example (fictional address) during business hours.
```

- [ ] **Step 2: Write the 3-shot recording script**

```markdown
# DEMO.md — 3-shot recording script

Run these in order, on camera, from the `anthropic-mcp-hub` repo root with the venv/interpreter active.

## Shot 1 — the hub is a real MCP server Claude Code can see

```bash
claude mcp list
```
**What you should see:** `anthropic-mcp-hub` listed and connected (see README's "Connect from Claude Code" section for the exact `claude mcp add` command that registers it first, run once beforehand — not on camera).

## Shot 2 — adding a tool is one new file + one line

```bash
cat app/tools/base.py
```
**What you should see:** the `BaseTool` abstract class — `name`, `description`, `input_schema`, `async def run(...)`.

Then show the "Add a new tool" section of the README (the 6-line example), and that `word_count` already exists at `app/tools/word_count.py` as a real instance of that pattern — then add one more line to prove the loop: temporarily comment out `registry.register(WordCountTool())` in `app/main.py`, restart the server, run `claude mcp list` / hit `/` and show `word_count` is gone from the tool list; uncomment it, restart, show it reappears.

```bash
uvicorn app.main:app --port 8000
# in another terminal:
curl http://localhost:8000/
```
**What you should see:** the JSON root response's `"tools"` list with/without `word_count` depending on the comment state.

## Shot 3 — ask Claude Code to use the tools end-to-end

```bash
claude -p "Use the anthropic-mcp-hub tools. First list them, then ingest demo/sample.txt with rag_ingest, then answer 'How long does a refund take?' with rag_query and show the sources."
```
**What you should see:** Claude Code lists the 5 tools, calls `rag_ingest` with the contents of `demo/sample.txt`, then calls `rag_query` and answers "5 to 7 business days" (from policy line 2), citing `demo/sample.txt` as the source.
```

- [ ] **Step 3: Commit**

```bash
git add demo/sample.txt DEMO.md
git commit -m "docs: add demo sample policy and 3-shot recording script"
```

---

### Task 11: README updates

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Fix the tools table** — add the `word_count` row:

```markdown
| `word_count` | Counts the words in a block of text (demo tool — see DEMO.md) |
```

- [ ] **Step 2: Replace "Connect from Claude Desktop / Claude Code"** with only commands actually verified in Task 12 (fill in the real output there before finalizing this section — do not guess). Use this shape, with `$TOKEN` / `YOUR_TOKEN` as placeholders, never a real token:

```markdown
## Connect from Claude Code

**Recommended: stdio transport (no HTTP auth needed)**

```bash
claude mcp add anthropic-mcp-hub -e PYTHONPATH="/absolute/path/to/anthropic-mcp-hub" -- python -m app.mcp.stdio_server
claude mcp list   # should show anthropic-mcp-hub as connected
```

Replace `/absolute/path/to/anthropic-mcp-hub` with this repo's absolute path, and `python` with your interpreter's path if it's not on `PATH` (e.g. a venv's `python.exe`).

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
```

- [ ] **Step 3: Fix the test count**

Replace the `28 tests, no live services required...` line with the real number from Task 9's run, e.g. (fill in the actual figure):

```markdown
N tests, no live services required (Redis and Neo4j are mocked in tests).
```

- [ ] **Step 4: Add a "Security notes" section**

```markdown
## Security notes

- **Change the default login before using this anywhere but a local demo.** `app/main.py` seeds a default `admin` / `changeme` user on startup — replace `register_user("admin", "changeme")` with your own credential setup (or wire it to a real user store) before deploying.
- **Never commit `.env`.** It holds `ANTHROPIC_API_KEY`, Neo4j credentials, and `JWT_SECRET`. `.gitignore` already excludes it; don't override that.
- **What the JWT protects:** `/api/v1/*` (the REST tool API) and the `/mcp` Streamable HTTP transport both require a valid Bearer token, checked by the same `decode_token()`. The stdio transport (`python -m app.mcp.stdio_server`) has no auth of its own — it's a local subprocess, not a network listener, so the trust boundary is "who can launch this process on your machine," the same as any other local MCP server.
```

- [ ] **Step 5: Commit**

```bash
git add README.md
git commit -m "docs: fix tool list, test count, connection instructions, add security notes"
```

---

### Task 12: Prove it with the real Claude Code client

**Files:** none (verification only — this is the step that actually proves Claude Code can connect, per the user's explicit "do not claim success without the output" requirement)

- [ ] **Step 1: Confirm nothing is already running on port 8000**

Run: `netstat -ano | findstr :8000` (already checked once before this plan was written — nothing was bound. Re-check here in case something changed since.)
If something *is* now listening, stop and ask the user before touching it — do not kill it unasked.

- [ ] **Step 2: Register the stdio server**

Run (adjust the absolute path and interpreter to match the real machine):
```bash
claude mcp add anthropic-mcp-hub -e PYTHONPATH="C:\Users\nayek\Documents\Work\MCP\anthropic-mcp-hub" -- "C:\Program Files\Python311\python.exe" -m app.mcp.stdio_server
```
Capture the raw output.

- [ ] **Step 3: List servers and confirm it's connected**

Run: `claude mcp list`
Capture the raw output. If `anthropic-mcp-hub` shows anything other than connected, stop here, show the exact error, and fix it before continuing — do not proceed to Step 4 on a guess.

- [ ] **Step 4: Ask Claude Code to use it end-to-end**

Run:
```bash
claude -p "Use the anthropic-mcp-hub tools. First list them, then ingest demo/sample.txt with rag_ingest, then answer 'How long does a refund take?' with rag_query and show the sources."
```
Capture the raw output. Expected: tool list includes all 5 tools; `rag_ingest` succeeds on `demo/sample.txt`'s contents; `rag_query`'s answer mentions "5 to 7 business days" and cites `demo/sample.txt` as the source.

- [ ] **Step 5: If anything in Steps 2–4 failed, fix it and redo this task from Step 2**

Do not report success on any step that actually failed; show the real error text (with secrets redacted) and either fix the root cause in an earlier task or tell the user explicitly it's unresolved.

- [ ] **Step 6: Final report to the user**

Provide: `git status` + diff summary (no commit without being asked), the real `pytest tests/ -v` pass count from Task 9, the raw output of Steps 2–4 above, and an explicit list of anything that did not work or is unverified.
