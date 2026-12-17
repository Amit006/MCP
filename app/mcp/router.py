"""DEPRECATED: this is a pre-MCP-spec custom transport (a single
"tools/list" SSE event, then plain POST /messages with {"tool", "input"}).
It is NOT the real Model Context Protocol wire format — Claude Code/Desktop
cannot connect to it. Kept only for backward compatibility with whatever
already calls it; new integrations should use the stdio transport
(app/mcp/stdio_server.py) or the Streamable HTTP mount at /mcp
(app/main.py), both of which speak real JSON-RPC 2.0 MCP.
"""
import json
import asyncio
from typing import AsyncIterator
from fastapi import APIRouter, Depends, HTTPException, Request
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
