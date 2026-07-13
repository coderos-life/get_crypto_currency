"""KuCoin spot + USDT-M perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_kucoin.symbols``.

Two distinct native conventions:

- SPOT: ``BTC-USDT`` (dash separated). Standard slash-form maps directly.
- FUTURES (USDT-M perp): ``XBTUSDTM`` (no separator, BTC->XBT rename,
  trailing ``M`` for perpetual mark).

Registered venue keys:
- ``"kucoin"``       -> spot translator (BTC-USDT <-> BTC/USDT)
- ``"kucoin-perp"``  -> futures translator (XBTUSDTM <-> BTC-PERP)

The BTC<->XBT rename is bidirectional and applies ONLY on the futures
endpoint. Spot still uses BTC.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.kucoin.com/api/v2/symbols"
_PERP_URL = "https://api-futures.kucoin.com/api/v1/contracts/active"

_SPOT_QUOTES: tuple[str, ...] = ("USDT", "USDC", "BTC", "ETH", "EUR")

# KuCoin futures bases that get a one-way rename. ``XBT`` <-> ``BTC``;
# everything else passes through unchanged. Add more if KuCoin extends
# the rename list.
_FUTURES_BASE_RENAMES: dict[str, str] = {"XBT": "BTC"}
_FUTURES_BASE_RENAMES_INV: dict[str, str] = {"BTC": "XBT"}


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``BTC-USDT`` -> ``BTC/USDT``."""
    s = symbol.upper()
    if "-" in s:
        base, _, quote = s.partition("-")
        if quote in _SPOT_QUOTES:
            return f"{base}/{quote}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` -> ``BTC-USDT``."""
    return canonical.replace("/", "-")


def to_canonical_perp(symbol: str) -> str:
    """``XBTUSDTM`` -> ``BTC-PERP``.

    Strips the trailing ``M`` (perpetual mark), the ``USDT`` quote, and
    applies the futures base rename (``XBT`` -> ``BTC``).
    """
    s = symbol.upper()
    if not s.endswith("USDTM"):
        return f"{s}-PERP"
    base = s[: -len("USDTM")]
    canonical_base = _FUTURES_BASE_RENAMES.get(base, base)
    return f"{canonical_base}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """``BTC-PERP`` -> ``XBTUSDTM`` (assumes USDT quote)."""
    base = canonical.removesuffix("-PERP")
    venue_base = _FUTURES_BASE_RENAMES_INV.get(base, base)
    return f"{venue_base}USDTM"


def register_kucoin_symbols() -> None:
    """Register spot + perp translators in the default VenueRegistry."""
    reg = default_registry()
    reg.register(
        "kucoin",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "kucoin-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class KucoinDiscoverer(VenueDiscoverer):
    """Discover KuCoin spot (USDT-quoted) + USDT-M perpetual pairs."""

    venue = "kucoin"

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
                if sym.get("enableTrading") is not True:
                    continue
                base, quote = sym.get("baseCurrency"), sym.get("quoteCurrency")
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
        for sym in resp.json().get("data", []):
            try:
                if sym.get("status") != "Open" or sym.get("isInverse") is not False:
                    continue
                if sym.get("quoteCurrency") != "USDT":
                    continue
                canonical = to_canonical_perp(sym["symbol"])
                base = canonical.removesuffix("-PERP")
                out.append(DiscoveredPair(self.venue, canonical, "perp", base, None, sym["symbol"]))
            except (KeyError, TypeError):
                continue
        return out
