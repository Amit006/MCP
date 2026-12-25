import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _isolate_semantic_cache():
    """Off by default so unrelated tests never load the embedder or share answers."""
    from app.core.semantic_cache import semantic_cache

    semantic_cache.clear()
    semantic_cache.enabled = False
    yield
    semantic_cache.clear()
    semantic_cache.enabled = None
