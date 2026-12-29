import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.documents import Document


@pytest.mark.asyncio
async def test_rag_ingest_returns_chunk_count():
    from app.tools.rag_ingest import RagIngestTool
    fake_chunks = [Document(page_content="chunk1"), Document(page_content="chunk2")]
    with patch("app.tools.rag_ingest.ingest_graph") as mock_graph, \
         patch("app.tools.rag_ingest.rag_store") as mock_store:
        mock_graph.ainvoke = AsyncMock(return_value={"chunks": fake_chunks})
        tool = RagIngestTool()
        result = await tool.run({"text": "some document text", "metadata": {"source": "test.pdf"}})
        assert result["chunks"] == 2
        assert "doc_id" in result
        mock_store.replace_document.assert_called_once_with("test.pdf", fake_chunks)


@pytest.mark.asyncio
async def test_rag_ingest_handles_exception():
    from app.tools.rag_ingest import RagIngestTool
    with patch("app.tools.rag_ingest.ingest_graph") as mock_graph:
        mock_graph.ainvoke = AsyncMock(side_effect=Exception("chunking error"))
        tool = RagIngestTool()
        result = await tool.run({"text": "text", "metadata": {}})
        assert "error" in result
