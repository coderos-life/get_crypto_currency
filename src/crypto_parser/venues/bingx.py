"""BingX spot + USDT-linear perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_bingx.symbols``.
BingX native symbols use a single dash (``BTC-USDT``) for both spot and swap,
so disambiguation is by registered venue key:
- ``"bingx"`` -> spot (BTC-USDT <-> BTC/USDT)
- ``"bingx-perp"`` -> linear perp (BTC-USDT <-> BTC-PERP)

Discovery re-parses the dash-separated symbol (BingX common/contracts endpoints
do not expose structured base/quote fields). Spot rows are nested under
``data.symbols``; perp rows under ``data``.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://open-api.bingx.com/openApi/spot/v1/common/symbols"
_PERP_URL = "https://open-api.bingx.com/openApi/swap/v2/quote/contracts"

_KNOWN_QUOTES: tuple[str, ...] = ("USDT", "USDC", "BTC", "ETH", "EUR")


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``BTC-USDT`` → ``BTC/USDT``.

    BingX always uses a single dash; collapse to canonical slash form.
    """
    s = symbol.upper()
    if "-" in s:
        base, _, quote = s.partition("-")
        if quote in _KNOWN_QUOTES:
            return f"{base}/{quote}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` → ``BTC-USDT``."""
    return canonical.replace("/", "-")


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


def register_bingx_symbols() -> None:
    """Register spot + perp translators in the default VenueRegistry."""
    reg = default_registry()
    reg.register(
        "bingx",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "bingx-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class BingxDiscoverer(VenueDiscoverer):
    """Discover BingX spot (config-quoted) + USDT-linear perpetual pairs."""

    venue = "bingx"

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
        for sym in resp.json().get("data", {}).get("symbols", []):
            try:
                if sym.get("status") != 1:
                    continue
                base, _, quote = sym["symbol"].partition("-")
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
                if sym.get("status") != 1:
                    continue
                symbol = sym["symbol"]
                if not symbol.endswith("-USDT"):
                    continue
                base = symbol.split("-")[0]
                if not base:
                    continue
                out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, symbol))
            except (KeyError, TypeError):
                continue
        return out
