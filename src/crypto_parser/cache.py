"""In-memory snapshot + TTL background refresh.

The snapshot is swapped atomically after each refresh. When a venue errors on a
refresh, its previously-good pairs are retained (stale-but-served) and its
status is marked ``error`` so consumers can see the staleness via /v1/venues.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime

from crypto_parser.venues.base import DiscoveredPair

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class VenueStatus:
    """Per-venue outcome of the latest refresh."""

    state: str            # "ok" | "error"
    count: int
    last_updated: datetime | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Snapshot:
    """An immutable view of all discovered pairs at a point in time."""

    pairs: tuple[DiscoveredPair, ...]
    per_venue: dict[str, VenueStatus]
    generated_at: datetime


CollectFn = Callable[[], Awaitable["Snapshot"]]


class PairCache:
    """Holds the current snapshot; runs a background refresh loop."""

    def __init__(self) -> None:
        self._snapshot: Snapshot | None = None
        self._task: asyncio.Task[None] | None = None

    def get(self) -> Snapshot | None:
        """Return the current snapshot, or ``None`` before the first refresh."""
        return self._snapshot

    def set(self, snapshot: Snapshot) -> None:
        """Replace the current snapshot (used in tests / manual priming)."""
        self._snapshot = snapshot

    async def refresh(self, *, collect: CollectFn) -> None:
        """Run ``collect`` and swap in the result, retaining stale venue data."""
        fresh = await collect()
        self._snapshot = self._merge_stale(self._snapshot, fresh)

    @staticmethod
    def _merge_stale(prev: Snapshot | None, fresh: Snapshot) -> Snapshot:
        """Keep a venue's previous pairs when it errored on this refresh."""
        if prev is None:
            return fresh
        errored = {v for v, st in fresh.per_venue.items() if st.state == "error"}
        if not errored:
            return fresh
        retained = [p for p in prev.pairs if p.venue in errored]
        if not retained:
            return fresh
        return replace(fresh, pairs=tuple(fresh.pairs) + tuple(retained))

    def start(self, *, ttl_seconds: int, collect: CollectFn) -> None:
        """Start the background refresh loop (idempotent)."""
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(ttl_seconds, collect))

    async def _loop(self, ttl_seconds: int, collect: CollectFn) -> None:
        while True:
            try:
                await self.refresh(collect=collect)
            except Exception:  # noqa: BLE001 — loop must survive any refresh error
                log.exception("refresh loop iteration failed")
            await asyncio.sleep(ttl_seconds)

    async def stop(self) -> None:
        """Cancel the background loop if running."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
