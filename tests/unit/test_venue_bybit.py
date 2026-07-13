import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.bybit import (
    BybitDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_bybit_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_bybit_discovers_spot_and_perp():
    respx.get("https://api.bybit.com/v5/market/instruments-info", params={"category": "spot"}).mock(
        return_value=httpx.Response(200, json=_fix("bybit_spot.json"))
    )
    respx.get(
        "https://api.bybit.com/v5/market/instruments-info", params={"category": "linear"}
    ).mock(return_value=httpx.Response(200, json=_fix("bybit_perp.json")))
    async with httpx.AsyncClient() as c:
        pairs = await BybitDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    # XRPUSDT dropped (status Closed); BTC-01AUG25 dropped (contractType LinearFutures)
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    assert ("XRP/USDT", "spot") not in got
    assert all(p.venue == "bybit" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_bybit_translator_round_trip():
    assert to_canonical_spot("BTCUSDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTCUSDT"
    assert to_canonical_perp("BTCUSDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTCUSDT"


def test_bybit_registers_in_default_registry():
    register_bybit_symbols()
    reg = default_registry()
    assert reg.canonical("bybit", "BTCUSDT") == "BTC/USDT"
    assert reg.canonical("bybit-perp", "BTCUSDT") == "BTC-PERP"
