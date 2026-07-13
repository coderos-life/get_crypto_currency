import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.htx import (
    HtxDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_htx_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_htx_discovers_spot_and_perp():
    respx.get("https://api.huobi.pro/v1/common/symbols").mock(
        return_value=httpx.Response(200, json=_fix("htx_spot.json"))
    )
    respx.get("https://api.hbdm.com/linear-swap-api/v1/swap_contract_info").mock(
        return_value=httpx.Response(200, json=_fix("htx_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await HtxDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # offline spot dropped; the this_week dated future dropped
    assert ("OLD/USDT", "spot") not in got
    assert all(p.venue == "htx" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_htx_translator_round_trip():
    assert to_canonical_spot("btcusdt") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "btcusdt"
    assert to_canonical_perp("BTC-USDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC-USDT"


def test_htx_registers_in_default_registry():
    register_htx_symbols()
    reg = default_registry()
    assert reg.canonical("htx", "btcusdt") == "BTC/USDT"
    assert reg.canonical("htx-perp", "BTC-USDT") == "BTC-PERP"
