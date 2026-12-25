from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from app.tools.llm_inference import LLMInferenceTool


@pytest.mark.asyncio
async def test_llm_inference_sends_system_and_user_messages():
    model = AsyncMock()
    model.ainvoke.return_value = SimpleNamespace(content="Qwen is ready.", response_metadata={})

    with patch("app.tools.llm_inference.llm", model):
        result = await LLMInferenceTool().run({
            "prompt": "Is the local model ready?",
            "system_prompt": "Answer briefly.",
        })

    messages = model.ainvoke.await_args.args[0]
    assert isinstance(messages[0], SystemMessage)
    assert messages[0].content == "Answer briefly."
    assert isinstance(messages[1], HumanMessage)
    assert messages[1].content == "Is the local model ready?"
    assert result["response"] == "Qwen is ready."


@pytest.mark.asyncio
async def test_llm_inference_extracts_text_from_content_blocks():
    model = AsyncMock()
    model.ainvoke.return_value = SimpleNamespace(content=[
        {"type": "text", "text": "First sentence."},
        {"type": "image", "url": "ignored"},
        {"type": "text", "text": "Second sentence."},
    ], response_metadata={})

    with patch("app.tools.llm_inference.llm", model):
        result = await LLMInferenceTool().run({"prompt": "Summarize this."})

    messages = model.ainvoke.await_args.args[0]
    assert len(messages) == 1
    assert isinstance(messages[0], HumanMessage)
    assert result["response"] == "First sentence.\nSecond sentence."


@pytest.mark.asyncio
async def test_llm_inference_rejects_empty_prompt():
    model = AsyncMock()

    with patch("app.tools.llm_inference.llm", model):
        with pytest.raises(ValidationError):
            await LLMInferenceTool().run({"prompt": ""})

    model.ainvoke.assert_not_awaited()


@pytest.mark.asyncio
async def test_llm_inference_propagates_provider_errors():
    model = AsyncMock()
    model.ainvoke.side_effect = RuntimeError("Ollama is unreachable")

    with patch("app.tools.llm_inference.llm", model):
        with pytest.raises(RuntimeError, match="Ollama is unreachable"):
            await LLMInferenceTool().run({"prompt": "Check the local model."})
