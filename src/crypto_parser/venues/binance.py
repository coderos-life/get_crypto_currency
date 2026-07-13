"""Binance spot + USDT-M perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_binance.symbols``.
Native spot/perp form is concatenated (``BTCUSDT``); the canonical quote is
recovered from a known-quote suffix list. Discovery uses the exchange's
structured ``baseAsset``/``quoteAsset`` fields (authoritative) rather than
re-parsing the concatenated symbol.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.binance.com/api/v3/exchangeInfo"
_PERP_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"

_KNOWN_QUOTES = ("USDT", "USDC", "BTC", "ETH", "BUSD", "FDUSD", "DAI")


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC/USDT`` (unchanged if no known quote suffix)."""
    s = symbol.upper()
    for q in _KNOWN_QUOTES:
        if s.endswith(q) and len(s) > len(q):
            return f"{s[: -len(q)]}/{q}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` -> ``BTCUSDT``."""
    return canonical.replace("/", "")


def to_canonical_perp(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC-PERP``."""
    s = symbol.upper()
    for q in _KNOWN_QUOTES:
        if s.endswith(q):
            return f"{s[: -len(q)]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """``BTC-PERP`` -> ``BTCUSDT`` (assumes USDT quote)."""
    return f"{canonical.removesuffix('-PERP')}USDT"


def register_binance_symbols() -> None:
    """Register Binance spot + perp translators in the default registry."""
    reg = default_registry()
    reg.register("binance", to_canonical=to_canonical_spot, from_canonical=from_canonical_spot)
    reg.register("binance-perp", to_canonical=to_canonical_perp, from_canonical=from_canonical_perp)


# --- discovery --------------------------------------------------------------


class BinanceDiscoverer(VenueDiscoverer):
    """Discover Binance spot (USDT-quoted) + USDT-M perpetual pairs."""

    venue = "binance"

    async def discover(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        out: list[DiscoveredPair] = []
        if "spot" in config.kinds:
            out.extend(await self._spot(client, config))
        if "perp" in config.kinds:
            out.extend(await self._perp(client))
        return out

    async def _spot(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        resp = await client.get(_SPOT_URL)
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for sym in resp.json().get("symbols", []):
            try:
                if sym.get("status") != "TRADING":
                    continue
                if not sym.get("isSpotTradingAllowed", True):
                    continue
                base, quote = sym.get("baseAsset"), sym.get("quoteAsset")
                if not base or quote not in config.spot_quotes:
                    continue
                out.append(
                    DiscoveredPair(
                        self.venue, f"{base}/{quote}", "spot", base, quote, sym["symbol"]
                    )
                )
            except (KeyError, TypeError):
                continue
        return out

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_PERP_URL)
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for sym in resp.json().get("symbols", []):
            try:
                if sym.get("contractType") != "PERPETUAL" or sym.get("status") != "TRADING":
                    continue
                if sym.get("quoteAsset") != "USDT":
                    continue
                base = sym.get("baseAsset")
                if not base:
                    continue
                out.append(
                    DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, sym["symbol"])
                )
            except (KeyError, TypeError):
                continue
        return out
