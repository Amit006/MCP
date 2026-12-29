import json
import time
from collections.abc import Mapping
from typing import Any, cast

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.core.anthropic_client import llm
from app.core.config import settings
from app.core.identity import current_user_id
from app.core.semantic_cache import semantic_cache
from app.tools.base import BaseTool

# The embedder reads only the first 256 tokens, so two long prompts can look
# identical. Keep them out of the shared pool.
MAX_SHARED_PROMPT_CHARS = 1000


class LLMInferenceInput(BaseModel):
    prompt: str = Field(..., min_length=1, description="Prompt to send to the configured chat model")
    system_prompt: str | None = Field(
        default=None,
        description="Optional system instructions for the chat model",
    )
    use_cache: bool = Field(
        default=True,
        description="Set false to skip the semantic cache lookup and always call the model (the new answer replaces the cached one)",
    )
    share: bool = Field(
        default=False,
        description=(
            "Set true only when the user explicitly asks to share: makes this answer available to every "
            "user of this server. Never use it for prompts containing personal or confidential data."
        ),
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

        model_name = settings.ollama_model if settings.llm_provider == "ollama" else "claude-haiku-5-5"
        # Answers are private to a user: a prompt can hold personal data, and a
        # near match would hand one user's answer to another.
        # Only answers sent with share=true go into the pool everyone can read.
        system_prompt = request.system_prompt or ""
        private_ns = json.dumps(["user", current_user_id.get(), model_name, system_prompt])
        shared_ns = json.dumps(["shared", model_name, system_prompt])
        can_share = len(request.prompt) <= MAX_SHARED_PROMPT_CHARS

        start_time = time.time()
        hit = None
        source = "private"
        if request.use_cache:
            # A near match in the private cache may come from a personal prompt,
            # so never reuse it for an answer that is about to be shared.
            if not request.share:
                hit = semantic_cache.lookup(request.prompt, private_ns)
            if hit is None and can_share:
                hit = semantic_cache.lookup(request.prompt, shared_ns)
                source = "shared"
        if hit:
            cached = {k: v for k, v in hit.value.items() if k not in ("load_ms", "generate_ms")}
            return {
                **cached,
                "cache_hit": True,
                "cache_source": source,
                "shared": source == "shared",
                "similarity": hit.similarity,
                "time_ms": round((time.time() - start_time) * 1000, 1),
            }

        response = await llm.ainvoke(messages)
        elapsed_ms = (time.time() - start_time) * 1000

        text = _extract_text(response.content)

        result: dict[str, Any] = {
            "response": text,
            "model": model_name,
            "time_ms": round(elapsed_ms, 1),
        }

        usage = getattr(response, "usage_metadata", None)
        if usage:
            result["tokens_generated"] = usage.get("output_tokens", 0)

        meta = response.response_metadata or {}
        if "load_duration" in meta:
            result["load_ms"] = round(meta["load_duration"] / 1e6, 1)
            result["generate_ms"] = round(meta.get("eval_duration", 0) / 1e6, 1)

        semantic_cache.store(request.prompt, result, private_ns)
        shared = request.share and can_share and semantic_cache.store(request.prompt, result, shared_ns)
        return {**result, "cache_hit": False, "shared": shared}
