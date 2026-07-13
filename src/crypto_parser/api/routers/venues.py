"""List venues + freshness/status."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from crypto_parser.api.schemas import VenueOut, VenuesResponse

router = APIRouter()


@router.get("/venues", response_model=VenuesResponse)
async def list_venues(request: Request) -> VenuesResponse:
    """Return each venue's latest discovery status (count, freshness, errors)."""
    snap = request.app.state.cache.get()
    if snap is None:
        raise HTTPException(
            status_code=503, detail="cache warming up", headers={"Retry-After": "5"}
        )
    return VenuesResponse(
        venues=[VenueOut.from_status(v, st) for v, st in sorted(snap.per_venue.items())]
    )
