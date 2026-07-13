import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.hyperliquid import (
    HyperliquidDiscoverer,
    from_canonical_perp,
    register_hyperliquid_symbols,
    to_canonical_perp,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_hyperliquid_discovers_perp():
    respx.post("https://api.hyperliquid.xyz/info").mock(
        return_value=httpx.Response(200, json=_fix("hyperliquid_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await HyperliquidDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {("BTC-PERP", "perp"), ("ETH-PERP", "perp")}
    # delisted OLD excluded
    assert ("OLD-PERP", "perp") not in got
    assert all(p.venue == "hyperliquid" for p in pairs)
    assert all(p.kind == "perp" and p.quote is None for p in pairs)


def test_hyperliquid_translator_round_trip():
    assert to_canonical_perp("BTC") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC"


def test_hyperliquid_registers_in_default_registry():
    register_hyperliquid_symbols()
    reg = default_registry()
    assert reg.canonical("hyperliquid", "BTC") == "BTC-PERP"
