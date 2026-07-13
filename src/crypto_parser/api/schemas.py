"""Pydantic response models for the pairs API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from crypto_parser.cache import VenueStatus
from crypto_parser.venues.base import DiscoveredPair


class PairOut(BaseModel):
    """A single discovered pair, as served over the API."""

    venue: str
    symbol: str
    kind: str
    base: str
    quote: str | None
    venue_symbol: str

    @classmethod
    def from_pair(cls, p: DiscoveredPair) -> PairOut:
        return cls(
            venue=p.venue,
            symbol=p.symbol,
            kind=p.kind,
            base=p.base,
            quote=p.quote,
            venue_symbol=p.venue_symbol,
        )


class PairsResponse(BaseModel):
    """Paginated list of pairs."""

    total: int
    limit: int
    offset: int
    generated_at: datetime | None
    pairs: list[PairOut]


class VenueOut(BaseModel):
    """One venue's discovery status."""

    venue: str
    state: str
    count: int
    last_updated: datetime | None
    error: str | None

    @classmethod
    def from_status(cls, venue: str, st: VenueStatus) -> VenueOut:
        return cls(
            venue=venue,
            state=st.state,
            count=st.count,
            last_updated=st.last_updated,
            error=st.error,
        )


class VenuesResponse(BaseModel):
    """List of venue statuses."""

    venues: list[VenueOut]


class HealthResponse(BaseModel):
    """Liveness + cache readiness."""

    status: str
    cache_ready: bool
    generated_at: datetime | None
