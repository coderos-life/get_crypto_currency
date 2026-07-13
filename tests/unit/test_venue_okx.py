import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.okx import (
    OkxDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_okx_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_okx_discovers_spot_and_perp():
    respx.get("https://www.okx.com/api/v5/public/instruments", params={"instType": "SPOT"}).mock(
        return_value=httpx.Response(200, json=_fix("okx_spot.json"))
    )
    respx.get("https://www.okx.com/api/v5/public/instruments", params={"instType": "SWAP"}).mock(
        return_value=httpx.Response(200, json=_fix("okx_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await OkxDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # XYZ-USDT dropped (state=suspend); BTC-USD-SWAP dropped (inverse / non-USDT settle)
    assert ("XYZ/USDT", "spot") not in got
    assert ("BTC-PERP", "perp") in got and ("BTC-USD", "perp") not in got
    assert all(p.venue == "okx" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_okx_translator_round_trip():
    assert to_canonical_spot("BTC-USDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTC-USDT"
    assert to_canonical_perp("BTC-USDT-SWAP") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC-USDT-SWAP"


def test_okx_registers_in_default_registry():
    register_okx_symbols()
    reg = default_registry()
    assert reg.canonical("okx", "BTC-USDT") == "BTC/USDT"
    assert reg.canonical("okx-perp", "BTC-USDT-SWAP") == "BTC-PERP"
