"""Shared discovery types + the VenueDiscoverer abstract base."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx


@dataclass(frozen=True, slots=True)
class DiscoveredPair:
    """One tradable pair, normalized. ``venue`` is the bare exchange id."""

    venue: str
    symbol: str          # canonical: "BTC/USDT" | "BTC-PERP"
    kind: str            # "spot" | "perp"
    base: str
    quote: str | None    # None for perp
    venue_symbol: str    # native, e.g. "BTCUSDT"


@dataclass(frozen=True, slots=True)
class DiscoveryConfig:
    """Filters applied during discovery."""

    spot_quotes: frozenset[str]
    kinds: frozenset[str]


class VenueDiscoverer(ABC):
    """Fetches + normalizes one venue's spot/perp instruments."""

    venue: str

    @abstractmethod
    async def discover(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        """Return this venue's pairs matching ``config``. Raises on fetch error."""
        raise NotImplementedError
