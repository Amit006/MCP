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


from unittest.mock import patch
from app.main import registry as app_registry


@pytest.mark.asyncio
async def test_real_registry_lists_all_five_tools():
    server = build_mcp_server(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.list_tools()
        assert {t.name for t in result.tools} == {
            "rag_query", "rag_ingest", "neo4j_memory", "auth_tool", "word_count",
        }


@pytest.mark.asyncio
async def test_rag_query_empty_index_is_a_result_not_a_crash():
    server = build_mcp_server(app_registry)
    with patch("app.tools.rag_query.rag_store") as mock_store:
        mock_store.is_empty.return_value = True
        async with create_connected_server_and_client_session(server) as client:
            result = await client.call_tool("rag_query", {"query": "How long does a refund take?"})
            assert result.isError is False  # tool-level "no index yet" is a normal result, not an MCP error
            payload = json.loads(result.content[0].text)
            assert payload == {"error": "index_empty", "message": "No documents ingested yet"}


@pytest.mark.asyncio
async def test_word_count_via_real_registry():
    server = build_mcp_server(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("word_count", {"text": "one two three"})
        assert result.isError is False
        assert json.loads(result.content[0].text) == {"word_count": 3}


@pytest.mark.asyncio
async def test_unknown_tool_is_mcp_error():
    server = build_mcp_server(app_registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("does_not_exist", {})
        assert result.isError is True


@pytest.mark.asyncio
async def test_tool_internal_crash_is_mcp_error_not_unhandled_exception():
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
    server = build_mcp_server(registry)
    async with create_connected_server_and_client_session(server) as client:
        result = await client.call_tool("boom", {"x": "y"})
        assert result.isError is True
