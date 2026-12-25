"""In-memory semantic cache: return a stored answer for a near-duplicate prompt."""
import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)

EmbedFn = Callable[[str], list[float]]


@dataclass
class CacheHit:
    value: dict[str, Any]
    similarity: float


@dataclass
class _Entry:
    vector: np.ndarray
    namespace: str
    value: dict[str, Any]
    created: float


def _default_embed(text: str) -> list[float]:
    from app.rag.store import rag_store  # reuse the already-configured embedder

    return rag_store._get_embeddings().embed_query(text)


class SemanticCache:
    """Nearest-neighbour cache keyed by prompt embedding.

    Entries only match inside the same ``namespace`` (user + model + system
    prompt), so different users or instructions never share answers. LRU-capped, TTL-expiring, in memory.
    Any embedding failure is treated as a miss: the cache must never break inference.
    """

    def __init__(
        self,
        embed: EmbedFn | None = None,
        threshold: float | None = None,
        max_entries: int | None = None,
        ttl_seconds: float | None = None,
        enabled: bool | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._embed = embed or _default_embed
        self._threshold = threshold
        self._max_entries = max_entries
        self._ttl = ttl_seconds
        self._enabled = enabled
        self._clock = clock
        self._entries: OrderedDict[int, _Entry] = OrderedDict()
        self._next_id = 0

    # Settings are read lazily so tests/env changes apply without re-importing.
    @property
    def enabled(self) -> bool:
        return settings.semantic_cache_enabled if self._enabled is None else self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value

    @property
    def threshold(self) -> float:
        return settings.semantic_cache_threshold if self._threshold is None else self._threshold

    @property
    def max_entries(self) -> int:
        return settings.semantic_cache_max_entries if self._max_entries is None else self._max_entries

    @property
    def ttl(self) -> float:
        return settings.semantic_cache_ttl_seconds if self._ttl is None else self._ttl

    def __len__(self) -> int:
        return len(self._entries)

    def clear(self) -> None:
        self._entries.clear()

    def _vector(self, text: str) -> np.ndarray | None:
        try:
            vec = np.asarray(self._embed(text), dtype=np.float32)
        except Exception:
            logger.warning("semantic cache: embedding failed, skipping cache", exc_info=True)
            return None
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm else None

    def _expire(self) -> None:
        cutoff = self._clock() - self.ttl
        for key in [k for k, e in self._entries.items() if e.created < cutoff]:
            del self._entries[key]

    def lookup(self, prompt: str, namespace: str = "") -> CacheHit | None:
        if not self.enabled:
            return None
        self._expire()
        candidates = [(k, e) for k, e in self._entries.items() if e.namespace == namespace]
        if not candidates:
            return None
        vec = self._vector(prompt)
        if vec is None:
            return None
        sims = np.stack([e.vector for _, e in candidates]) @ vec
        best = int(np.argmax(sims))
        if float(sims[best]) < self.threshold:
            return None
        key, entry = candidates[best]
        self._entries.move_to_end(key)
        return CacheHit(value=dict(entry.value), similarity=round(float(sims[best]), 4))

    def store(self, prompt: str, value: dict[str, Any], namespace: str = "") -> bool:
        """Return whether the answer was stored."""
        if not self.enabled:
            return False
        vec = self._vector(prompt)
        if vec is None:
            return False
        self._entries[self._next_id] = _Entry(vec, namespace, dict(value), self._clock())
        self._next_id += 1
        while len(self._entries) > self.max_entries:
            self._entries.popitem(last=False)
        return True


semantic_cache = SemanticCache()
