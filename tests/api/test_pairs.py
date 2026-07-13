from datetime import UTC, datetime

from fastapi.testclient import TestClient

from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair


def _client():
    app = create_app(start_refresh=False)
    c = PairCache()
    now = datetime.now(UTC)
    c.set(
        Snapshot(
            pairs=(
                DiscoveredPair("binance", "BTC/USDT", "spot", "BTC", "USDT", "BTCUSDT"),
                DiscoveredPair("binance", "BTC-PERP", "perp", "BTC", None, "BTCUSDT"),
                DiscoveredPair("okx", "ETH/USDT", "spot", "ETH", "USDT", "ETH-USDT"),
            ),
            per_venue={
                "binance": VenueStatus("ok", 2, now, None),
                "okx": VenueStatus("ok", 1, now, None),
            },
            generated_at=now,
        )
    )
    app.state.cache = c
    return TestClient(app)


def test_list_all():
    with _client() as c:
        j = c.get("/v1/pairs").json()
        assert j["total"] == 3 and len(j["pairs"]) == 3


def test_filter_venue_and_kind():
    with _client() as c:
        j = c.get("/v1/pairs", params={"venue": "binance", "kind": "perp"}).json()
        assert j["total"] == 1 and j["pairs"][0]["symbol"] == "BTC-PERP"


def test_filter_base_search():
    with _client() as c:
        assert c.get("/v1/pairs", params={"base": "ETH"}).json()["total"] == 1
        assert c.get("/v1/pairs", params={"search": "btc"}).json()["total"] == 2


def test_pagination():
    with _client() as c:
        j = c.get("/v1/pairs", params={"limit": 1, "offset": 1}).json()
        assert j["total"] == 3 and len(j["pairs"]) == 1 and j["offset"] == 1


def test_per_venue_path():
    with _client() as c:
        assert c.get("/v1/pairs/okx").json()["total"] == 1


def test_503_when_cache_cold():
    app = create_app(start_refresh=False)
    app.state.cache = PairCache()
    with TestClient(app) as c:
        assert c.get("/v1/pairs").status_code == 503
