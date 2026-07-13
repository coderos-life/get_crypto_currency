"""dYdX v4 perpetual discovery + symbol translation.

dYdX v4 is perp-only: USD-margined perpetuals identified as ``BTC-USD``,
``ETH-USD``, etc. The canonical perp form in this project is ``BTC-PERP``.
Registered under a single venue key ``"dydx"``.

Translator ported from ultra_trading_terminal ``uta_dydx.symbols``. Discovery
reads the indexer's ``perpetualMarkets`` payload, whose ``markets`` field is a
DICT keyed by ticker (not a list).
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_PERP_URL = "https://indexer.dydx.trade/v4/perpetualMarkets"


# --- symbol translation (ported) -------------------------------------------


def to_canonical_perp(symbol: str) -> str:
    """Convert dYdX native perp symbol to canonical form.

    Args:
        symbol: dYdX native, e.g. ``"BTC-USD"``.

    Returns:
        Canonical perp form, e.g. ``"BTC-PERP"``. If the input does not
        end in ``"-USD"``, returns ``"<input>-PERP"`` so unknown tickers
        still flow through as best-effort canonicals.

    Example::

        assert to_canonical_perp("BTC-USD") == "BTC-PERP"
        assert to_canonical_perp("eth-usd") == "ETH-PERP"
    """
    s = symbol.upper()
    if s.endswith("-USD"):
        return f"{s[: -len('-USD')]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """Convert canonical perp symbol to dYdX native form.

    Args:
        canonical: Canonical perp symbol, e.g. ``"BTC-PERP"``.

    Returns:
        dYdX native, e.g. ``"BTC-USD"``.

    Example::

        assert from_canonical_perp("BTC-PERP") == "BTC-USD"
    """
    base = canonical.removesuffix("-PERP")
    return f"{base}-USD"


def register_dydx_symbols() -> None:
    """Register dYdX symbol translators in the default VenueRegistry.

    Registers one venue key:

    - ``"dydx"`` — perp translator (BTC-USD ↔ BTC-PERP)

    Idempotent: calling multiple times overwrites with the same translators.

    Example::

        register_dydx_symbols()
        from crypto_parser.instruments import default_registry
        reg = default_registry()
        assert reg.canonical("dydx", "BTC-USD") == "BTC-PERP"
    """
    reg = default_registry()
    reg.register(
        "dydx",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class DydxDiscoverer(VenueDiscoverer):
    """Discover dYdX v4 perpetual pairs (perp-only; no spot)."""

    venue = "dydx"

    async def discover(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        if "perp" not in config.kinds:
            return []
        return await self._perp(client)

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_PERP_URL)
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        # markets is a DICT keyed by ticker, not a list; iterate the values.
        for mkt in resp.json().get("markets", {}).values():
            try:
                if mkt.get("status") != "ACTIVE":
                    continue
                ticker = mkt["ticker"]
                base = ticker.split("-")[0]
                if not base:
                    continue
                out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, ticker))
            except (KeyError, TypeError):
                continue
        return out
