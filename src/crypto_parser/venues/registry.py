"""Map venue id -> discoverer factory; build the enabled subset."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from crypto_parser.venues.base import VenueDiscoverer
from crypto_parser.venues.binance import BinanceDiscoverer
from crypto_parser.venues.bingx import BingxDiscoverer
from crypto_parser.venues.bitget import BitgetDiscoverer
from crypto_parser.venues.bybit import BybitDiscoverer
from crypto_parser.venues.dydx import DydxDiscoverer
from crypto_parser.venues.gateio import GateioDiscoverer
from crypto_parser.venues.htx import HtxDiscoverer
from crypto_parser.venues.hyperliquid import HyperliquidDiscoverer
from crypto_parser.venues.kucoin import KucoinDiscoverer
from crypto_parser.venues.okx import OkxDiscoverer

_FACTORIES: dict[str, Callable[[], VenueDiscoverer]] = {
    "binance": BinanceDiscoverer,
    "bybit": BybitDiscoverer,
    "okx": OkxDiscoverer,
    "bitget": BitgetDiscoverer,
    "gateio": GateioDiscoverer,
    "htx": HtxDiscoverer,
    "kucoin": KucoinDiscoverer,
    "bingx": BingxDiscoverer,
    "dydx": DydxDiscoverer,
    "hyperliquid": HyperliquidDiscoverer,
}
ALL_VENUES: tuple[str, ...] = tuple(_FACTORIES)


def build_discoverers(enabled: Sequence[str]) -> list[VenueDiscoverer]:
    """Instantiate discoverers for the enabled venues (unknown ids ignored)."""
    return [_FACTORIES[v]() for v in enabled if v in _FACTORIES]
