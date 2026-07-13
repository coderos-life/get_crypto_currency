import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.binance import (
    BinanceDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_binance_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_binance_discovers_spot_and_perp():
    respx.get("https://api.binance.com/api/v3/exchangeInfo").mock(
        return_value=httpx.Response(200, json=_fix("binance_spot.json"))
    )
    respx.get("https://fapi.binance.com/fapi/v1/exchangeInfo").mock(
        return_value=httpx.Response(200, json=_fix("binance_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await BinanceDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert ("BTC/USDT", "spot") in got
    assert ("ETH/USDT", "spot") in got
    assert ("BTC-PERP", "perp") in got
    assert ("ETH-PERP", "perp") in got
    # ETHBTC dropped (quote not in set); XYZUSDT dropped (BREAK); dated future dropped
    assert ("ETH/BTC", "spot") not in got
    assert all(p.venue == "binance" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_binance_translator_round_trip():
    assert to_canonical_spot("BTCUSDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTCUSDT"
    assert to_canonical_perp("BTCUSDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTCUSDT"


def test_binance_registers_in_default_registry():
    register_binance_symbols()
    reg = default_registry()
    assert reg.canonical("binance", "BTCUSDT") == "BTC/USDT"
    assert reg.canonical("binance-perp", "BTCUSDT") == "BTC-PERP"
