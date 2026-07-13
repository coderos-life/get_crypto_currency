"""Fan out to all venue discoverers concurrently; assemble a Snapshot.

Best-effort: one venue raising never fails the others. Each venue's outcome is
recorded in ``per_venue`` as ok/error.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from datetime import UTC, datetime

import httpx

from crypto_parser.cache import Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

log = logging.getLogger(__name__)


async def collect_snapshot(
    discoverers: Sequence[VenueDiscoverer],
    config: DiscoveryConfig,
    *,
    timeout: float,  # noqa: ASYNC109 — forwarded to httpx.Timeout, not an asyncio deadline
    connect_timeout: float = 10.0,
) -> Snapshot:
    """Run every discoverer concurrently and build a Snapshot."""
    now = datetime.now(UTC)
    timeouts = httpx.Timeout(timeout, connect=connect_timeout)
    async with httpx.AsyncClient(timeout=timeouts, follow_redirects=True) as client:
        results = await asyncio.gather(
            *(_run_one(d, client, config) for d in discoverers),
            return_exceptions=False,
        )
    pairs: list[DiscoveredPair] = []
    per_venue: dict[str, VenueStatus] = {}
    for disc, (venue_pairs, err) in zip(discoverers, results, strict=True):
        if err is None:
            pairs.extend(venue_pairs)
            per_venue[disc.venue] = VenueStatus("ok", len(venue_pairs), now, None)
        else:
            log.warning("discovery failed for %s: %s", disc.venue, err)
            per_venue[disc.venue] = VenueStatus("error", 0, None, str(err))
    return Snapshot(pairs=tuple(pairs), per_venue=per_venue, generated_at=now)


async def _run_one(
    disc: VenueDiscoverer, client: httpx.AsyncClient, config: DiscoveryConfig
) -> tuple[list[DiscoveredPair], Exception | None]:
    try:
        return (await disc.discover(client, config), None)
    except Exception as exc:  # noqa: BLE001 — per-venue isolation is the whole point
        return ([], exc)
