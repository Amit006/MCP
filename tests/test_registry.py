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
