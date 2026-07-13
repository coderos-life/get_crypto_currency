from crypto_parser.discovery import collect_snapshot
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


class Ok(VenueDiscoverer):
    venue = "ok"

    async def discover(self, client, config):
        return [DiscoveredPair("ok", "BTC/USDT", "spot", "BTC", "USDT", "BTCUSDT")]


class Boom(VenueDiscoverer):
    venue = "boom"

    async def discover(self, client, config):
        raise RuntimeError("nope")


async def test_collect_is_best_effort():
    snap = await collect_snapshot([Ok(), Boom()], CFG, timeout=5.0)
    assert snap.per_venue["ok"].state == "ok" and snap.per_venue["ok"].count == 1
    assert snap.per_venue["boom"].state == "error" and "nope" in snap.per_venue["boom"].error
    assert len(snap.pairs) == 1
