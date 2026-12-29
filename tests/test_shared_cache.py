"""Opt-in shared pool: only answers a user chose to share are visible to others."""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.identity import current_user_id
from app.core.semantic_cache import semantic_cache
from app.tools.llm_inference import LLMInferenceTool

Q = "what is the refund policy"


@pytest.fixture(autouse=True)
def model(monkeypatch):
    """Real cache and tool; every prompt embeds the same, so any visible entry is a hit."""
    fake = AsyncMock()
    fake.ainvoke.side_effect = [
        SimpleNamespace(content=f"answer {i}", usage_metadata=None, response_metadata={}) for i in range(1, 10)
    ]
    monkeypatch.setattr("app.tools.llm_inference.llm", fake)
    monkeypatch.setattr(semantic_cache, "_embed", lambda _text: [1.0, 0.0])
    semantic_cache.enabled = True
    return fake


async def ask(user, prompt=Q, **options):
    token = current_user_id.set(user)
    try:
        return await LLMInferenceTool().run({"prompt": prompt, **options})
    finally:
        current_user_id.reset(token)


@pytest.mark.asyncio
async def test_shared_answer_reaches_another_user_without_naming_the_sharer():
    first = await ask("alice", share=True)
    assert first["shared"] is True
    bob = await ask("bob")
    assert (bob["response"], bob["cache_hit"], bob["cache_source"]) == ("answer 1", True, "shared")
    assert "alice" not in str(bob)


@pytest.mark.asyncio
async def test_answers_are_not_shared_by_default():
    await ask("alice")
    assert (await ask("bob"))["cache_hit"] is False


@pytest.mark.asyncio
async def test_own_private_answer_wins_over_the_shared_one():
    await ask("bob")
    await ask("alice", share=True)
    bob = await ask("bob")
    assert (bob["response"], bob["cache_source"]) == ("answer 1", "private")


@pytest.mark.asyncio
async def test_sharing_never_publishes_an_earlier_private_answer():
    await ask("alice", prompt="I am Alice, order 123, what is my refund")
    shared = await ask("alice", share=True)
    assert shared["response"] == "answer 2"
    assert (await ask("bob"))["response"] == "answer 2"


@pytest.mark.asyncio
async def test_different_system_prompts_do_not_mix_in_the_shared_pool():
    await ask("alice", share=True, system_prompt="Be terse.")
    assert (await ask("bob"))["cache_hit"] is False


@pytest.mark.asyncio
async def test_user_named_shared_cannot_write_to_the_pool_by_accident():
    await ask("shared")
    assert (await ask("bob"))["cache_hit"] is False


@pytest.mark.asyncio
async def test_long_prompts_are_not_shared():
    assert (await ask("alice", prompt="x" * 1001, share=True))["shared"] is False
    assert (await ask("bob"))["cache_hit"] is False


@pytest.mark.asyncio
async def test_long_prompts_do_not_read_the_shared_pool():
    await ask("alice", share=True)
    assert (await ask("bob", prompt="x" * 1001))["cache_hit"] is False


@pytest.mark.asyncio
async def test_shared_is_false_when_the_cache_is_off():
    semantic_cache.enabled = False
    assert (await ask("alice", share=True))["shared"] is False


@pytest.mark.asyncio
async def test_refresh_replaces_the_callers_cached_answer():
    await ask("alice")
    await ask("alice", use_cache=False)
    again = await ask("alice")
    assert (again["response"], again["cache_hit"]) == ("answer 2", True)


@pytest.mark.asyncio
async def test_shared_refresh_replaces_the_shared_answer():
    await ask("alice", share=True)
    await ask("alice", share=True, use_cache=False)
    assert (await ask("bob"))["response"] == "answer 2"


@pytest.mark.asyncio
async def test_private_refresh_leaves_the_shared_answer_alone():
    await ask("alice", share=True)
    await ask("alice", use_cache=False)
    assert (await ask("bob"))["response"] == "answer 1"
