import pytest
from app.tools.word_count import WordCountTool


@pytest.mark.asyncio
async def test_word_count_basic():
    tool = WordCountTool()
    result = await tool.run({"text": "the quick brown fox"})
    assert result == {"word_count": 4}


@pytest.mark.asyncio
async def test_word_count_empty_string():
    tool = WordCountTool()
    result = await tool.run({"text": ""})
    assert result == {"word_count": 0}


def test_word_count_mcp_definition():
    tool = WordCountTool()
    definition = tool.to_mcp_definition()
    assert definition["name"] == "word_count"
    assert "text" in definition["inputSchema"]["properties"]
