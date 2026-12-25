"""Low-level MCP server (JSON-RPC 2.0) wrapping the existing ToolRegistry.

Shared by the stdio transport (app/mcp/stdio_server.py) and the Streamable
HTTP mount in app/main.py, so tool dispatch logic lives in exactly one
place. Tools are not touched: their name/description/inputSchema still
come from BaseTool.to_mcp_definition() via ToolRegistry.list_tools().
"""
import json
from mcp.server.lowlevel import Server
from mcp.types import TextContent, Tool
from app.core.identity import current_user_id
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
        # Take the user from this message's own HTTP request, not from whoever
        # opened the session. Stdio has no request, so it has no user.
        request = server.request_context.request
        current_user_id.set(request.scope["hub_user"] if request is not None else None)

        # registry.get() raises ToolNotFoundError for an unknown name; the SDK's
        # call_tool decorator catches any exception raised here and converts it
        # into a CallToolResult(isError=True) instead of propagating it, so this
        # covers both "unknown tool" and "tool crashed" the same safe way.
        tool = registry.get(name)
        result = await tool.run(arguments)
        return [TextContent(type="text", text=json.dumps(result))]

    return server
