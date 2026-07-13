import pytest

from crypto_parser.core.errors import InvalidInstrumentError
from crypto_parser.instruments import (
    Instrument,
    InstrumentKind,
    VenueRegistry,
    default_registry,
)


def test_parse_spot():
    i = Instrument.parse("BTC/USDT")
    assert i.kind == InstrumentKind.SPOT
    assert i.base == "BTC" and i.quote == "USDT"
    assert i.canonical == "BTC/USDT"


def test_parse_perp():
    i = Instrument.parse("BTC-PERP")
    assert i.kind == InstrumentKind.PERP
    assert i.base == "BTC" and i.quote is None
    assert i.canonical == "BTC-PERP"


def test_parse_rejects_junk():
    with pytest.raises(InvalidInstrumentError):
        Instrument.parse("not a symbol")


def test_registry_round_trip():
    reg = VenueRegistry()
    reg.register(
        "x",
        to_canonical=lambda s: s[:-4] + "/" + s[-4:],
        from_canonical=lambda s: s.replace("/", ""),
    )
    assert reg.canonical("x", "BTCUSDT") == "BTC/USDT"
    assert reg.venue_form("x", "BTC/USDT") == "BTCUSDT"


def test_default_registry_singleton():
    assert default_registry() is default_registry()
