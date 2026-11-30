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
    mock_chunk = MagicMock()
    mock_chunk.metadata = {"source": "test.pdf"}
    mock_result = {
        "answer": "RAG is retrieval augmented generation",
        "retrieved_chunks": [mock_chunk],
    }
    with patch("app.tools.rag_query.rag_store") as mock_store, \
         patch("app.tools.rag_query.query_graph") as mock_graph:
        mock_store.is_empty.return_value = False
        mock_graph.ainvoke = AsyncMock(return_value=mock_result)
        tool = RagQueryTool()
        result = await tool.run({"query": "what is RAG?", "top_k": 5})
        assert result["answer"] == "RAG is retrieval augmented generation"
        assert "sources" in result
        assert "test.pdf" in result["sources"]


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
