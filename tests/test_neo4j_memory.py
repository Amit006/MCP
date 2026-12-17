import pytest
from unittest.mock import MagicMock, patch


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
