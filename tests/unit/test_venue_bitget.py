import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.bitget import (
    BitgetDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_bitget_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_bitget_discovers_spot_and_perp():
    respx.get("https://api.bitget.com/api/v2/spot/public/symbols").mock(
        return_value=httpx.Response(200, json=_fix("bitget_spot.json"))
    )
    respx.get(
        "https://api.bitget.com/api/v2/mix/market/contracts",
        params={"productType": "usdt-futures"},
    ).mock(return_value=httpx.Response(200, json=_fix("bitget_perp.json")))
    async with httpx.AsyncClient() as c:
        pairs = await BitgetDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # OLD spot row is offline -> dropped; OLD perp row is maintain -> dropped
    assert ("OLD/USDT", "spot") not in got
    assert ("OLD-PERP", "perp") not in got
    assert all(p.venue == "bitget" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_bitget_translator_round_trip():
    assert to_canonical_spot("BTCUSDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTCUSDT"
    assert to_canonical_perp("BTCUSDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTCUSDT"


def test_bitget_registers_in_default_registry():
    register_bitget_symbols()
    reg = default_registry()
    assert reg.canonical("bitget", "BTCUSDT") == "BTC/USDT"
    assert reg.canonical("bitget-perp", "BTCUSDT") == "BTC-PERP"
