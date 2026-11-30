from fastapi import FastAPI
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
