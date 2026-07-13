# Crypto Pair Parser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A self-contained Python/FastAPI service that discovers spot + perpetual trading pairs from 10 crypto exchanges, normalizes them to a canonical form (`BTC/USDT`, `BTC-PERP`), and serves the list over a REST API.

**Architecture:** A background asyncio loop fans out to each venue's public REST endpoint (best-effort, concurrent), normalizes results to canonical `Instrument` strings, and stores them in an in-memory snapshot. FastAPI reads the snapshot only — no external calls on the request path. No Redis, no DB, no auth, no streaming.

**Tech Stack:** Python 3.12, FastAPI, httpx (async), pydantic v2, pydantic-settings, uvicorn; uv for env/deps; pytest, ruff, pyright.

**Spec:** `docs/superpowers/specs/2026-07-13-crypto-pair-parser-design.md`

**Source (for ports):** `/Users/dmitriy/VSProjects/ultra_trading_terminal/backend`

---

## Locked interfaces (used across all tasks — keep names exact)

```python
# crypto_parser/instruments.py
class InstrumentKind(StrEnum): SPOT = "spot"; PERP = "perp"
class Instrument:  # frozen dataclass; .parse(s), .canonical, .base, .quote, .kind
class VenueRegistry:  # .register(venue, *, to_canonical, from_canonical), .canonical(...), .venue_form(...)
def default_registry() -> VenueRegistry

# crypto_parser/venues/base.py
@dataclass(frozen=True, slots=True)
class DiscoveredPair:
    venue: str          # exchange id, e.g. "binance" (never suffixed)
    symbol: str         # canonical "BTC/USDT" | "BTC-PERP"
    kind: str           # InstrumentKind value: "spot" | "perp"
    base: str
    quote: str | None   # None for perp
    venue_symbol: str   # native, e.g. "BTCUSDT"

@dataclass(frozen=True, slots=True)
class DiscoveryConfig:
    spot_quotes: frozenset[str]   # e.g. {"USDT"}
    kinds: frozenset[str]         # subset of {"spot","perp"}

class VenueDiscoverer(ABC):
    venue: str
    @abstractmethod
    async def discover(self, client: httpx.AsyncClient, config: DiscoveryConfig) -> list[DiscoveredPair]: ...

# crypto_parser/cache.py
@dataclass(frozen=True, slots=True)
class VenueStatus:
    state: str          # "ok" | "error"
    count: int
    last_updated: datetime | None
    error: str | None

@dataclass(frozen=True, slots=True)
class Snapshot:
    pairs: tuple[DiscoveredPair, ...]
    per_venue: dict[str, VenueStatus]
    generated_at: datetime

class PairCache:  # .get(), .set(snap), async .refresh(), .start(ttl), async .stop()
```

---

## Phase 0 — Project scaffold

### Task 0.1: Create project metadata + directory skeleton

**Files:**
- Create: `pyproject.toml`
- Create: `src/crypto_parser/__init__.py`
- Create: `tests/__init__.py`
- Create: `.env.example`

- [ ] **Step 1: Write `pyproject.toml`**

```toml
[project]
name = "crypto-parser"
version = "0.1.0"
description = "Discover + normalize spot/perp trading pairs across 10 exchanges, served over REST."
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "httpx>=0.27",
    "pydantic>=2.9",
    "pydantic-settings>=2.5",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "respx>=0.21",
    "ruff>=0.7",
    "pyright>=1.1.380",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/crypto_parser"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "S", "ASYNC"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]  # asserts allowed in tests

[tool.pyright]
include = ["src", "tests"]
pythonVersion = "3.12"
typeCheckingMode = "standard"
```

- [ ] **Step 2: Create package + test init files**

```python
# src/crypto_parser/__init__.py
"""Crypto pair parser: discover + normalize + serve trading pairs."""
```
```python
# tests/__init__.py
```

- [ ] **Step 3: Write `.env.example`**

```dotenv
# Enabled venues (comma-separated). Default: all 10.
ENABLED_VENUES=binance,bybit,okx,bitget,gateio,htx,kucoin,bingx,dydx,hyperliquid
# Which instrument kinds to discover.
INSTRUMENT_KINDS=spot,perp
# Quote whitelist for spot pairs.
SPOT_QUOTES=USDT
# Refresh interval (seconds).
CACHE_TTL_SECONDS=900
# HTTP timeouts (seconds).
HTTP_TIMEOUT_SECONDS=15
HTTP_CONNECT_TIMEOUT_SECONDS=10
# Enable POST /v1/refresh.
ALLOW_MANUAL_REFRESH=false
LOG_LEVEL=INFO
```

- [ ] **Step 4: Create the environment and install**

Run: `uv venv && uv pip install -e ".[dev]"`
Expected: resolves and installs FastAPI, httpx, pytest, etc.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/crypto_parser/__init__.py tests/__init__.py .env.example
git commit -m "chore: scaffold crypto-parser project (pyproject, env, package skeleton)"
```

---

### Task 0.2: Settings module

**Files:**
- Create: `src/crypto_parser/settings.py`
- Test: `tests/unit/test_settings.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_settings.py
from crypto_parser.settings import Settings

def test_defaults_parse_lists():
    s = Settings()
    assert "binance" in s.enabled_venues_list
    assert s.spot_quotes_set == frozenset({"USDT"})
    assert "spot" in s.kinds_set and "perp" in s.kinds_set
    assert s.cache_ttl_seconds == 900

