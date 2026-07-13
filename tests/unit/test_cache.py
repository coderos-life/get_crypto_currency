from datetime import UTC, datetime

from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair


def _pair(v="binance", s="BTC/USDT"):
    return DiscoveredPair(v, s, "spot", "BTC", "USDT", "BTCUSDT")


def _now():
    return datetime.now(UTC)


def test_get_empty_is_none():
    assert PairCache().get() is None


def test_set_and_get():
    c = PairCache()
    snap = Snapshot(
        pairs=(_pair(),),
        per_venue={"binance": VenueStatus("ok", 1, _now(), None)},
        generated_at=_now(),
    )
    c.set(snap)
    assert c.get() is snap


async def test_refresh_collects_and_swaps():
    c = PairCache()

    async def fake_collect():
        return Snapshot(pairs=(_pair(),), per_venue={}, generated_at=_now())

    await c.refresh(collect=fake_collect)
    snap = c.get()
    assert snap is not None
    assert len(snap.pairs) == 1


async def test_refresh_retains_stale_on_venue_error():
    c = PairCache()
    good = Snapshot(
        pairs=(_pair(),),
        per_venue={"binance": VenueStatus("ok", 1, _now(), None)},
        generated_at=_now(),
    )
    c.set(good)

    async def collect_with_error():
        return Snapshot(
            pairs=(),
            per_venue={"binance": VenueStatus("error", 0, None, "boom")},
            generated_at=_now(),
        )

    await c.refresh(collect=collect_with_error)
    got = c.get()
    assert got is not None
    assert any(p.venue == "binance" for p in got.pairs)
    assert got.per_venue["binance"].state == "error"
