"""Gate.io spot + USDT-M perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_gateio.symbols``.
Native spot/perp form is underscore separated (``BTC_USDT``). Discovery uses the
exchange's structured ``base``/``quote`` fields for spot and the perp contract
``name`` field. Both Gate.io endpoints return top-level JSON arrays (not wrapped
in a ``data`` key).
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.gateio.ws/api/v4/spot/currency_pairs"
_PERP_URL = "https://api.gateio.ws/api/v4/futures/usdt/contracts"

_KNOWN_QUOTES: tuple[str, ...] = ("USDT", "USDC", "BTC", "ETH", "EUR")


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """``BTC_USDT`` → ``BTC/USDT``."""
    s = symbol.upper()
    if "_" in s:
        base, _, quote = s.partition("_")
        if quote in _KNOWN_QUOTES:
            return f"{base}/{quote}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """``BTC/USDT`` → ``BTC_USDT``."""
    return canonical.replace("/", "_")


def to_canonical_perp(symbol: str) -> str:
    """``BTC_USDT`` → ``BTC-PERP``."""
    s = symbol.upper()
    if "_" in s:
        base, _, quote = s.partition("_")
        if quote in _KNOWN_QUOTES:
            return f"{base}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """``BTC-PERP`` → ``BTC_USDT`` (assumes USDT quote)."""
    base = canonical.removesuffix("-PERP")
    return f"{base}_USDT"


def register_gateio_symbols() -> None:
    """Register spot + perp translators in the default VenueRegistry."""
    reg = default_registry()
    reg.register(
        "gateio",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "gateio-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class GateioDiscoverer(VenueDiscoverer):
    """Discover Gate.io spot (config-quoted) + USDT-M perpetual pairs."""

    venue = "gateio"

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
        for sym in resp.json():
            try:
                if sym.get("trade_status") != "tradable":
                    continue
                base, quote = sym.get("base"), sym.get("quote")
                if not base or quote not in config.spot_quotes:
                    continue
                out.append(
                    DiscoveredPair(self.venue, f"{base}/{quote}", "spot", base, quote, sym["id"])
                )
            except (KeyError, TypeError):
                continue
        return out

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_PERP_URL)
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for sym in resp.json():
            try:
                if sym.get("in_delisting") is not False:
                    continue
                name = sym.get("name")
                if not name:
                    continue
                base = name.split("_")[0]
                out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, name))
            except (KeyError, TypeError):
                continue
        return out
