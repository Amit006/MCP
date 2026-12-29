# cspell:ignore Streamable

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

from app.mcp.registry import ToolRegistry
from app.mcp.router import create_mcp_router
from app.mcp.server import build_mcp_server
from app.api.router import create_api_router
from app.auth.oauth2 import router as auth_router, register_user
from app.core.dependencies import get_current_user

from app.tools.rag_query import RagQueryTool
from app.tools.rag_ingest import RagIngestTool
from app.tools.llm_inference import LLMInferenceTool
from app.tools.neo4j_memory import Neo4jMemoryTool
from app.tools.auth_tool import AuthTool
from app.tools.word_count import WordCountTool
from app.tools.filesystem import register_file_tools
from app.tools.web_tools import register_web_tools

registry = ToolRegistry()
registry.register(RagQueryTool())
registry.register(RagIngestTool())
registry.register(LLMInferenceTool())
registry.register(Neo4jMemoryTool())
registry.register(AuthTool())
registry.register(WordCountTool())

# File tools are opt-in: they are registered only when MCP_FS_ROOT names the one
# folder they may touch. Without it, the server does not expose them at all.
if os.environ.get("MCP_FS_ROOT"):
    for _fs_tool in register_file_tools():
        registry.register(_fs_tool)

# Web lookup tools are opt-in too: they send queries to outside sites.
if os.environ.get("MCP_WEB_TOOLS", "").lower() in ("1", "true", "yes"):
    for _web_tool in register_web_tools():
        registry.register(_web_tool)

mcp_server = build_mcp_server(registry)
_mcp_session_manager = StreamableHTTPSessionManager(app=mcp_server)


async def _mcp_http_app(scope, receive, send) -> None:
    """Streamable HTTP transport (JSON-RPC 2.0) at /mcp, gated by JWT.

    StreamableHTTPSessionManager is a raw ASGI app, not a FastAPI route
    function, so FastAPI's Depends(get_current_user) can't be attached to
    it directly. Calling it by hand here keeps the check identical.

    The user is passed on in the ASGI scope because tools run in the MCP
    session's own task, which does not see context set by this request.
    """
    if scope["type"] == "http":
        headers = dict(scope["headers"])
        auth_header = headers.get(b"authorization", b"").decode("latin-1")
        if not auth_header.startswith("Bearer "):
            await JSONResponse({"detail": "Not authenticated"}, status_code=401)(scope, receive, send)
            return
        try:
            user = await get_current_user(auth_header.removeprefix("Bearer "))
        except HTTPException as e:
            await JSONResponse({"detail": e.detail}, status_code=e.status_code)(scope, receive, send)
            return
        scope["hub_user"] = user["sub"]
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
