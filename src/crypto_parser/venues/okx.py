"""OKX spot + USDT-linear SWAP perp discovery + symbol translation.

Translator ported from ultra_trading_terminal ``uta_okx.symbols``.
OKX V5 uses dash-separated instrument IDs: ``BTC-USDT`` for spot and
``BTC-USDT-SWAP`` for perpetual. Discovery uses the exchange's structured
``baseCcy``/``quoteCcy``/``settleCcy``/``ctType`` fields (authoritative)
rather than re-parsing the instrument id.
"""

from __future__ import annotations

import httpx

from crypto_parser.instruments import default_registry
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_INSTRUMENTS_URL = "https://www.okx.com/api/v5/public/instruments"

# Known quote currencies for OKX spot markets.
_KNOWN_QUOTES = frozenset({"USDT", "USDC", "BTC", "ETH", "EUR", "BUSD", "FDUSD", "DAI", "OKB"})


# --- symbol translation (ported) -------------------------------------------


def to_canonical_spot(instid: str) -> str:
    """Convert OKX spot instId to canonical form.

    Args:
        instid: OKX native instrument ID, e.g. ``BTC-USDT``.

    Returns:
        Canonical form, e.g. ``BTC/USDT``. If no known quote is found or
        the instId has no ``-`` separator, returns the uppercased instId unchanged.

    Example::

        assert to_canonical_spot("BTC-USDT") == "BTC/USDT"
        assert to_canonical_spot("ETH-BTC") == "ETH/BTC"
    """
    s = instid.upper()
    if "-" not in s:
        return s
    # Split on last dash — handles hypothetical multi-segment bases
    last_dash = s.rfind("-")
    base = s[:last_dash]
    quote = s[last_dash + 1 :]
    if quote in _KNOWN_QUOTES:
        return f"{base}/{quote}"
    return s


def from_canonical_spot(canonical: str) -> str:
    """Convert canonical spot symbol to OKX native instId form.

    Args:
        canonical: Canonical spot symbol, e.g. ``BTC/USDT``.

    Returns:
        OKX native instId, e.g. ``BTC-USDT``.

    Example::

        assert from_canonical_spot("BTC/USDT") == "BTC-USDT"
    """
    return canonical.replace("/", "-")


def to_canonical_perp(instid: str) -> str:
    """Convert OKX SWAP instId to canonical perp form.

    Args:
        instid: OKX native SWAP instrument ID, e.g. ``BTC-USDT-SWAP``.

    Returns:
        Canonical perp form, e.g. ``BTC-PERP``.  If the instId does not end
        with ``-SWAP``, the base is still extracted by stripping the trailing
        ``-<QUOTE>-SWAP`` or ``-<QUOTE>`` suffix assuming the last two
        dash-segments are quote + type.  Unknown forms are uppercased and
        returned unchanged.

    Example::

        assert to_canonical_perp("BTC-USDT-SWAP") == "BTC-PERP"
        assert to_canonical_perp("ETH-USDT-SWAP") == "ETH-PERP"
    """
    s = instid.upper()
    # OKX perp form is always <BASE>-<QUOTE>-SWAP.  Strip -<QUOTE>-SWAP.
    if s.endswith("-SWAP"):
        s = s[:-5]  # remove "-SWAP"
    # Now s is <BASE>-<QUOTE>; strip the quote suffix.
    last_dash = s.rfind("-")
    if last_dash > 0:
        return f"{s[:last_dash]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    """Convert canonical perp symbol to OKX SWAP instId form.

    Assumes USDT as the quote currency (the vast majority of OKX SWAP pairs).

    Args:
        canonical: Canonical perp symbol, e.g. ``BTC-PERP``.

    Returns:
        OKX native SWAP instId, e.g. ``BTC-USDT-SWAP``.

    Example::

        assert from_canonical_perp("BTC-PERP") == "BTC-USDT-SWAP"
        assert from_canonical_perp("ETH-PERP") == "ETH-USDT-SWAP"
    """
    base = canonical.removesuffix("-PERP")
    return f"{base}-USDT-SWAP"


def register_okx_symbols() -> None:
    """Register OKX symbol translators in the default VenueRegistry.

    Registers two venues:
    - ``"okx"`` — spot translator (BTC-USDT ↔ BTC/USDT)
    - ``"okx-perp"`` — SWAP perpetual translator (BTC-USDT-SWAP ↔ BTC-PERP)

    Idempotent: calling multiple times overwrites with the same translators.

    Example::

        register_okx_symbols()
        from crypto_parser.instruments import default_registry
        reg = default_registry()
        assert reg.canonical("okx", "BTC-USDT") == "BTC/USDT"
        assert reg.canonical("okx-perp", "BTC-USDT-SWAP") == "BTC-PERP"
    """
    reg = default_registry()
    reg.register(
        "okx",
        to_canonical=to_canonical_spot,
        from_canonical=from_canonical_spot,
    )
    reg.register(
        "okx-perp",
        to_canonical=to_canonical_perp,
        from_canonical=from_canonical_perp,
    )


# --- discovery --------------------------------------------------------------


class OkxDiscoverer(VenueDiscoverer):
    """Discover OKX spot (config-quoted) + USDT-linear SWAP perpetual pairs."""

    venue = "okx"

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
        resp = await client.get(_INSTRUMENTS_URL, params={"instType": "SPOT"})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for inst in resp.json().get("data", []):
            try:
                if inst.get("state") != "live":
                    continue
                base, quote = inst.get("baseCcy"), inst.get("quoteCcy")
                if not base or quote not in config.spot_quotes:
                    continue
                out.append(
                    DiscoveredPair(
                        self.venue, f"{base}/{quote}", "spot", base, quote, inst["instId"]
                    )
                )
            except (KeyError, TypeError):
                continue
        return out

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_INSTRUMENTS_URL, params={"instType": "SWAP"})
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for inst in resp.json().get("data", []):
            try:
                if inst.get("state") != "live":
                    continue
                if inst.get("settleCcy") != "USDT" or inst.get("ctType") != "linear":
                    continue
                inst_id = inst["instId"]
                base = inst_id.split("-")[0]
                if not base:
                    continue
                out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp", base, None, inst_id))
            except (KeyError, TypeError):
                continue
        return out
