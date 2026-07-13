import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.bingx import (
    BingxDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_bingx_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_bingx_discovers_spot_and_perp():
    respx.get("https://open-api.bingx.com/openApi/spot/v1/common/symbols").mock(
        return_value=httpx.Response(200, json=_fix("bingx_spot.json"))
    )
    respx.get("https://open-api.bingx.com/openApi/swap/v2/quote/contracts").mock(
        return_value=httpx.Response(200, json=_fix("bingx_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await BingxDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # OLD-USDT dropped from both spot and perp (status=0)
    assert ("OLD/USDT", "spot") not in got
    assert ("OLD-PERP", "perp") not in got
    assert all(p.venue == "bingx" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_bingx_translator_round_trip():
    assert to_canonical_spot("BTC-USDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTC-USDT"
    assert to_canonical_perp("BTC-USDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC-USDT"


def test_bingx_registers_in_default_registry():
    register_bingx_symbols()
    reg = default_registry()
    assert reg.canonical("bingx", "BTC-USDT") == "BTC/USDT"
    assert reg.canonical("bingx-perp", "BTC-USDT") == "BTC-PERP"
