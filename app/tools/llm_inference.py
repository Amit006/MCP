from collections.abc import Mapping
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.core.anthropic_client import llm
from app.tools.base import BaseTool


class LLMInferenceInput(BaseModel):
    prompt: str = Field(..., min_length=1, description="Prompt to send to the configured chat model")
    system_prompt: str | None = Field(
        default=None,
        description="Optional system instructions for the chat model",
    )


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        if content.strip():
            return content
        raise ValueError("LLM response contained no text")

    if isinstance(content, list):
        blocks = cast(list[object], content)
        text_parts: list[str] = []
        for part in blocks:
            if isinstance(part, str):
                text_parts.append(part)
            elif isinstance(part, Mapping):
                block = cast(Mapping[str, object], part)
                if block.get("type") == "text":
                    text = block.get("text")
                    if isinstance(text, str):
                        text_parts.append(text)

        answer = "\n".join(text_parts)
        if answer.strip():
            return answer

    raise ValueError("LLM response contained no text")


class LLMInferenceTool(BaseTool):
    name = "llm_inference"
    description = "Send a prompt directly to the configured chat model without RAG retrieval."
    input_schema = LLMInferenceInput

    async def run(self, input: dict[str, Any]) -> dict[str, Any]:
        request = LLMInferenceInput.model_validate(input)
        messages: list[HumanMessage | SystemMessage] = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))

        response = await llm.ainvoke(messages)
        return {"response": _extract_text(response.content)}