def test_env_override(monkeypatch):
    monkeypatch.setenv("ENABLED_VENUES", "binance, bybit")
    monkeypatch.setenv("SPOT_QUOTES", "USDT,USDC")
    s = Settings()
    assert s.enabled_venues_list == ["binance", "bybit"]
    assert s.spot_quotes_set == frozenset({"USDT", "USDC"})
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/test_settings.py -v`
Expected: FAIL (ModuleNotFoundError: crypto_parser.settings)

- [ ] **Step 3: Implement `settings.py`**

```python
"""Runtime configuration via environment / .env (pydantic-settings)."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process configuration. Read once at startup.

    Example::
        s = Settings()
        assert "binance" in s.enabled_venues_list
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    enabled_venues: str = Field(
        default="binance,bybit,okx,bitget,gateio,htx,kucoin,bingx,dydx,hyperliquid",
        alias="ENABLED_VENUES",
    )
    instrument_kinds: str = Field(default="spot,perp", alias="INSTRUMENT_KINDS")
    spot_quotes: str = Field(default="USDT", alias="SPOT_QUOTES")
    cache_ttl_seconds: int = Field(default=900, alias="CACHE_TTL_SECONDS")
    http_timeout_seconds: float = Field(default=15.0, alias="HTTP_TIMEOUT_SECONDS")
    http_connect_timeout_seconds: float = Field(default=10.0, alias="HTTP_CONNECT_TIMEOUT_SECONDS")
    allow_manual_refresh: bool = Field(default=False, alias="ALLOW_MANUAL_REFRESH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def enabled_venues_list(self) -> list[str]:
        return [v.strip().lower() for v in self.enabled_venues.split(",") if v.strip()]

    @property
    def kinds_set(self) -> frozenset[str]:
        return frozenset(k.strip().lower() for k in self.instrument_kinds.split(",") if k.strip())

    @property
    def spot_quotes_set(self) -> frozenset[str]:
        return frozenset(q.strip().upper() for q in self.spot_quotes.split(",") if q.strip())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/unit/test_settings.py -v`
Expected: PASS (both tests)

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/settings.py tests/unit/test_settings.py
git commit -m "feat(settings): env-driven configuration"
```

---

## Phase 1 — Core canonical model (ported)

### Task 1.1: Core errors

**Files:**
- Create: `src/crypto_parser/core/__init__.py`
- Create: `src/crypto_parser/core/errors.py`
- Test: `tests/unit/test_errors.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_errors.py
from crypto_parser.core.errors import DomainError, InvalidInstrumentError

def test_hierarchy():
    assert issubclass(InvalidInstrumentError, DomainError)
    assert issubclass(DomainError, Exception)
```

- [ ] **Step 2: Run test → FAIL** (`uv run pytest tests/unit/test_errors.py -v`)

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/core/__init__.py
"""Core primitives (errors, logging)."""
from crypto_parser.core.errors import DomainError, InvalidInstrumentError

__all__ = ["DomainError", "InvalidInstrumentError"]
```
```python
# src/crypto_parser/core/errors.py
"""Domain error hierarchy."""
from __future__ import annotations


class DomainError(Exception):
    """Base class for all domain-level errors."""


class InvalidInstrumentError(DomainError):
    """Raised when a string is not a recognized canonical instrument form."""
```

- [ ] **Step 4: Run test → PASS**

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/core tests/unit/test_errors.py
git commit -m "feat(core): domain error hierarchy"
```

---

### Task 1.2: Canonical `Instrument` + `VenueRegistry` (port)

Port from `/Users/dmitriy/VSProjects/ultra_trading_terminal/backend/packages/market_data/src/uta_market_data/instruments.py`, changing the import `from uta_core import DomainError` → `from crypto_parser.core.errors import InvalidInstrumentError` (define `InvalidInstrumentError` locally rather than re-deriving).

**Files:**
- Create: `src/crypto_parser/instruments.py`
- Test: `tests/unit/test_instruments.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_instruments.py
import pytest
from crypto_parser.core.errors import InvalidInstrumentError
from crypto_parser.instruments import (
    Instrument, InstrumentKind, VenueRegistry, default_registry,
)

def test_parse_spot():
    i = Instrument.parse("BTC/USDT")
    assert i.kind == InstrumentKind.SPOT
    assert i.base == "BTC" and i.quote == "USDT"
    assert i.canonical == "BTC/USDT"

def test_parse_perp():
    i = Instrument.parse("BTC-PERP")
    assert i.kind == InstrumentKind.PERP
    assert i.base == "BTC" and i.quote is None
    assert i.canonical == "BTC-PERP"

def test_parse_rejects_junk():
    with pytest.raises(InvalidInstrumentError):
        Instrument.parse("not a symbol")

def test_registry_round_trip():
    reg = VenueRegistry()
    reg.register("x", to_canonical=lambda s: s[:-4] + "/" + s[-4:],
                 from_canonical=lambda s: s.replace("/", ""))
    assert reg.canonical("x", "BTCUSDT") == "BTC/USDT"
    assert reg.venue_form("x", "BTC/USDT") == "BTCUSDT"

def test_default_registry_singleton():
    assert default_registry() is default_registry()
```

- [ ] **Step 2: Run test → FAIL** (`uv run pytest tests/unit/test_instruments.py -v`)

- [ ] **Step 3: Implement** — copy the source file body verbatim EXCEPT the import line. Full content:

```python
"""Canonical instrument model + per-venue translation registry.

Spot: ``BTC/USDT``. Perpetual: ``BTC-PERP``. Always uppercase.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from crypto_parser.core.errors import InvalidInstrumentError


class InstrumentKind(StrEnum):
    SPOT = "spot"
    PERP = "perp"


_SPOT_RE = re.compile(r"^([A-Z0-9]{2,12})/([A-Z0-9]{2,12})$")
_PERP_RE = re.compile(r"^([A-Z0-9]{2,12})-PERP$")


@dataclass(frozen=True, slots=True)
class Instrument:
    kind: InstrumentKind
    base: str
    quote: str | None

    @classmethod
    def parse(cls, s: str) -> Instrument:
        if m := _SPOT_RE.match(s):
            return cls(kind=InstrumentKind.SPOT, base=m.group(1), quote=m.group(2))
        if m := _PERP_RE.match(s):
            return cls(kind=InstrumentKind.PERP, base=m.group(1), quote=None)
        raise InvalidInstrumentError(f"unknown instrument form: {s!r}")

    @property
    def canonical(self) -> str:
        if self.kind == InstrumentKind.SPOT:
            return f"{self.base}/{self.quote}"
        return f"{self.base}-PERP"


_Translator = Callable[[str], str]


@dataclass
class _VenueEntry:
    to_canonical: _Translator
    from_canonical: _Translator


class VenueRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, _VenueEntry] = {}

    def register(self, venue: str, *, to_canonical: _Translator, from_canonical: _Translator) -> None:
        self._entries[venue] = _VenueEntry(to_canonical=to_canonical, from_canonical=from_canonical)

    def canonical(self, venue: str, venue_symbol: str) -> str:
        return self._entries[venue].to_canonical(venue_symbol)

    def venue_form(self, venue: str, canonical: str) -> str:
        return self._entries[venue].from_canonical(canonical)


_default_registry = VenueRegistry()


def default_registry() -> VenueRegistry:
    return _default_registry
```

- [ ] **Step 4: Run test → PASS**

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/instruments.py tests/unit/test_instruments.py
git commit -m "feat(instruments): canonical Instrument model + VenueRegistry (port)"
```

---

## Phase 2 — Discovery framework

### Task 2.1: `DiscoveredPair`, `DiscoveryConfig`, `VenueDiscoverer` base

**Files:**
- Create: `src/crypto_parser/venues/__init__.py`
- Create: `src/crypto_parser/venues/base.py`
- Test: `tests/unit/test_venue_base.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_venue_base.py
import httpx
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

def test_discovered_pair_is_frozen():
    p = DiscoveredPair(venue="binance", symbol="BTC/USDT", kind="spot",
                       base="BTC", quote="USDT", venue_symbol="BTCUSDT")
    assert p.symbol == "BTC/USDT"

async def test_discoverer_contract():
    class Fake(VenueDiscoverer):
        venue = "fake"
        async def discover(self, client, config):
            return [DiscoveredPair("fake", "BTC-PERP", "perp", "BTC", None, "BTC")]
    cfg = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"perp"}))
    async with httpx.AsyncClient() as c:
        out = await Fake().discover(c, cfg)
    assert out[0].kind == "perp"
```

