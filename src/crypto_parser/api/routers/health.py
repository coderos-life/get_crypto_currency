"""Liveness endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Request

from crypto_parser.api.schemas import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    """Return liveness and whether the pair cache has been primed."""
    snap = request.app.state.cache.get()
    return HealthResponse(
        status="ok",
        cache_ready=snap is not None,
        generated_at=snap.generated_at if snap else None,
    )
