from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Request
from app.mcp.registry import ToolRegistry, ToolNotFoundError
from app.core.dependencies import get_current_user
from app.tools.base import UpstreamError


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
        except UpstreamError as e:
            raise HTTPException(status_code=502, detail=str(e))

    return router
