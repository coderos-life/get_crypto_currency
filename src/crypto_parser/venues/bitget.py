"""Bitget spot + USDT-M perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_bitget.symbols``.

Bitget V2 native symbols:
- Spot: ``BTCUSDT`` (concatenated, like Binance / Bybit).
- USDT-M perpetual: ``BTCUSDT`` on the V2 ``/api/v2/mix/`` endpoint
  (the legacy V1 used a ``BTCUSDT_UMCBL`` suffix; V2 dropped it).

So same as Bybit -- disambiguation is by registered venue key:
- ``"bitget"`` -> spot (BTCUSDT <-> BTC/USDT)
- ``"bitget-perp"`` -> linear perp (BTCUSDT <-> BTC-PERP)

Discovery uses the exchange's structured ``baseCoin``/``quoteCoin`` fields
(authoritative) rather than re-parsing the concatenated symbol.

Reference: https://www.bitget.com/api-doc/spot/intro;
https://www.bitget.com/api-doc/contract/intro
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.bitget.com/api/v2/spot/public/symbols"
_PERP_URL = "https://api.bitget.com/api/v2/mix/market/contracts"

_KNOWN_QUOTES: tuple[tuple[str, str], ...] = (
    ("USDT", "USDT"),
    ("USDC", "USDC"),
    ("BTC", "BTC"),
    ("ETH", "ETH"),
    ("EUR", "EUR"),
)


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC/USDT``."""
    s = symbol.upper()
    for upper_q, canonical_q in _KNOWN_QUOTES:
        if s.endswith(upper_q) and len(s) > len(upper_q):
            return f"{s[: -len(upper_q)]}/{canonical_q}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` -> ``BTCUSDT``."""
    return canonical.replace("/", "")


def to_canonical_perp(symbol: str) -> str:
    """``BTCUSDT`` -> ``BTC-PERP`` (V2 USDT-M perpetual)."""
    s = symbol.upper()
    for upper_q, _canonical_q in _KNOWN_QUOTES:
        if s.endswith(upper_q) and len(s) > len(upper_q):
            return f"{s[: -len(upper_q)]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """``BTC-PERP`` -> ``BTCUSDT`` (assumes USDT quote)."""
    base = canonical.removesuffix("-PERP")
    return f"{base}USDT"


def register_bitget_symbols() -> None:
    """Register spot + perp translators in the default VenueRegistry."""
    reg = default_registry()
    reg.register(
        "bitget",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "bitget-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class BitgetDiscoverer(VenueDiscoverer):
    """Discover Bitget spot (USDT-quoted) + USDT-M perpetual pairs."""

    venue = "bitget"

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
        for sym in resp.json().get("data", []):
            try:
                if sym.get("status") != "online":
                    continue
                base, quote = sym.get("baseCoin"), sym.get("quoteCoin")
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
        resp = await client.get(_PERP_URL, params={"productType": "usdt-futures"})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for sym in resp.json().get("data", []):
            try:
                if sym.get("symbolStatus") != "normal":
                    continue
                base = sym.get("baseCoin")
                if not base:
                    continue
                out.append(
                    DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, sym["symbol"])
                )
            except (KeyError, TypeError):
                continue
        return out
