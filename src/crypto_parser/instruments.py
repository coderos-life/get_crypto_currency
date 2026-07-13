"""Canonical instrument model + per-venue translation registry.

Canonical forms:
- Spot: ``BTC/USDT`` (uppercase base and quote, slash separator)
- Perpetual: ``BTC-PERP`` (uppercase base, ``-PERP`` suffix)

Ported from ultra_trading_terminal ``uta_market_data.instruments``.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from crypto_parser.core.errors import InvalidInstrumentError


class InstrumentKind(StrEnum):
    """Supported instrument kinds."""

    SPOT = "spot"
    PERP = "perp"


_SPOT_RE = re.compile(r"^([A-Z0-9]{2,12})/([A-Z0-9]{2,12})$")
_PERP_RE = re.compile(r"^([A-Z0-9]{2,12})-PERP$")


@dataclass(frozen=True, slots=True)
class Instrument:
    """Canonical platform-side instrument identifier.

    Spot: ``BTC/USDT``. Perpetual: ``BTC-PERP``. Always uppercase.
    Construct via :meth:`parse`.

    Example::

        spot = Instrument.parse("BTC/USDT")
        assert spot.base == "BTC" and spot.quote == "USDT"
        perp = Instrument.parse("BTC-PERP")
        assert perp.kind == InstrumentKind.PERP and perp.quote is None
    """

    kind: InstrumentKind
    base: str
    quote: str | None
    """Quote currency. ``None`` for perpetuals (perp quote is implicit USDT)."""

    @classmethod
    def parse(cls, s: str) -> Instrument:
        """Parse a canonical instrument string.

        :raises InvalidInstrumentError: If ``s`` is not a recognized form.
        """
        if m := _SPOT_RE.match(s):
            return cls(kind=InstrumentKind.SPOT, base=m.group(1), quote=m.group(2))
        if m := _PERP_RE.match(s):
            return cls(kind=InstrumentKind.PERP, base=m.group(1), quote=None)
        raise InvalidInstrumentError(f"unknown instrument form: {s!r}")

    @property
    def canonical(self) -> str:
        """Reconstruct the canonical string form (e.g. ``BTC/USDT`` or ``BTC-PERP``)."""
        if self.kind == InstrumentKind.SPOT:
            return f"{self.base}/{self.quote}"
        return f"{self.base}-PERP"


_Translator = Callable[[str], str]


@dataclass
class _VenueEntry:
    to_canonical: _Translator
    from_canonical: _Translator


class VenueRegistry:
    """Per-venue translators between native venue symbols and canonical form.

    Example::

        reg = VenueRegistry()
        reg.register("binance",
                     to_canonical=lambda s: s[:-4] + "/" + s[-4:],
                     from_canonical=lambda s: s.replace("/", ""))
        assert reg.canonical("binance", "BTCUSDT") == "BTC/USDT"
        assert reg.venue_form("binance", "BTC/USDT") == "BTCUSDT"
    """

    def __init__(self) -> None:
        self._entries: dict[str, _VenueEntry] = {}

    def register(
        self,
        venue: str,
        *,
        to_canonical: _Translator,
        from_canonical: _Translator,
    ) -> None:
        """Register translators for a venue."""
        self._entries[venue] = _VenueEntry(
            to_canonical=to_canonical, from_canonical=from_canonical
        )

    def canonical(self, venue: str, venue_symbol: str) -> str:
        """Translate a venue symbol to canonical form.

        :raises KeyError: If the venue is not registered.
        """
        return self._entries[venue].to_canonical(venue_symbol)

    def venue_form(self, venue: str, canonical: str) -> str:
        """Translate a canonical symbol to venue-native form.

        :raises KeyError: If the venue is not registered.
        """
        return self._entries[venue].from_canonical(canonical)


_default_registry = VenueRegistry()


def default_registry() -> VenueRegistry:
    """Return the process-wide :class:`VenueRegistry` singleton."""
    return _default_registry