- [ ] **Step 2: Run test → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/venues/__init__.py
"""Per-venue symbol translators + REST pair discoverers."""
```
```python
# src/crypto_parser/venues/base.py
"""Shared discovery types + the VenueDiscoverer abstract base."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx


@dataclass(frozen=True, slots=True)
class DiscoveredPair:
    """One tradable pair, normalized. ``venue`` is the bare exchange id."""
    venue: str
    symbol: str          # canonical: "BTC/USDT" | "BTC-PERP"
    kind: str            # "spot" | "perp"
    base: str
    quote: str | None    # None for perp
    venue_symbol: str    # native, e.g. "BTCUSDT"


@dataclass(frozen=True, slots=True)
class DiscoveryConfig:
    """Filters applied during discovery."""
    spot_quotes: frozenset[str]
    kinds: frozenset[str]


class VenueDiscoverer(ABC):
    """Fetches + normalizes one venue's spot/perp instruments."""
    venue: str

    @abstractmethod
    async def discover(
        self, client: httpx.AsyncClient, config: DiscoveryConfig
    ) -> list[DiscoveredPair]:
        """Return this venue's pairs matching ``config``. Raises on fetch error."""
        raise NotImplementedError
```

- [ ] **Step 4: Run test → PASS** (`uv run pytest tests/unit/test_venue_base.py -v`)

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/venues/__init__.py src/crypto_parser/venues/base.py tests/unit/test_venue_base.py
git commit -m "feat(venues): DiscoveredPair + DiscoveryConfig + VenueDiscoverer base"
```

---

### Task 2.2: Cache (`Snapshot`, `VenueStatus`, `PairCache`)

**Files:**
- Create: `src/crypto_parser/cache.py`
- Test: `tests/unit/test_cache.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_cache.py
from datetime import datetime, timezone
from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair

def _pair(v="binance", s="BTC/USDT"):
    return DiscoveredPair(v, s, "spot", "BTC", "USDT", "BTCUSDT")

def test_get_empty_is_none():
    assert PairCache().get() is None

def test_set_and_get():
    c = PairCache()
    snap = Snapshot(pairs=(_pair(),),
                    per_venue={"binance": VenueStatus("ok", 1, datetime.now(timezone.utc), None)},
                    generated_at=datetime.now(timezone.utc))
    c.set(snap)
    assert c.get() is snap

async def test_refresh_collects_and_swaps():
    c = PairCache()
    async def fake_collect():
        return Snapshot(pairs=(_pair(),), per_venue={}, generated_at=datetime.now(timezone.utc))
    await c.refresh(collect=fake_collect)
    assert c.get() is not None and len(c.get().pairs) == 1

async def test_refresh_retains_stale_on_venue_error():
    c = PairCache()
    good = Snapshot(pairs=(_pair(),),
                    per_venue={"binance": VenueStatus("ok", 1, datetime.now(timezone.utc), None)},
                    generated_at=datetime.now(timezone.utc))
    c.set(good)
    async def collect_with_error():
        return Snapshot(pairs=(),
                        per_venue={"binance": VenueStatus("error", 0, None, "boom")},
                        generated_at=datetime.now(timezone.utc))
    await c.refresh(collect=collect_with_error)
    # binance errored → its previous pair is retained, state marked error
    got = c.get()
    assert any(p.venue == "binance" for p in got.pairs)
    assert got.per_venue["binance"].state == "error"
```

- [ ] **Step 2: Run test → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/cache.py
"""In-memory snapshot + TTL background refresh.

The snapshot is swapped atomically after each refresh. When a venue errors on a
refresh, its previously-good pairs are retained (stale-but-served) and its
status is marked ``error`` so consumers can see the staleness via /v1/venues.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime

from crypto_parser.venues.base import DiscoveredPair

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class VenueStatus:
    state: str            # "ok" | "error"
    count: int
    last_updated: datetime | None
    error: str | None


@dataclass(frozen=True, slots=True)
class Snapshot:
    pairs: tuple[DiscoveredPair, ...]
    per_venue: dict[str, VenueStatus]
    generated_at: datetime


CollectFn = Callable[[], Awaitable["Snapshot"]]


class PairCache:
    """Holds the current snapshot; runs a background refresh loop."""

    def __init__(self) -> None:
        self._snapshot: Snapshot | None = None
        self._task: asyncio.Task[None] | None = None

    def get(self) -> Snapshot | None:
        return self._snapshot

    def set(self, snapshot: Snapshot) -> None:
        self._snapshot = snapshot

    async def refresh(self, *, collect: CollectFn) -> None:
        """Run ``collect`` and swap in the result, retaining stale venue data."""
        fresh = await collect()
        self._snapshot = self._merge_stale(self._snapshot, fresh)

    @staticmethod
    def _merge_stale(prev: Snapshot | None, fresh: Snapshot) -> Snapshot:
        if prev is None:
            return fresh
        errored = {v for v, st in fresh.per_venue.items() if st.state == "error"}
        if not errored:
            return fresh
        retained = [p for p in prev.pairs if p.venue in errored]
        merged_pairs = tuple(fresh.pairs) + tuple(retained)
        return replace(fresh, pairs=merged_pairs)

    def start(self, *, ttl_seconds: int, collect: CollectFn) -> None:
        """Start the background refresh loop (idempotent)."""
        if self._task is not None:
            return
        self._task = asyncio.create_task(self._loop(ttl_seconds, collect))

    async def _loop(self, ttl_seconds: int, collect: CollectFn) -> None:
        while True:
            try:
                await self.refresh(collect=collect)
            except Exception:  # noqa: BLE001 — loop must survive any refresh error
                log.exception("refresh loop iteration failed")
            await asyncio.sleep(ttl_seconds)

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
```

- [ ] **Step 4: Run test → PASS** (`uv run pytest tests/unit/test_cache.py -v`)

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/cache.py tests/unit/test_cache.py
git commit -m "feat(cache): in-memory snapshot + TTL refresh loop + stale retention"
```

---

### Task 2.3: Discovery orchestrator

**Files:**
- Create: `src/crypto_parser/discovery.py`
- Test: `tests/unit/test_discovery.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_discovery.py
import httpx
from crypto_parser.discovery import collect_snapshot
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))

class Ok(VenueDiscoverer):
    venue = "ok"
    async def discover(self, client, config):
        return [DiscoveredPair("ok", "BTC/USDT", "spot", "BTC", "USDT", "BTCUSDT")]

class Boom(VenueDiscoverer):
    venue = "boom"
    async def discover(self, client, config):
        raise RuntimeError("nope")

async def test_collect_is_best_effort():
    snap = await collect_snapshot([Ok(), Boom()], CFG, timeout=5.0)
    assert snap.per_venue["ok"].state == "ok" and snap.per_venue["ok"].count == 1
    assert snap.per_venue["boom"].state == "error" and "nope" in snap.per_venue["boom"].error
    assert len(snap.pairs) == 1  # only the good venue contributes
```

- [ ] **Step 2: Run test → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/discovery.py
"""Fan out to all venue discoverers concurrently; assemble a Snapshot.

