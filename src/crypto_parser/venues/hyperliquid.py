"""Hyperliquid perp discovery + symbol translation.

Hyperliquid is perp-only; all instruments are identified by a bare coin string
(e.g. ``"BTC"``) on the wire. The canonical form appends a ``-PERP`` suffix.
Discovery uses a single POST to the ``info`` endpoint (``type: "meta"``) whose
``universe`` lists the tradable coins.

Translator ported from ultra_trading_terminal ``uta_hyperliquid.symbols``.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_PERP_URL = "https://api.hyperliquid.xyz/info"


# --- symbol translation (ported) -------------------------------------------


def to_canonical_perp(coin: str) -> str:
    """Convert a Hyperliquid coin identifier to canonical perp form.

    Args:
        coin: Bare Hyperliquid coin string, e.g. ``"BTC"`` or ``"eth"``.

    Returns:
        Canonical perpetual symbol, e.g. ``"BTC-PERP"``.

    Example::

        assert to_canonical_perp("BTC") == "BTC-PERP"
        assert to_canonical_perp("eth") == "ETH-PERP"
    """
    return f"{coin.upper()}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """Convert a canonical perp symbol back to a Hyperliquid coin identifier.

    Args:
        canonical: Canonical perpetual symbol, e.g. ``"BTC-PERP"``.

    Returns:
        Bare Hyperliquid coin string, e.g. ``"BTC"``.

    Example::

        assert from_canonical_perp("BTC-PERP") == "BTC"
        assert from_canonical_perp("ETH-PERP") == "ETH"
    """
    return canonical.removesuffix("-PERP")


def register_hyperliquid_symbols() -> None:
    """Register the Hyperliquid perp translator in the default registry."""
    reg = default_registry()
    reg.register("hyperliquid", to_canonical=to_canonical_perp, from_canonical=from_canonical_perp)


# --- discovery --------------------------------------------------------------


class HyperliquidDiscoverer(VenueDiscoverer):
    """Discover Hyperliquid perpetual pairs (perp-only venue)."""

    venue = "hyperliquid"

    async def discover(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        if "perp" not in config.kinds:
            return []
        return await self._perp(client)

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.post(_PERP_URL, json={"type": "meta"})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for entry in resp.json().get("universe", []):
            try:
                if entry.get("isDelisted") is True:
                    continue
                name = entry.get("name")
                if not name:
                    continue
                base = name.upper()
                out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, name))
            except (KeyError, TypeError):
                continue
        return out
