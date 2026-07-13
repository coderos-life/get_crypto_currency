"""List discovered pairs with filtering + pagination."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from crypto_parser.api.schemas import PairOut, PairsResponse
from crypto_parser.cache import Snapshot
from crypto_parser.venues.base import DiscoveredPair

router = APIRouter()

_MAX_LIMIT = 2000


def _snapshot_or_503(request: Request) -> Snapshot:
    snap = request.app.state.cache.get()
    if snap is None:
        raise HTTPException(
            status_code=503, detail="cache warming up", headers={"Retry-After": "5"}
        )
    return snap


def _filter(
    snap: Snapshot,
    *,
    venue: str | None,
    kind: str | None,
    base: str | None,
    quote: str | None,
    search: str | None,
) -> list[DiscoveredPair]:
    rows: list[DiscoveredPair] = list(snap.pairs)
    if venue:
        rows = [p for p in rows if p.venue == venue.lower()]
    if kind:
        rows = [p for p in rows if p.kind == kind.lower()]
    if base:
        rows = [p for p in rows if p.base == base.upper()]
    if quote:
        rows = [p for p in rows if (p.quote or "") == quote.upper()]
    if search:
        s = search.upper()
        rows = [p for p in rows if s in p.symbol or s in p.venue_symbol.upper()]
    return rows


def _page(rows: list[DiscoveredPair], snap: Snapshot, limit: int, offset: int) -> PairsResponse:
    total = len(rows)
    window = rows[offset : offset + limit]
    return PairsResponse(
        total=total,
        limit=limit,
        offset=offset,
        generated_at=snap.generated_at,
        pairs=[PairOut.from_pair(p) for p in window],
    )


@router.get("/pairs", response_model=PairsResponse)
async def list_pairs(
    request: Request,
    venue: str | None = None,
    kind: str | None = None,
    base: str | None = None,
    quote: str | None = None,
    search: str | None = None,
    limit: int = Query(500, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
) -> PairsResponse:
    """List all discovered pairs, filtered and paginated."""
    snap = _snapshot_or_503(request)
    rows = _filter(snap, venue=venue, kind=kind, base=base, quote=quote, search=search)
    return _page(rows, snap, limit, offset)


@router.get("/pairs/{venue}", response_model=PairsResponse)
async def list_pairs_for_venue(
    request: Request,
    venue: str,
    kind: str | None = None,
    base: str | None = None,
    quote: str | None = None,
    search: str | None = None,
    limit: int = Query(500, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
) -> PairsResponse:
    """List pairs for a single venue."""
    snap = _snapshot_or_503(request)
    rows = _filter(snap, venue=venue, kind=kind, base=base, quote=quote, search=search)
    return _page(rows, snap, limit, offset)