Best-effort: one venue raising never fails the others. Each venue's outcome is
recorded in ``per_venue`` as ok/error.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from datetime import datetime, timezone

import httpx

from crypto_parser.cache import Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

log = logging.getLogger(__name__)


async def collect_snapshot(
    discoverers: Sequence[VenueDiscoverer],
    config: DiscoveryConfig,
    *,
    timeout: float,
    connect_timeout: float = 10.0,
) -> Snapshot:
    """Run every discoverer concurrently and build a Snapshot."""
    now = datetime.now(timezone.utc)
    timeouts = httpx.Timeout(timeout, connect=connect_timeout)
    async with httpx.AsyncClient(timeout=timeouts, follow_redirects=True) as client:
        results = await asyncio.gather(
            *(_run_one(d, client, config) for d in discoverers),
            return_exceptions=False,
        )
    pairs: list[DiscoveredPair] = []
    per_venue: dict[str, VenueStatus] = {}
    for disc, (venue_pairs, err) in zip(discoverers, results, strict=True):
        if err is None:
            pairs.extend(venue_pairs)
            per_venue[disc.venue] = VenueStatus("ok", len(venue_pairs), now, None)
        else:
            log.warning("discovery failed for %s: %s", disc.venue, err)
            per_venue[disc.venue] = VenueStatus("error", 0, None, str(err))
    return Snapshot(pairs=tuple(pairs), per_venue=per_venue, generated_at=now)


async def _run_one(
    disc: VenueDiscoverer, client: httpx.AsyncClient, config: DiscoveryConfig
) -> tuple[list[DiscoveredPair], Exception | None]:
    try:
        return (await disc.discover(client, config), None)
    except Exception as exc:  # noqa: BLE001 — per-venue isolation is the whole point
        return ([], exc)
```

- [ ] **Step 4: Run test → PASS** (`uv run pytest tests/unit/test_discovery.py -v`)

- [ ] **Step 5: Commit**

```bash
git add src/crypto_parser/discovery.py tests/unit/test_discovery.py
git commit -m "feat(discovery): best-effort concurrent snapshot orchestration"
```

---

## Phase 3 — Venue discoverers (one task per venue)

**Shared task shape (applies to every venue below):**

**Files (per venue `<v>`):**
- Create: `src/crypto_parser/venues/<v>.py` — port the translator from the source path listed, add the `<V>Discoverer(VenueDiscoverer)` class.
- Create: `tests/fixtures/<v>_spot.json` and `tests/fixtures/<v>_perp.json` — trimmed real payloads (3–5 symbols each incl. one non-matching row to prove filtering).
- Test: `tests/unit/test_venue_<v>.py`

**Per-venue TDD steps (identical for each):**
1. Save fixture JSON (trimmed from the live endpoint or the venue's API docs).
2. Write failing test: load fixture, mock the endpoint(s) with `respx`, call `discover`, assert exact `DiscoveredPair` set (canonical symbol, kind, base, quote, venue_symbol) — including that non-`TRADING`/non-quote rows are dropped.
3. Run → FAIL.
4. Implement translator (paste from source, listed below) + discoverer (endpoint + field map, below).
5. Run → PASS.
6. Commit: `git commit -m "feat(venues): <v> spot+perp discovery"`.

**Discoverer implementation contract:** parse the payload, apply `DiscoveryConfig` filters (`"spot" in config.kinds`, quote ∈ `config.spot_quotes`; `"perp" in config.kinds`), build `DiscoveredPair`. Wrap each item in try/except and skip malformed rows (log at debug). Verify exact field names against the live endpoint or context7 docs before finalizing — the mappings below are the expected shape.

Reference test pattern (respx) reused by every venue test:

```python
# tests/unit/test_venue_binance.py  (pattern; adapt URLs + asserts per venue)
import json, pathlib
import httpx, respx
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.binance import BinanceDiscoverer

FIX = pathlib.Path(__file__).parent.parent / "fixtures"
CFG = DiscoveryConfig(spot_quotes=frozenset({"USDT"}), kinds=frozenset({"spot", "perp"}))

@respx.mock
async def test_binance_discovers_spot_and_perp():
    respx.get("https://api.binance.com/api/v3/exchangeInfo").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "binance_spot.json").read_text())))
    respx.get("https://fapi.binance.com/fapi/v1/exchangeInfo").mock(
        return_value=httpx.Response(200, json=json.loads((FIX / "binance_perp.json").read_text())))
    async with httpx.AsyncClient() as c:
        pairs = await BinanceDiscoverer().discover(c, CFG)
    by_symbol = {(p.symbol, p.kind) for p in pairs}
    assert ("BTC/USDT", "spot") in by_symbol
    assert ("BTC-PERP", "perp") in by_symbol
    assert all(not (p.kind == "spot" and p.quote != "USDT") for p in pairs)  # filtered
```

---

### Task 3.1: Binance (worked example — full code)

**Files:** Create `src/crypto_parser/venues/binance.py`; fixtures `tests/fixtures/binance_spot.json`, `binance_perp.json`; test `tests/unit/test_venue_binance.py`.

Translator: port from `.../exchange_binance/src/uta_binance/symbols.py` (functions `to_canonical_spot/from_canonical_spot/to_canonical_perp/from_canonical_perp`, `_KNOWN_QUOTES`).

- [ ] **Step 1: Fixtures** — `binance_spot.json` (subset):

```json
{"symbols": [
  {"symbol":"BTCUSDT","status":"TRADING","baseAsset":"BTC","quoteAsset":"USDT","isSpotTradingAllowed":true},
  {"symbol":"ETHUSDT","status":"TRADING","baseAsset":"ETH","quoteAsset":"USDT","isSpotTradingAllowed":true},
  {"symbol":"ETHBTC","status":"TRADING","baseAsset":"ETH","quoteAsset":"BTC","isSpotTradingAllowed":true},
  {"symbol":"XYZUSDT","status":"BREAK","baseAsset":"XYZ","quoteAsset":"USDT","isSpotTradingAllowed":true}
]}
```
`binance_perp.json`:
```json
{"symbols": [
  {"symbol":"BTCUSDT","contractType":"PERPETUAL","status":"TRADING","baseAsset":"BTC","quoteAsset":"USDT"},
  {"symbol":"ETHUSDT","contractType":"PERPETUAL","status":"TRADING","baseAsset":"ETH","quoteAsset":"USDT"},
  {"symbol":"BTCUSDT_240927","contractType":"CURRENT_QUARTER","status":"TRADING","baseAsset":"BTC","quoteAsset":"USDT"}
]}
```
Expected result with `SPOT_QUOTES={USDT}`: spot `BTC/USDT`, `ETH/USDT` (ETHBTC dropped — quote BTC not in set; XYZUSDT dropped — status BREAK); perp `BTC-PERP`, `ETH-PERP` (dated future dropped).

- [ ] **Step 2: Write failing test** (use the reference pattern above). Run → FAIL.

- [ ] **Step 3: Implement `binance.py`**

```python
"""Binance spot + USDT-M perp discovery + symbol translation (translator ported)."""
from __future__ import annotations

