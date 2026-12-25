from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.core.semantic_cache import SemanticCache, semantic_cache
from app.tools.llm_inference import LLMInferenceTool

# Tiny deterministic "embedder": one axis per keyword, so similarity is predictable.
AXES = ["refund", "shipping", "password", "delete", "keep"]


def fake_embed(text: str) -> list[float]:
    t = text.lower()
    vec = [float(t.count(a)) for a in AXES]
    return vec if any(vec) else [0.01] * len(AXES)


def make(**kw) -> SemanticCache:
    return SemanticCache(embed=fake_embed, threshold=0.9, max_entries=3, ttl_seconds=100, enabled=True, **kw)


def test_exact_hit_returns_stored_value():
    c = make()
    c.store("refund policy", {"response": "30 days"})
    hit = c.lookup("refund policy")
    assert hit and hit.value == {"response": "30 days"} and hit.similarity >= 0.99


def test_near_duplicate_hits():
    c = make()
    c.store("what is the refund policy", {"response": "30 days"})
    assert c.lookup("tell me the refund policy please") is not None


def test_dissimilar_prompt_misses():
    c = make()
    c.store("refund policy", {"response": "30 days"})
    assert c.lookup("shipping times") is None


def test_namespace_isolation():
    c = make()
    c.store("refund policy", {"response": "a"}, namespace="sys-A")
    assert c.lookup("refund policy", namespace="sys-B") is None
    assert c.lookup("refund policy", namespace="sys-A") is not None


def test_ttl_expiry():
    now = [0.0]
    c = make(clock=lambda: now[0])
    c.store("refund policy", {"response": "x"})
    now[0] = 101
    assert c.lookup("refund policy") is None
    assert len(c) == 0


def test_lru_eviction_keeps_recently_used():
    c = make()
    for word in ["refund", "shipping", "password"]:
        c.store(word, {"response": word})
    c.lookup("refund")  # refresh oldest
    c.store("delete", {"response": "delete"})  # evicts least recently used: shipping
    assert c.lookup("shipping") is None
    assert c.lookup("refund") is not None
    assert len(c) == 3


def test_disabled_cache_never_hits_or_stores():
    c = SemanticCache(embed=fake_embed, threshold=0.9, enabled=False)
    c.store("refund", {"response": "x"})
    assert len(c) == 0 and c.lookup("refund") is None


def test_embedding_failure_fails_open():
    def boom(_: str):
        raise RuntimeError("model missing")

    c = SemanticCache(embed=boom, threshold=0.9, enabled=True)
    c.store("refund", {"response": "x"})  # must not raise
    assert c.lookup("refund") is None


@pytest.mark.asyncio
async def test_tool_second_similar_call_skips_model():
    semantic_cache._embed = fake_embed
    semantic_cache.enabled = True
    model = AsyncMock()
    model.ainvoke.return_value = SimpleNamespace(content="30 days", usage_metadata={"output_tokens": 3}, response_metadata={})
    try:
        with patch("app.tools.llm_inference.llm", model):
            first = await LLMInferenceTool().run({"prompt": "what is the refund policy"})
            second = await LLMInferenceTool().run({"prompt": "tell me the refund policy please"})
            other = await LLMInferenceTool().run({"prompt": "refund policy", "system_prompt": "Be terse."})
    finally:
        from app.core.semantic_cache import _default_embed
        semantic_cache._embed = _default_embed
    assert first["cache_hit"] is False
    assert second["cache_hit"] is True and second["response"] == "30 days" and second["similarity"] >= 0.9
    assert other["cache_hit"] is False  # different system prompt -> separate namespace
    assert model.ainvoke.await_count == 2


@pytest.mark.asyncio
async def test_use_cache_false_skips_lookup_but_still_stores():
    semantic_cache._embed = fake_embed
    semantic_cache.enabled = True
    model = AsyncMock()
    model.ainvoke.return_value = SimpleNamespace(content="30 days", response_metadata={})
    try:
        with patch("app.tools.llm_inference.llm", model):
            a = await LLMInferenceTool().run({"prompt": "refund policy", "use_cache": False})
            b = await LLMInferenceTool().run({"prompt": "refund policy", "use_cache": False})
            c = await LLMInferenceTool().run({"prompt": "the refund policy"})
    finally:
        from app.core.semantic_cache import _default_embed
        semantic_cache._embed = _default_embed
    assert a["cache_hit"] is False and b["cache_hit"] is False
    assert c["cache_hit"] is True
    assert model.ainvoke.await_count == 2
