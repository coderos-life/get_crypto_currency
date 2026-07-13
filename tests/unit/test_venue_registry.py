from crypto_parser.venues.registry import ALL_VENUES, build_discoverers


def test_all_ten_registered():
    assert set(ALL_VENUES) == {
        "binance",
        "bybit",
        "okx",
        "bitget",
        "gateio",
        "htx",
        "kucoin",
        "bingx",
        "dydx",
        "hyperliquid",
    }


def test_build_filters_to_enabled():
    ds = build_discoverers(["binance", "dydx", "nope"])
    assert {d.venue for d in ds} == {"binance", "dydx"}