import httpx

from crypto_parser.venues.base import DiscoveredPair, DiscoveryConfig, VenueDiscoverer

_SPOT_URL = "https://api.binance.com/api/v3/exchangeInfo"
_PERP_URL = "https://fapi.binance.com/fapi/v1/exchangeInfo"
_KNOWN_QUOTES = ("USDT", "USDC", "BTC", "ETH", "BUSD", "FDUSD", "DAI")


def to_canonical_spot(symbol: str) -> str:
    s = symbol.upper()
    for q in _KNOWN_QUOTES:
        if s.endswith(q) and len(s) > len(q):
            return f"{s[: -len(q)]}/{q}"
    return s


def from_canonical_spot(canonical: str) -> str:
    return canonical.replace("/", "")


def to_canonical_perp(symbol: str) -> str:
    s = symbol.upper()
    for q in _KNOWN_QUOTES:
        if s.endswith(q):
            return f"{s[: -len(q)]}-PERP"
    return f"{s}-PERP"


def from_canonical_perp(canonical: str) -> str:
    return f"{canonical.removesuffix('-PERP')}USDT"


class BinanceDiscoverer(VenueDiscoverer):
    venue = "binance"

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
        for sym in resp.json().get("symbols", []):
            if sym.get("status") != "TRADING":
                continue
            if not sym.get("isSpotTradingAllowed", True):
                continue
            base, quote = sym.get("baseAsset"), sym.get("quoteAsset")
            if not base or quote not in config.spot_quotes:
                continue
            out.append(DiscoveredPair(self.venue, f"{base}/{quote}", "spot",
                                      base, quote, sym["symbol"]))
        return out

    async def _perp(self, client: httpx.AsyncClient) -> list[DiscoveredPair]:
        resp = await client.get(_PERP_URL)
        resp.raise_for_status()
        out: list[DiscoveredPair] = []
        for sym in resp.json().get("symbols", []):
            if sym.get("contractType") != "PERPETUAL" or sym.get("status") != "TRADING":
                continue
            if sym.get("quoteAsset") != "USDT":
                continue
            base = sym.get("baseAsset")
            if not base:
                continue
            out.append(DiscoveredPair(self.venue, f"{base}-PERP", "perp",
                                      base, None, sym["symbol"]))
        return out
```

- [ ] **Step 4: Run → PASS.**  **Step 5: Commit** `feat(venues): binance spot+perp discovery`.

---

### Tasks 3.2–3.10: remaining venues (translator source + discovery spec)

For each, follow the shared task shape. Translator = paste from the source path. Discoverer = the endpoint(s) + field map below. **Verify field names against context7/live docs before finalizing.**

**3.2 Bybit** — translator: `.../exchange_bybit/.../symbols.py`. `venue="bybit"`.
- Spot: `GET https://api.bybit.com/v5/market/instruments-info?category=spot` → `result.list[]`: keep `status=="Trading"`, `quoteCoin in spot_quotes`; `base=baseCoin`, `quote=quoteCoin`, `venue_symbol=symbol` → `{base}/{quote}` spot.
- Perp: `?category=linear` → keep `status=="Trading"`, `contractType=="LinearPerpetual"`, `quoteCoin=="USDT"`; `base=baseCoin` → `{base}-PERP`.

**3.3 OKX** — translator: `.../exchange_okx/.../symbols.py`. `venue="okx"`.
- Spot: `GET https://www.okx.com/api/v5/public/instruments?instType=SPOT` → `data[]`: keep `state=="live"`, `quoteCcy in spot_quotes`; `base=baseCcy`, `quote=quoteCcy`, `venue_symbol=instId` → `{base}/{quote}`.
- Perp: `?instType=SWAP` → keep `state=="live"`, `settleCcy=="USDT"`, linear (`instId` ends `-USDT-SWAP`); `base=instId.split("-")[0]`, `venue_symbol=instId` → `{base}-PERP`.

**3.4 Bitget** — translator: `.../exchange_bitget/.../symbols.py`. `venue="bitget"`.
- Spot: `GET https://api.bitget.com/api/v2/spot/public/symbols` → `data[]`: keep `status=="online"`, `quoteCoin in spot_quotes`; `base=baseCoin`, `quote=quoteCoin`, `venue_symbol=symbol` → `{base}/{quote}`.
- Perp: `GET https://api.bitget.com/api/v2/mix/market/contracts?productType=usdt-futures` → `data[]`: keep `symbolStatus=="normal"`; `base=baseCoin`, `venue_symbol=symbol` → `{base}-PERP`.

**3.5 Gate.io** — translator: `.../exchange_gateio/.../symbols.py`. `venue="gateio"`.
- Spot: `GET https://api.gateio.ws/api/v4/spot/currency_pairs` → `[]`: keep `trade_status=="tradable"`, `quote in spot_quotes`; `base=base`, `quote=quote`, `venue_symbol=id` → `{base}/{quote}`.
- Perp: `GET https://api.gateio.ws/api/v4/futures/usdt/contracts` → `[]`: keep `in_delisting is False`; `base=name.split("_")[0]`, `venue_symbol=name` → `{base}-PERP`.

**3.6 HTX** — translator: `.../exchange_htx/.../symbols.py`. `venue="htx"`.
- Spot: `GET https://api.huobi.pro/v1/common/symbols` → `data[]`: keep `state=="online"`, `(quote:=qc.upper()) in spot_quotes`; `base=bc.upper()`, `venue_symbol=symbol` (fields `base-currency`/`quote-currency`/`symbol`) → `{base}/{quote}`.
- Perp: `GET https://api.hbdm.com/linear-swap-api/v1/swap_contract_info` → `data[]`: keep `contract_status==1`, `contract_code` ends `-USDT`, business/`contract_type` is swap; `base=contract_code.split("-")[0]`, `venue_symbol=contract_code` → `{base}-PERP`.

