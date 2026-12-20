"""Thread-safe in-process TTL cache for complete per-work graph snapshots.

The API process owns one :class:`GraphCache`. Repository functions that change
graph inputs (character counts, aliases or relations) broadcast invalidation to
all live caches in this process. This is sufficient for the current
single-process deployment; a multi-worker deployment needs a shared cache or
an invalidation channel (for example Redis pub/sub) behind the same methods.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from weakref import WeakSet

from app.api.schemas import GraphEdge, GraphNode


@dataclass(frozen=True, slots=True)
class GraphSnapshot:
    """Immutable full graph for one work, sorted independently of query params."""

    nodes: tuple[GraphNode, ...] = ()
    edges: tuple[GraphEdge, ...] = ()


@dataclass(frozen=True, slots=True)
class GraphCacheStats:
    hits: int = 0
    misses: int = 0
    invalidations: int = 0
    entries: int = 0


@dataclass(frozen=True, slots=True)
class _CacheEntry:
    snapshot: GraphSnapshot
    expires_at: float


_live_caches: WeakSet[GraphCache] = WeakSet()
_registry_lock = Lock()


class GraphCache:
    """Bounded LRU + TTL cache keyed only by ``work_id``."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        max_entries: int = 128,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0 or max_entries < 1:
            raise ValueError("ttl_seconds must be positive and max_entries at least 1")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._clock = clock
        self._lock = Lock()
        self._entries: OrderedDict[int, _CacheEntry] = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._invalidations = 0
        with _registry_lock:
            _live_caches.add(self)

    def get(self, work_id: int) -> GraphSnapshot | None:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(work_id)
            if entry is None:
                self._misses += 1
                return None
            if entry.expires_at <= now:
                del self._entries[work_id]
                self._misses += 1
                return None
            self._entries.move_to_end(work_id)
            self._hits += 1
            return entry.snapshot

    def set(self, work_id: int, snapshot: GraphSnapshot) -> None:
        expires_at = self._clock() + self.ttl_seconds
        with self._lock:
            self._entries[work_id] = _CacheEntry(snapshot=snapshot, expires_at=expires_at)
            self._entries.move_to_end(work_id)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def invalidate(self, work_id: int) -> bool:
        with self._lock:
            existed = self._entries.pop(work_id, None) is not None
            if existed:
                self._invalidations += 1
            return existed

    @property
    def stats(self) -> GraphCacheStats:
        with self._lock:
            return GraphCacheStats(
                hits=self._hits,
                misses=self._misses,
                invalidations=self._invalidations,
                entries=len(self._entries),
            )


def invalidate_graph_caches(work_id: int) -> None:
    """Invalidate ``work_id`` in every app cache living in this process.

    Called by repository write paths after the database flush succeeds. A
    rolled-back transaction can only cause an extra miss, never stale data.
    """

    with _registry_lock:
        caches = list(_live_caches)
    for cache in caches:
        cache.invalidate(work_id)
