import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.kucoin import (
    KucoinDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_kucoin_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_kucoin_discovers_spot_and_perp():
    respx.get("https://api.kucoin.com/api/v2/symbols").mock(
        return_value=httpx.Response(200, json=_fix("kucoin_spot.json"))
    )
    respx.get("https://api-futures.kucoin.com/api/v1/contracts/active").mock(
        return_value=httpx.Response(200, json=_fix("kucoin_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await KucoinDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert ("BTC/USDT", "spot") in got
    assert ("ETH/USDT", "spot") in got
    # XBTUSDTM -> BTC-PERP (XBT->BTC rename + trailing M stripped)
    assert ("BTC-PERP", "perp") in got
    assert ("ETH-PERP", "perp") in got
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # base for the renamed perp is canonical "BTC", not native "XBT"
    btc_perp = next(p for p in pairs if p.symbol == "BTC-PERP")
    assert btc_perp.base == "BTC"
    assert btc_perp.venue_symbol == "XBTUSDTM"
    # disabled spot row (enableTrading=false) and inverse XBTUSDM dropped
    assert ("OLD/USDT", "spot") not in got
    assert not any(p.venue_symbol == "XBTUSDM" for p in pairs)
    assert all(p.venue == "kucoin" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_kucoin_translator_round_trip():
    assert to_canonical_spot("BTC-USDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTC-USDT"
    assert to_canonical_perp("XBTUSDTM") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "XBTUSDTM"


def test_kucoin_registers_in_default_registry():
    register_kucoin_symbols()
    reg = default_registry()
    assert reg.canonical("kucoin", "BTC-USDT") == "BTC/USDT"
    assert reg.canonical("kucoin-perp", "XBTUSDTM") == "BTC-PERP"
