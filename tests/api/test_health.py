from datetime import UTC, datetime

from fastapi.testclient import TestClient

from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair


def _app_with_cache():
    app = create_app(start_refresh=False)
    cache = PairCache()
    cache.set(
        Snapshot(
            pairs=(DiscoveredPair("binance", "BTC/USDT", "spot", "BTC", "USDT", "BTCUSDT"),),
            per_venue={"binance": VenueStatus("ok", 1, datetime.now(UTC), None)},
            generated_at=datetime.now(UTC),
        )
    )
    app.state.cache = cache
    return app


def test_health_ready():
    with TestClient(_app_with_cache()) as c:
        r = c.get("/health")
        assert r.status_code == 200 and r.json()["cache_ready"] is True


def test_health_not_ready():
    app = create_app(start_refresh=False)
    app.state.cache = PairCache()
    with TestClient(app) as c:
        assert c.get("/health").json()["cache_ready"] is False
