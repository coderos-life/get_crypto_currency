"""HTX (Huobi) spot + USDT-M linear-swap discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_htx.symbols``.

Native:
- Spot: ``btcusdt`` (lowercase, concatenated).
- Linear swap (USDT-M perpetual): ``BTC-USDT`` (uppercase, dash).

The spot discovery endpoint exposes structured ``base-currency`` /
``quote-currency`` fields (authoritative) rather than re-parsing the
concatenated symbol.

Registered venue keys:
- ``"htx"``       → spot translator (btcusdt ↔ BTC/USDT)
- ``"htx-perp"``  → linear swap translator (BTC-USDT ↔ BTC-PERP)
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.huobi.pro/v1/common/symbols"
_PERP_URL = "https://api.hbdm.com/linear-swap-api/v1/swap_contract_info"

_KNOWN_QUOTES: tuple[str, ...] = ("USDT", "USDC", "BTC", "ETH", "EUR")


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``btcusdt`` → ``BTC/USDT``.

    HTX spot is lowercase; uppercase, then split on the first known quote
    suffix.
    """
    s = symbol.upper()
    for quote in _KNOWN_QUOTES:
        if s.endswith(quote) and len(s) > len(quote):
            return f"{s[: -len(quote)]}/{quote}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` → ``btcusdt`` (lowercase concatenation)."""
    return canonical.replace("/", "").lower()


def to_canonical_perp(symbol: str) -> str:
    """``BTC-USDT`` → ``BTC-PERP``."""
    s = symbol.upper()
    if "-" in s:
        base, _, quote = s.partition("-")
        if quote in _KNOWN_QUOTES:
            return f"{base}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """``BTC-PERP`` → ``BTC-USDT`` (assumes USDT quote)."""
    base = canonical.removesuffix("-PERP")
    return f"{base}-USDT"


def register_htx_symbols() -> None:
    """Register spot + perp translators in the default VenueRegistry."""
    reg = default_registry()
    reg.register(
        "htx",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "htx-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class HtxDiscoverer(VenueDiscoverer):
    """Discover HTX spot (config-quoted) + USDT-M linear-swap perpetual pairs."""

    venue = "htx"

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
        for sym in resp.json()["data"]:
            try:
                if sym["state"] != "online":
                    continue
                if (quote := sym["quote-currency"].upper()) not in config.spot_quotes:
                    continue
                base = sym["base-currency"].upper()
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
        for sym in resp.json()["data"]:
            try:
                if sym["contract_status"] != 1:
                    continue
                contract_code = sym["contract_code"]
                if not contract_code.endswith("-USDT"):
                    continue
                if sym["contract_type"] != "swap":
                    continue
                base = contract_code.split("-")[0]
                out.append(
                    DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, contract_code)
                )
            except (KeyError, TypeError):
                continue
        return out
