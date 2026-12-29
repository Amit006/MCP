from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from langchain_core.embeddings import Embeddings

from app.core.identity import current_user_id
from app.core.semantic_cache import SemanticCache, semantic_cache
from app.rag.store import RAGStore
from app.tools.llm_inference import LLMInferenceTool
from app.tools.rag_ingest import RagIngestTool
from app.tools.rag_query import RagQueryTool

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


def test_storing_a_reworded_question_replaces_the_old_answer():
    c = make()
    c.store("what is the refund policy", {"response": "old"})
    c.store("tell me the refund policy please", {"response": "new"})
    hit = c.lookup("what is the refund policy")
    assert hit and hit.value == {"response": "new"}
    assert len(c) == 1


def test_replacing_an_answer_keeps_other_questions_and_namespaces():
    c = make()
    c.store("refund", {"response": "other user"}, namespace="bob")
    c.store("shipping", {"response": "3 days"}, namespace="alice")
    c.store("refund", {"response": "new"}, namespace="alice")
    for prompt, namespace, expected in [
        ("refund", "bob", "other user"),
        ("shipping", "alice", "3 days"),
        ("refund", "alice", "new"),
    ]:
        hit = c.lookup(prompt, namespace)
        assert hit and hit.value == {"response": expected}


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


# --- invalidation by source document ---


def test_invalidate_by_doc_removes_only_entries_built_from_that_doc():
    c = make()
    c.store("refund", {"response": "a"}, doc_ids=("policy.md", "faq.md"))
    c.store("shipping", {"response": "b"}, namespace="bob", doc_ids=("policy.md",))
    c.store("password", {"response": "c"}, doc_ids=("faq.md",))
    assert c.invalidate_by_doc("policy.md") == 2
    assert c.lookup("refund") is None and c.lookup("shipping", "bob") is None
    assert c.lookup("password") is not None
    assert c.invalidate_by_doc("policy.md") == 0
    assert c.invalidate_by_doc("faq.md") == 1
    assert c._by_doc == {}


def test_reverse_index_is_emptied_by_every_kind_of_removal():
    now = [0.0]
    c = make(clock=lambda: now[0])
    c.store("refund", {"response": "a"}, doc_ids=("expires.md",))
    now[0] = 101
    c.lookup("refund")
    assert c._by_doc == {}

    c.store("refund", {"response": "a"}, doc_ids=("old.md",))
    c.store("refund", {"response": "b"}, doc_ids=("new.md",))  # replaces the answer
    assert set(c._by_doc) == {"new.md"}

    for word in ["shipping", "password", "delete"]:  # max 3: evicts "refund"
        c.store(word, {"response": word}, doc_ids=(f"{word}.md",))
    assert set(c._by_doc) == {"shipping.md", "password.md", "delete.md"}

    c.clear()
    assert c._by_doc == {}


class KeywordEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [fake_embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return fake_embed(text)


class EchoModel:
    """Answers with the prompt it was given, so a test can see which chunks it read."""

    def __init__(self):
        self.calls = 0
        self.during_call = None

    async def ainvoke(self, messages):
        self.calls += 1
        if self.during_call:
            hook, self.during_call = self.during_call, None
            await hook()
        return SimpleNamespace(content=messages[-1].content)


@pytest.fixture
def rag(monkeypatch):
    """The real RAG tools on an empty index, with a fake embedder and model."""
    store = RAGStore()
    store._embeddings = KeywordEmbeddings()
    for module in ("app.rag.pipeline", "app.tools.rag_ingest", "app.tools.rag_query"):
        monkeypatch.setattr(f"{module}.rag_store", store)
    model = EchoModel()
    monkeypatch.setattr("app.rag.pipeline.llm", model)
    monkeypatch.setattr(semantic_cache, "_embed", fake_embed)
    semantic_cache.enabled = True

    async def ingest(text, source="policy.md"):
        metadata = {"source": source} if source else {}
        return await RagIngestTool().run({"text": text, "metadata": metadata})

    async def ask(question="refund"):
        return await RagQueryTool().run({"query": question})

    return SimpleNamespace(store=store, model=model, ingest=ingest, ask=ask)


@pytest.mark.asyncio
async def test_reingesting_a_document_forgets_answers_built_from_it(rag):
    await rag.ingest("Refund window: 30 days.")
    first, second = await rag.ask(), await rag.ask()
    assert first["cache_hit"] is False and second["cache_hit"] is True
    assert second["answer"] == first["answer"] and second["sources"] == ["policy.md"]

    assert (await rag.ingest("Refund window: 15 days."))["invalidated"] == 1
    third = await rag.ask()
    assert third["cache_hit"] is False
    assert "15 days" in third["answer"] and "30 days" not in third["answer"]
    assert rag.model.calls == 2


@pytest.mark.asyncio
async def test_documents_without_a_source_do_not_replace_each_other(rag):
    a = await rag.ingest("Refund window: 30 days.", source=None)
    b = await rag.ingest("Shipping takes 3 days.", source=None)
    assert a["doc_id"] != b["doc_id"]
    assert len(rag.store.document_store) == 2


@pytest.mark.asyncio
async def test_rag_answers_are_private_to_a_user(rag):
    await rag.ingest("Refund window: 30 days.")
    token = current_user_id.set("alice")
    try:
        await rag.ask()
        current_user_id.set("bob")
        assert (await rag.ask())["cache_hit"] is False
    finally:
        current_user_id.reset(token)


@pytest.mark.asyncio
async def test_answer_is_not_cached_if_documents_change_while_it_is_written(rag):
    await rag.ingest("Refund window: 30 days.")
    rag.model.during_call = lambda: rag.ingest("Refund window: 15 days.")
    await rag.ask()
    assert len(semantic_cache) == 0