**3.7 KuCoin** — translator: `.../exchange_kucoin/.../symbols.py` (has `XBT→BTC` rename). `venue="kucoin"`.
- Spot: `GET https://api.kucoin.com/api/v2/symbols` → `data[]`: keep `enableTrading is True`, `quoteCurrency in spot_quotes`; `base=baseCurrency`, `quote=quoteCurrency`, `venue_symbol=symbol` → `{base}/{quote}`.
- Perp: `GET https://api-futures.kucoin.com/api/v1/contracts/active` → `data[]`: keep `status=="Open"`, `isInverse is False`, `quoteCurrency=="USDT"`; `base = to_canonical_perp(symbol)` handles `XBTUSDTM→BTC-PERP`; set `base = symbol_base_renamed` (use translator), `venue_symbol=symbol`.

**3.8 BingX** — translator: `.../exchange_bingx/.../symbols.py`. `venue="bingx"`.
- Spot: `GET https://open-api.bingx.com/openApi/spot/v1/common/symbols` → `data.symbols[]`: keep `status==1`; split `symbol` on `-` → `base`,`quote`; keep `quote in spot_quotes`; `venue_symbol=symbol` → `{base}/{quote}`.
- Perp: `GET https://open-api.bingx.com/openApi/swap/v2/quote/contracts` → `data[]`: keep `status==1`, `symbol` ends `-USDT`; `base=symbol.split("-")[0]`, `venue_symbol=symbol` → `{base}-PERP`.

**3.9 dYdX v4 (perp-only)** — translator: `.../exchange_dydx/.../symbols.py`. `venue="dydx"`.
- Perp: `GET https://indexer.dydx.trade/v4/perpetualMarkets` → `markets` (dict): for each value keep `status=="ACTIVE"`; `ticker` like `BTC-USD`; `base=ticker.split("-")[0]`, `venue_symbol=ticker` → `{base}-PERP`. No spot.

**3.10 Hyperliquid (perp-only)** — translator: `.../exchange_hyperliquid/.../symbols.py`. `venue="hyperliquid"`.
- Perp: `POST https://api.hyperliquid.xyz/info` json=`{"type":"meta"}` → `universe[]`: skip `isDelisted is True`; `name` bare coin; `base=name.upper()`, `venue_symbol=name` → `{base}-PERP`. Spot deferred.

Each 3.x task ends with its own commit.

---

### Task 3.11: Venue registry (enabled-venue wiring)

**Files:**
- Create: `src/crypto_parser/venues/registry.py`
- Test: `tests/unit/test_venue_registry.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_venue_registry.py
from crypto_parser.venues.registry import build_discoverers, ALL_VENUES

def test_all_ten_registered():
    assert set(ALL_VENUES) == {
        "binance","bybit","okx","bitget","gateio","htx","kucoin","bingx","dydx","hyperliquid"}

def test_build_filters_to_enabled():
    ds = build_discoverers(["binance", "dydx", "nope"])
    assert {d.venue for d in ds} == {"binance", "dydx"}
```

- [ ] **Step 2: Run → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/venues/registry.py
"""Map venue id -> discoverer factory; build the enabled subset."""
from __future__ import annotations

from collections.abc import Callable, Sequence

from crypto_parser.venues.base import VenueDiscoverer
from crypto_parser.venues.binance import BinanceDiscoverer
from crypto_parser.venues.bybit import BybitDiscoverer
from crypto_parser.venues.okx import OkxDiscoverer
from crypto_parser.venues.bitget import BitgetDiscoverer
from crypto_parser.venues.gateio import GateioDiscoverer
from crypto_parser.venues.htx import HtxDiscoverer
from crypto_parser.venues.kucoin import KucoinDiscoverer
from crypto_parser.venues.bingx import BingxDiscoverer
from crypto_parser.venues.dydx import DydxDiscoverer
from crypto_parser.venues.hyperliquid import HyperliquidDiscoverer

_FACTORIES: dict[str, Callable[[], VenueDiscoverer]] = {
    "binance": BinanceDiscoverer,
    "bybit": BybitDiscoverer,
    "okx": OkxDiscoverer,
    "bitget": BitgetDiscoverer,
    "gateio": GateioDiscoverer,
    "htx": HtxDiscoverer,
    "kucoin": KucoinDiscoverer,
    "bingx": BingxDiscoverer,
    "dydx": DydxDiscoverer,
    "hyperliquid": HyperliquidDiscoverer,
}
ALL_VENUES: tuple[str, ...] = tuple(_FACTORIES)


def build_discoverers(enabled: Sequence[str]) -> list[VenueDiscoverer]:
    """Instantiate discoverers for the enabled venues (unknown ids ignored)."""
    return [_FACTORIES[v]() for v in enabled if v in _FACTORIES]
```

- [ ] **Step 4: Run → PASS.**  **Step 5: Commit** `feat(venues): enabled-venue registry`.

---

## Phase 4 — API layer

### Task 4.1: Response schemas

**Files:**
- Create: `src/crypto_parser/api/__init__.py`
- Create: `src/crypto_parser/api/schemas.py`
- Test: `tests/unit/test_schemas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/unit/test_schemas.py
from crypto_parser.api.schemas import PairOut
from crypto_parser.venues.base import DiscoveredPair

def test_pair_out_from_discovered():
    p = DiscoveredPair("binance", "BTC/USDT", "spot", "BTC", "USDT", "BTCUSDT")
    out = PairOut.from_pair(p)
    assert out.model_dump() == {
        "venue":"binance","symbol":"BTC/USDT","kind":"spot",
        "base":"BTC","quote":"USDT","venue_symbol":"BTCUSDT"}
```

- [ ] **Step 2: Run → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/api/__init__.py
"""HTTP API layer."""
```
```python
# src/crypto_parser/api/schemas.py
"""Pydantic response models for the pairs API."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from crypto_parser.cache import VenueStatus
from crypto_parser.venues.base import DiscoveredPair


class PairOut(BaseModel):
    venue: str
    symbol: str
    kind: str
    base: str
    quote: str | None
    venue_symbol: str

    @classmethod
    def from_pair(cls, p: DiscoveredPair) -> "PairOut":
        return cls(venue=p.venue, symbol=p.symbol, kind=p.kind,
                   base=p.base, quote=p.quote, venue_symbol=p.venue_symbol)


class PairsResponse(BaseModel):
    total: int
    limit: int
    offset: int
    generated_at: datetime | None
    pairs: list[PairOut]


class VenueOut(BaseModel):
    venue: str
    state: str
    count: int
    last_updated: datetime | None
    error: str | None

    @classmethod
    def from_status(cls, venue: str, st: VenueStatus) -> "VenueOut":
        return cls(venue=venue, state=st.state, count=st.count,
                   last_updated=st.last_updated, error=st.error)


class HealthResponse(BaseModel):
    status: str
    cache_ready: bool
    generated_at: datetime | None
```

- [ ] **Step 4: Run → PASS.**  **Step 5: Commit** `feat(api): response schemas`.

---

### Task 4.2: App wiring + lifespan + dependencies

