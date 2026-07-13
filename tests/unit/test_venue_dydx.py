import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.dydx import (
    DydxDiscoverer,
    from_canonical_perp,
    register_dydx_symbols,
    to_canonical_perp,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_dydx_discovers_perp():
    respx.get("https://indexer.dydx.trade/v4/perpetualMarkets").mock(
        return_value=httpx.Response(200, json=_fix("dydx_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await DydxDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {("BTC-PERP", "perp"), ("ETH-PERP", "perp")}
    # OLD-USD dropped (status FINAL_SETTLEMENT, not ACTIVE)
    assert ("OLD-PERP", "perp") not in got
    assert all(p.venue == "dydx" for p in pairs)
    assert all(p.kind == "perp" and p.quote is None for p in pairs)


def test_dydx_translator_round_trip():
    assert to_canonical_perp("BTC-USD") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC-USD"


def test_dydx_registers_in_default_registry():
    register_dydx_symbols()
    reg = default_registry()
    assert reg.canonical("dydx", "BTC-USD") == "BTC-PERP"
