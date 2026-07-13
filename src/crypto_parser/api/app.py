"""FastAPI app factory + lifespan-managed background refresh.

The venue registry (which imports every venue module) is imported lazily inside
``_make_collect`` so the app object and its routes can be constructed and tested
without pulling in all venue adapters.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from crypto_parser.cache import PairCache, Snapshot
from crypto_parser.core.logging import configure_logging
from crypto_parser.discovery import collect_snapshot
from crypto_parser.settings import Settings
from crypto_parser.venues.base import DiscoveryConfig


def _make_collect(settings: Settings) -> Callable[[], Awaitable[Snapshot]]:
    """Build the collect() closure. Imports the venue registry lazily."""
    from crypto_parser.venues.registry import build_discoverers

    discoverers = build_discoverers(settings.enabled_venues_list)
    cfg = DiscoveryConfig(spot_quotes=settings.spot_quotes_set, kinds=settings.kinds_set)

    async def _collect() -> Snapshot:
        return await collect_snapshot(
            discoverers,
            cfg,
            timeout=settings.http_timeout_seconds,
            connect_timeout=settings.http_connect_timeout_seconds,
        )

    return _collect


def create_app(*, settings: Settings | None = None, start_refresh: bool = True) -> FastAPI:
    """Construct the FastAPI application.

    :param settings: Config override (defaults to environment-derived Settings).
    :param start_refresh: If True, prime + start the background refresh loop on
        startup. Tests pass False and set ``app.state.cache`` manually.
    """
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cache: PairCache = getattr(app.state, "cache", None) or PairCache()
        app.state.cache = cache
        app.state.settings = settings
        if start_refresh:
            collect = _make_collect(settings)
            await cache.refresh(collect=collect)
            cache.start(ttl_seconds=settings.cache_ttl_seconds, collect=collect)
        try:
            yield
        finally:
            await cache.stop()

    app = FastAPI(title="Crypto Pair Parser", version="0.1.0", lifespan=lifespan)

    from crypto_parser.api.routers import health, pairs, venues

    app.include_router(health.router)
    app.include_router(pairs.router, prefix="/v1")
    app.include_router(venues.router, prefix="/v1")

    if settings.allow_manual_refresh:

        @app.post("/v1/refresh")
        async def _manual_refresh(request: Request) -> dict[str, str]:
            collect = _make_collect(request.app.state.settings)
            await request.app.state.cache.refresh(collect=collect)
            return {"status": "refreshed"}

    return app


app = create_app()