**Files:**
- Create: `src/crypto_parser/api/app.py`
- Create: `src/crypto_parser/core/logging.py`
- Test: `tests/api/test_health.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/api/test_health.py
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair

def _app_with_cache():
    app = create_app(start_refresh=False)
    cache = PairCache()
    cache.set(Snapshot(
        pairs=(DiscoveredPair("binance","BTC/USDT","spot","BTC","USDT","BTCUSDT"),),
        per_venue={"binance": VenueStatus("ok",1,datetime.now(timezone.utc),None)},
        generated_at=datetime.now(timezone.utc)))
    app.state.cache = cache
    return app

def test_health_ready():
    with TestClient(_app_with_cache()) as c:
        r = c.get("/health")
        assert r.status_code == 200 and r.json()["cache_ready"] is True

def test_health_not_ready():
    app = create_app(start_refresh=False)
    app.state.cache = PairCache()
    with TestClient(app) as c:
        assert c.get("/health").json()["cache_ready"] is False
```

- [ ] **Step 2: Run → FAIL**

- [ ] **Step 3: Implement** `core/logging.py` and `api/app.py`

```python
# src/crypto_parser/core/logging.py
"""Minimal logging setup."""
from __future__ import annotations

import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
```
```python
# src/crypto_parser/api/app.py
"""FastAPI app factory + lifespan-managed background refresh."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from crypto_parser.cache import PairCache
from crypto_parser.core.logging import configure_logging
from crypto_parser.discovery import collect_snapshot
from crypto_parser.settings import Settings
from crypto_parser.venues.base import DiscoveryConfig
from crypto_parser.venues.registry import build_discoverers


def create_app(*, settings: Settings | None = None, start_refresh: bool = True) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cache: PairCache = getattr(app.state, "cache", None) or PairCache()
        app.state.cache = cache
        app.state.settings = settings
        if start_refresh:
            discoverers = build_discoverers(settings.enabled_venues_list)
            cfg = DiscoveryConfig(spot_quotes=settings.spot_quotes_set, kinds=settings.kinds_set)

            async def _collect():
                return await collect_snapshot(
                    discoverers, cfg,
                    timeout=settings.http_timeout_seconds,
                    connect_timeout=settings.http_connect_timeout_seconds,
                )

            await cache.refresh(collect=_collect)          # prime once
            cache.start(ttl_seconds=settings.cache_ttl_seconds, collect=_collect)
        try:
            yield
        finally:
            await cache.stop()

    app = FastAPI(title="Crypto Pair Parser", version="0.1.0", lifespan=lifespan)

    from crypto_parser.api.routers import health, pairs, venues
    app.include_router(health.router)
    app.include_router(pairs.router, prefix="/v1")
    app.include_router(venues.router, prefix="/v1")
    return app


app = create_app()
```

Note: routers imported here are built in Tasks 4.3–4.4; until then this import fails — implement 4.2 test with routers stubbed OR sequence 4.3–4.4 before running 4.2's app-level test. Recommended order: 4.1 → 4.3 → 4.4 → 4.2.

- [ ] **Step 4: Run → PASS** (after routers exist).  **Step 5: Commit** `feat(api): app factory + lifespan refresh`.

---

### Task 4.3: `health` + `refresh` router

**Files:**
- Create: `src/crypto_parser/api/routers/__init__.py`
- Create: `src/crypto_parser/api/routers/health.py`
- Test: covered by `tests/api/test_health.py` (4.2) + `tests/api/test_refresh.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/api/test_refresh.py
from fastapi.testclient import TestClient
from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache
from crypto_parser.settings import Settings

def test_refresh_disabled_by_default():
    app = create_app(settings=Settings(), start_refresh=False)
    app.state.cache = PairCache()
    with TestClient(app) as c:
        assert c.post("/v1/refresh").status_code == 404  # route absent unless enabled
```

- [ ] **Step 2: Run → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/api/routers/__init__.py
```
```python
# src/crypto_parser/api/routers/health.py
"""Liveness + optional manual refresh."""
from __future__ import annotations

from fastapi import APIRouter, Request

from crypto_parser.api.schemas import HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    snap = request.app.state.cache.get()
    return HealthResponse(
        status="ok",
        cache_ready=snap is not None,
        generated_at=snap.generated_at if snap else None,
    )
```

Manual refresh is registered conditionally in `create_app` when `settings.allow_manual_refresh` is true. Add to `app.py` after including routers:

```python
    if settings.allow_manual_refresh:
        @app.post("/v1/refresh")
        async def _manual_refresh(request):  # noqa: ANN001
            settings_ = request.app.state.settings
            discoverers = build_discoverers(settings_.enabled_venues_list)
            cfg = DiscoveryConfig(spot_quotes=settings_.spot_quotes_set, kinds=settings_.kinds_set)
            await request.app.state.cache.refresh(collect=lambda: collect_snapshot(
                discoverers, cfg, timeout=settings_.http_timeout_seconds,
                connect_timeout=settings_.http_connect_timeout_seconds))
            return {"status": "refreshed"}
```

- [ ] **Step 4: Run → PASS.**  **Step 5: Commit** `feat(api): health + optional refresh`.

---

### Task 4.4: `pairs` + `venues` routers (filters + pagination)

**Files:**
- Create: `src/crypto_parser/api/routers/pairs.py`
- Create: `src/crypto_parser/api/routers/venues.py`
- Test: `tests/api/test_pairs.py`, `tests/api/test_venues.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/api/test_pairs.py
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache, Snapshot, VenueStatus
from crypto_parser.venues.base import DiscoveredPair

def _client():
    app = create_app(start_refresh=False)
    c = PairCache()
    now = datetime.now(timezone.utc)
    c.set(Snapshot(pairs=(
        DiscoveredPair("binance","BTC/USDT","spot","BTC","USDT","BTCUSDT"),
        DiscoveredPair("binance","BTC-PERP","perp","BTC",None,"BTCUSDT"),
        DiscoveredPair("okx","ETH/USDT","spot","ETH","USDT","ETH-USDT"),
    ), per_venue={
        "binance": VenueStatus("ok",2,now,None),
        "okx": VenueStatus("ok",1,now,None),
    }, generated_at=now))
    app.state.cache = c
    return TestClient(app)

def test_list_all():
    with _client() as c:
        j = c.get("/v1/pairs").json()
        assert j["total"] == 3 and len(j["pairs"]) == 3

def test_filter_venue_and_kind():
    with _client() as c:
        j = c.get("/v1/pairs", params={"venue":"binance","kind":"perp"}).json()
        assert j["total"] == 1 and j["pairs"][0]["symbol"] == "BTC-PERP"

def test_filter_base_search():
    with _client() as c:
        assert c.get("/v1/pairs", params={"base":"ETH"}).json()["total"] == 1
        assert c.get("/v1/pairs", params={"search":"btc"}).json()["total"] == 2

def test_pagination():
    with _client() as c:
        j = c.get("/v1/pairs", params={"limit":1,"offset":1}).json()
        assert j["total"] == 3 and len(j["pairs"]) == 1 and j["offset"] == 1

