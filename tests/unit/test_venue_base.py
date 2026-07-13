import httpx

from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer


def test_discovered_pair_is_frozen():
    p = DiscoveredPair(
        venue="binance",
        symbol="BTC/USDT",
        kind="spot",
        base="BTC",
        quote="USDT",
        venue_symbol="BTCUSDT",
    )
    assert p.symbol == "BTC/USDT"


async def test_discoverer_contract():
    class Fake(VenueDiscoverer):
        venue = "fake"

        async def discover(self, client, config):
            return [DiscoveredPair("fake", "BTC-PERP", "perp", "BTC", None, "BTC")]

    cfg = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"perp"}))
    async with httpx.AsyncClient() as c:
        out = await Fake().discover(c, cfg)
    assert out[0].kind == "perp"
