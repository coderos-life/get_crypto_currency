"""Bybit spot + USDT-M linear perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_bybit.symbols``.
Native spot/perp form is concatenated (``BTCUSDT``); the canonical quote is
recovered from a known-quote suffix list. Discovery uses the exchange's
structured ``baseCoin``/``quoteCoin`` fields (authoritative) rather than
re-parsing the concatenated symbol.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_INSTRUMENTS_URL = "https://api.bybit.com/v5/market/instruments-info"

# Bybit-specific known quote currencies (superset of Binance's).
# Each entry is (uppercase_suffix, canonical_quote) — some quotes have
# mixed-case canonical forms (e.g. "USDe" on Bybit).
_KNOWN_QUOTES: tuple[tuple[str, str], ...] = (
    ("USDT", "USDT"),
    ("USDC", "USDC"),
    ("BTC", "BTC"),
    ("ETH", "ETH"),
    ("EUR", "EUR"),
    ("BUSD", "BUSD"),
    ("FDUSD", "FDUSD"),
    ("DAI", "DAI"),
    ("USDE", "USDe"),  # Bybit uses USDe (stablecoin) — stored uppercase for matching
)


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(symbol: str) -> str:
    """Convert Bybit spot symbol to canonical form.

    Args:
        symbol: Bybit native spot symbol, e.g. ``BTCUSDT``.

    Returns:
        Canonical form, e.g. ``BTC/USDT``. If no known quote matches,
        returns the symbol unchanged (uppercased).

    Example::

        assert to_canonical_spot("BTCUSDT") == "BTC/USDT"
        assert to_canonical_spot("ETHBTC") == "ETH/BTC"
        assert to_canonical_spot("BTCUSDE") == "BTC/USDe"
    """
    s = symbol.upper()
    for upper_q, canonical_q in _KNOWN_QUOTES:
        if s.endswith(upper_q) and len(s) > len(upper_q):
            return f"{s[: -len(upper_q)]}/{canonical_q}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """Convert canonical spot symbol to Bybit native form.

    Args:
        canonical: Canonical spot symbol, e.g. ``BTC/USDT``.

    Returns:
        Bybit native symbol, e.g. ``BTCUSDT``.

    Example::

        assert from_canonical_spot("BTC/USDT") == "BTCUSDT"
    """
    return canonical.replace("/", "")


def to_canonical_perp(symbol: str) -> str:
    """Convert Bybit linear (perpetual) symbol to canonical form.

    Args:
        symbol: Bybit native linear symbol, e.g. ``BTCUSDT``.

    Returns:
        Canonical perp form, e.g. ``BTC-PERP``.

    Example::

        assert to_canonical_perp("BTCUSDT") == "BTC-PERP"
    """
    s = symbol.upper()
    for upper_q, _canonical_q in _KNOWN_QUOTES:
        if s.endswith(upper_q) and len(s) > len(upper_q):
            return f"{s[: -len(upper_q)]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """Convert canonical perp symbol to Bybit native form (assumes USDT quote).

    Args:
        canonical: Canonical perp symbol, e.g. ``BTC-PERP``.

    Returns:
        Bybit native linear symbol, e.g. ``BTCUSDT``.

    Example::

        assert from_canonical_perp("BTC-PERP") == "BTCUSDT"
    """
    base = canonical.removesuffix("-PERP")
    return f"{base}USDT"


def register_bybit_symbols() -> None:
    """Register Bybit symbol translators in the default VenueRegistry.

    Registers two venues:
    - ``"bybit"`` — spot translator (BTCUSDT ↔ BTC/USDT)
    - ``"bybit-perp"`` — linear perpetual translator (BTCUSDT ↔ BTC-PERP)

    Idempotent: calling multiple times overwrites with the same translators.

    Example::

        register_bybit_symbols()
        from crypto_parser.instruments import default_registry
        reg = default_registry()
        assert reg.canonical("bybit", "BTCUSDT") == "BTC/USDT"
    """
    reg = default_registry()
    reg.register(
        "bybit",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "bybit-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class BybitDiscoverer(VenueDiscoverer):
    """Discover Bybit spot (config-quoted) + USDT linear perpetual pairs."""

    venue = "bybit"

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
        resp = await client.get(_INSTRUMENTS_URL, params={"category": "spot", "limit": 1000})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for row in resp.json()["result"]["list"]:
            try:
                if row["status"] != "Trading":
                    continue
                base, quote = row["baseCoin"], row["quoteCoin"]
                if quote not in config.spot_quotes:
                    continue
                out.append(
                    DiscoveredPair(
                        self.venue, f"{base}/{quote}", "spot", base, quote, row["symbol"]
                    )
                )
            except (KeyError, TypeError):
                continue
        return out

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_INSTRUMENTS_URL, params={"category": "linear", "limit": 1000})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for row in resp.json()["result"]["list"]:
            try:
                if row["status"] != "Trading" or row["contractType"] != "LinearPerpetual":
                    continue
                if row["quoteCoin"] != "USDT":
                    continue
                base = row["baseCoin"]
                out.append(
                    DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, row["symbol"])
                )
            except (KeyError, TypeError):
                continue
        return out