def test_per_venue_path():
    with _client() as c:
        assert c.get("/v1/pairs/okx").json()["total"] == 1

def test_503_when_cache_cold():
    app = create_app(start_refresh=False); app.state.cache = PairCache()
    with TestClient(app) as c:
        assert c.get("/v1/pairs").status_code == 503
```
```python
# tests/api/test_venues.py
from tests.api.test_pairs import _client

def test_venues_listing():
    with _client() as c:
        j = c.get("/v1/venues").json()
        venues = {v["venue"]: v for v in j["venues"]}
        assert venues["binance"]["count"] == 2 and venues["okx"]["state"] == "ok"
```

- [ ] **Step 2: Run → FAIL**

- [ ] **Step 3: Implement**

```python
# src/crypto_parser/api/routers/pairs.py
"""List discovered pairs with filtering + pagination."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, Response

from crypto_parser.api.schemas import PairOut, PairsResponse
from crypto_parser.cache import Snapshot

router = APIRouter()

_MAX_LIMIT = 2000


def _snapshot_or_503(request: Request) -> Snapshot:
    snap = request.app.state.cache.get()
    if snap is None:
        raise HTTPException(status_code=503, detail="cache warming up",
                            headers={"Retry-After": "5"})
    return snap


def _filter(snap: Snapshot, *, venue, kind, base, quote, search):
    rows = snap.pairs
    if venue:
        rows = [p for p in rows if p.venue == venue.lower()]
    if kind:
        rows = [p for p in rows if p.kind == kind.lower()]
    if base:
        rows = [p for p in rows if p.base == base.upper()]
    if quote:
        rows = [p for p in rows if (p.quote or "") == quote.upper()]
    if search:
        s = search.upper()
        rows = [p for p in rows if s in p.symbol or s in p.venue_symbol.upper()]
    return list(rows)


def _page(rows, snap, limit, offset) -> PairsResponse:
    total = len(rows)
    window = rows[offset: offset + limit]
    return PairsResponse(total=total, limit=limit, offset=offset,
                         generated_at=snap.generated_at,
                         pairs=[PairOut.from_pair(p) for p in window])


@router.get("/pairs", response_model=PairsResponse)
async def list_pairs(
    request: Request,
    venue: str | None = None,
    kind: str | None = None,
    base: str | None = None,
    quote: str | None = None,
    search: str | None = None,
    limit: int = Query(500, ge=1, le=_MAX_LIMIT),
    offset: int = Query(0, ge=0),
) -> PairsResponse:
    snap = _snapshot_or_503(request)
    rows = _filter(snap, venue=venue, kind=kind, base=base, quote=quote, search=search)
    return _page(rows, snap, limit, offset)


@router.get("/pairs/{venue}", response_model=PairsResponse)
async def list_pairs_for_venue(
    request: Request, venue: str,
    kind: str | None = None, base: str | None = None,
    quote: str | None = None, search: str | None = None,
    limit: int = Query(500, ge=1, le=_MAX_LIMIT), offset: int = Query(0, ge=0),
) -> PairsResponse:
    snap = _snapshot_or_503(request)
    rows = _filter(snap, venue=venue, kind=kind, base=base, quote=quote, search=search)
    return _page(rows, snap, limit, offset)
```
```python
# src/crypto_parser/api/routers/venues.py
"""List venues + freshness/status."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from crypto_parser.api.schemas import VenueOut

router = APIRouter()


class VenuesResponse(BaseModel):
    venues: list[VenueOut]


@router.get("/venues", response_model=VenuesResponse)
async def list_venues(request: Request) -> VenuesResponse:
    snap = request.app.state.cache.get()
    if snap is None:
        raise HTTPException(status_code=503, detail="cache warming up",
                            headers={"Retry-After": "5"})
    return VenuesResponse(
        venues=[VenueOut.from_status(v, st) for v, st in sorted(snap.per_venue.items())])
```

- [ ] **Step 4: Run → PASS** (`uv run pytest tests/api -v`).  **Step 5: Commit** `feat(api): pairs + venues routers with filters + pagination`.

---

## Phase 5 — Packaging + smoke

### Task 5.1: Dockerfile + README + `.env.example` verify

**Files:** Create `Dockerfile`, `README.md`.

- [ ] **Step 1: `Dockerfile`**

```dockerfile
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml ./
COPY src ./src
RUN uv pip install --system -e .
EXPOSE 8000
CMD ["uvicorn", "crypto_parser.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: `README.md`** — quickstart (`uv run uvicorn crypto_parser.api.app:app --reload`), endpoint list, `.env` table, "add a venue" note, testing (`uv run pytest`).

- [ ] **Step 3: Commit** `docs: Dockerfile + README`.

---

### Task 5.2: Full suite + lint + live smoke

- [ ] **Step 1:** `uv run pytest -q` → all green.
- [ ] **Step 2:** `uv run ruff check src tests` and `uv run pyright` → clean.
- [ ] **Step 3: Live smoke** — start the app, then:

```bash
uv run uvicorn crypto_parser.api.app:app --port 8000 &
sleep 20   # allow first discovery
curl -s localhost:8000/health
curl -s "localhost:8000/v1/venues"
curl -s "localhost:8000/v1/pairs?venue=binance&kind=perp&limit=5"
```
Expected: health `cache_ready:true`; `/v1/venues` shows 10 venues (most `ok`); pairs returns canonical `BTC-PERP` etc. Record any venue returning `error` and fix its field mapping.

- [ ] **Step 4: Commit** any fixes from the smoke run.

---

## Self-review notes

- **Spec coverage:** §4 flow → Tasks 2.2/2.3/4.2; §6 contract → 2.1/4.1; §7 venues → 3.1–3.10 (+ endpoints table); §8 cache → 2.2; §9 API → 4.3/4.4; §10 errors → 2.2 (stale), 2.3 (best-effort), 4.4 (503); §11 config → 0.2; §12 tests → every task's TDD steps + 5.2 live smoke. All covered.
- **Perp-only venues:** dYdX (3.9) and Hyperliquid (3.10) implement only `_perp`; their `discover` ignores `"spot" in kinds`. Consistent with base contract.
- **Name consistency:** `DiscoveredPair`, `DiscoveryConfig`, `VenueDiscoverer`, `PairCache.get/set/refresh/start/stop`, `collect_snapshot`, `PairOut.from_pair`, `VenueOut.from_status`, `build_discoverers`, `ALL_VENUES` — used identically across tasks.
- **Ordering caveat:** implement Phase 4 in order 4.1 → 4.3 → 4.4 → 4.2 (app imports the routers). Noted in Task 4.2.
- **Verification duty:** each venue's exact API field names are the expected shape; confirm against live/context7 before finalizing (Task 3.x Step 4 + 5.2 smoke).
