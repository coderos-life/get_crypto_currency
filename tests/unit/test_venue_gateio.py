import json
import pathlib

import httpx
import respx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.gateio import (
    GateioDiscoverer,
    from_canonical_perp,
    from_canonical_spot,
    register_gateio_symbols,
    to_canonical_perp,
    to_canonical_spot,
)

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))


def _fix(name):
    return json.loads((FIX / name).read_text())


@respx.mock
async def test_gateio_discovers_spot_and_perp():
    respx.get("https://api.gateio.ws/api/v4/spot/currency_pairs").mock(
        return_value=httpx.Response(200, json=_fix("gateio_spot.json"))
    )
    respx.get("https://api.gateio.ws/api/v4/futures/usdt/contracts").mock(
        return_value=httpx.Response(200, json=_fix("gateio_perp.json"))
    )
    async with httpx.AsyncClient() as c:
        pairs = await GateioDiscoverer().discover(c, CFG)
    got = {(p.symbol, p.kind) for p in pairs}
    assert got == {
        ("BTC/USDT", "spot"),
        ("ETH/USDT", "spot"),
        ("BTC-PERP", "perp"),
        ("ETH-PERP", "perp"),
    }
    # untradable spot dropped; delisting perp dropped
    assert ("OLD/USDT", "spot") not in got
    assert ("OLD-PERP", "perp") not in got
    assert all(p.venue == "gateio" for p in pairs)
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)


def test_gateio_translator_round_trip():
    assert to_canonical_spot("BTC_USDT") == "BTC/USDT"
    assert from_canonical_spot("BTC/USDT") == "BTC_USDT"
    assert to_canonical_perp("BTC_USDT") == "BTC-PERP"
    assert from_canonical_perp("BTC-PERP") == "BTC_USDT"


def test_gateio_registers_in_default_registry():
    register_gateio_symbols()
    reg = default_registry()
    assert reg.canonical("gateio", "BTC_USDT") == "BTC/USDT"
    assert reg.canonical("gateio-perp", "BTC_USDT") == "BTC-PERP"
