# Crypto Pair Parser — Design Spec

- **Date:** 2026-07-13
- **Status:** Approved (design), pending implementation plan
- **Source project:** `ultra_trading_terminal` (selective port of currency-pair logic only)

## 1. Goal

A small, self-contained platform that discovers tradable currency pairs from
10 crypto exchanges, normalizes them to a canonical form, and serves the list
over a REST API. "Essentially just a pair parser" — no trading, no accounts,
no live price streaming.

## 2. Scope (confirmed decisions)

| Axis | Decision |
| --- | --- |
| API surface | **List only** — return the set of tradable pairs, not live prices or streams |
| Exchanges | **All 10** from source: Binance, Bybit, OKX, Bitget, Gate.io, HTX, KuCoin, BingX, dYdX, Hyperliquid |
| Instrument types | **Spot + Perpetuals** |
| Stack | **Python 3.12 + FastAPI** (direct port of source logic) |
| Aggregation | **Union** across venues (every venue's pairs, tagged with `venue`) — NOT the source's arbitrage intersection |
| Quote scope | Spot = **USDT-quoted**; Perps = **USDT/USD-margined** (`BASE-PERP`). Quote set is configurable to widen later. |

## 3. Non-goals (explicitly out of scope)

- Live prices, tickers, order books, WebSocket streaming
- Redis, Postgres/TimescaleDB, any persistence beyond in-memory cache
- Auth / TOTP / multi-tenant RLS
- Strategies, execution, risk engine, portfolio, notifications
- CoinGecko collision filter and cross-venue intersection (source-specific, dropped)

## 4. Architecture / data flow

```
             ┌─────────────── background refresh loop (every TTL) ───────────────┐
             ▼                                                                    │
  discovery.collect()  ──▶  per-venue REST fetch (concurrent, best-effort)        │
             │                 binance / bybit / okx / ... / hyperliquid          │
             ▼                                                                    │
  normalize → canonical (BTC/USDT, BTC-PERP)  ──▶  in-memory Snapshot ────────────┘
                                                        ▲
  HTTP request  ──▶  FastAPI router  ──▶  read Snapshot (no external calls on request path)
```

- On startup and every `CACHE_TTL_SECONDS`, `discovery.collect()` fans out to
  all enabled venues concurrently. Each venue fetch is **best-effort**: a
  failure is logged and that venue is marked `error`/`stale`; other venues are
  unaffected (mirrors source `discover_common_usdt_spot`).
- Results are normalized to canonical `Instrument` strings and stored in an
  in-memory `Snapshot` with a per-venue `last_updated` timestamp.
- The API reads only the in-memory snapshot — no blocking external calls on the
  request path.

## 5. Module structure

Flat, single-purpose, target ≤300 lines/file (hard cap 500), one concept per file.

```
src/crypto_parser/
  __init__.py
  core/
    errors.py            # DomainError, InvalidInstrumentError (ported)
    logging.py           # logging setup (light port)
  instruments.py         # Instrument + InstrumentKind + VenueRegistry (ported as-is)
  venues/
    __init__.py
    base.py              # VenueDiscoverer protocol; DiscoveredPair dataclass
    registry.py          # enabled-venue registry + iteration
    binance.py           # translator (ported) + spot & perp REST discovery
    bybit.py
    okx.py
    bitget.py
    gateio.py
    htx.py
    kucoin.py
    bingx.py
    dydx.py              # perp-only
    hyperliquid.py       # perp-only (spot deferred; see §7 notes)
  discovery.py           # orchestrate all venues → snapshot; dedup; best-effort
  cache.py               # Snapshot model + TTL cache + background refresh task
  settings.py            # pydantic-settings config
  api/
    app.py               # FastAPI app + lifespan (start/stop refresh loop)
    schemas.py           # Pydantic response models
    routers/
      pairs.py           # /v1/pairs, /v1/pairs/{venue}
      venues.py          # /v1/venues
      health.py          # /health, /v1/refresh
tests/
  unit/                  # per-venue parse tests (fixtures), instrument model, cache
  fixtures/              # recorded JSON payloads per venue
  api/                   # FastAPI TestClient tests with mocked discovery
```

## 6. Data model (response contract)

One pair:

```json
{
  "venue": "binance",
  "symbol": "BTC/USDT",
  "kind": "spot",
  "base": "BTC",
  "quote": "USDT",
  "venue_symbol": "BTCUSDT"
}
```

- `kind`: `"spot"` | `"perp"`.
- `quote`: `null` for perps (implicit USDT/USD margin).
- `venue_symbol`: native exchange symbol (useful for downstream callers).
- Canonical `symbol`: spot `BASE/QUOTE`; perp `BASE-PERP`. Validated via
  `Instrument.parse()`.
- `venue` in the API is always the **exchange id** (`"binance"`), and `kind`
  disambiguates spot vs perp. The internal `VenueRegistry` may use suffixed
  keys (`"binance-perp"`) for translation, but those suffixes never leak into
  the API response.

## 7. Venue discovery

Each venue module exposes:
- ported translator functions (`to_canonical_*`, `from_canonical_*`) +
  `register_*_symbols()`,
- a `VenueDiscoverer` implementation with `async fetch(client) -> list[DiscoveredPair]`
  covering the venue's spot and/or perp instruments.

Target public REST endpoints (exact response-field mapping verified against
official docs via context7 during implementation — never guess venue behavior):

| Venue | Spot endpoint | Perp endpoint | Native form | Notes |
| --- | --- | --- | --- | --- |
| Binance | `api.binance.com/api/v3/exchangeInfo` | `fapi.binance.com/fapi/v1/exchangeInfo` | `BTCUSDT` | perp: `contractType=PERPETUAL`, `status=TRADING` |
| Bybit | `/v5/market/instruments-info?category=spot` | `?category=linear` | `BTCUSDT` | perp: `contractType=LinearPerpetual` |
| OKX | `/api/v5/public/instruments?instType=SPOT` | `instType=SWAP` | `BTC-USDT` / `BTC-USDT-SWAP` | perp filter `settleCcy=USDT`, `state=live` |
| Bitget | `/api/v2/spot/public/symbols` | `/api/v2/mix/market/contracts?productType=USDT-FUTURES` | `BTCUSDT` | status fields differ spot vs mix |
| Gate.io | `/api/v4/spot/currency_pairs` | `/api/v4/futures/usdt/contracts` | `BTC_USDT` | `trade_status=tradable` |
| HTX | `/v2/settings/common/symbols` | `/linear-swap-api/v1/swap_contract_info` | mixed | perp host `api.hbdm.com`; filter USDT |
| KuCoin | `api.kucoin.com/api/v2/symbols` | `api-futures.kucoin.com/api/v1/contracts/active` | `BTC-USDT` / `XBTUSDTM` | KuCoin uses `XBT` for BTC on futures — map `XBT→BTC` |
| BingX | `/openApi/spot/v1/common/symbols` | `/openApi/swap/v2/quote/contracts` | `BTC-USDT` | |
| dYdX v4 | — (perp-only) | `indexer.dydx.trade/v4/perpetualMarkets` | `BTC-USD` | USD-margined; `status=ACTIVE` |
| Hyperliquid | deferred | `api.hyperliquid.xyz/info` `{type:"meta"}` | `BTC` (bare coin) | skip `isDelisted`; spot (`spotMeta`, indexed pairs) deferred as best-effort |

Filtering rules (per venue):
- Spot: keep `status = trading/live/tradable` **and** quote ∈ configured quote
  set (default `{USDT}`; USDC toggle available).
- Perp: keep active USDT/USD-margined perpetuals only (exclude dated futures,
  delisted, inverse where distinguishable).

## 8. Cache & refresh

- `Snapshot`: `{ pairs: list[DiscoveredPair], per_venue: {venue: VenueStatus} }`
  where `VenueStatus = { last_updated, count, state: ok|stale|error, error?: str }`.
- Background `asyncio` task refreshes every `CACHE_TTL_SECONDS` (default 900 =
  15 min). Strong reference held so the loop isn't GC'd (source pattern).
- Snapshot swapped atomically after each refresh; readers always see a
  consistent set.
- On startup the first refresh runs in the lifespan; until it completes, the
  API returns `503` with `Retry-After`.

## 9. API surface

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/v1/pairs` | All pairs. Filters: `venue`, `kind`, `base`, `quote`, `search`. Pagination: `limit` (default 500, max 2000), `offset`. |
| GET | `/v1/pairs/{venue}` | Pairs for one venue (same filters minus `venue`). |
| GET | `/v1/venues` | Venues + `count` + `last_updated` + `state`. |
| GET | `/health` | Liveness + `cache_ready` bool. |
| POST | `/v1/refresh` | Force a refresh (behind `ALLOW_MANUAL_REFRESH` flag, default off). |

Response envelope for lists includes `total`, `limit`, `offset`, and a
`generated_at` timestamp so consumers can reason about freshness.

## 10. Error handling

- Per-venue best-effort: one venue's REST failure never fails the whole
  refresh or request; the venue is marked `error` with the message and its last
  good pairs are retained until the next successful refresh (stale-but-served).
- Empty cache on cold start → `503 Retry-After: <seconds>`.
- Malformed items within a venue payload are skipped individually (logged at
  debug), matching source's best-effort item handling.
- HTTP timeouts: connect 10s, total 15s (source values), configurable.

## 11. Configuration (`.env` / pydantic-settings)

| Key | Default | Meaning |
| --- | --- | --- |
| `ENABLED_VENUES` | all 10 | Comma-separated venue whitelist |
| `INSTRUMENT_KINDS` | `spot,perp` | Which kinds to discover |
| `SPOT_QUOTES` | `USDT` | Quote whitelist for spot |
| `CACHE_TTL_SECONDS` | `900` | Refresh interval |
| `HTTP_TIMEOUT_SECONDS` | `15` | Total HTTP timeout |
| `HTTP_CONNECT_TIMEOUT_SECONDS` | `10` | Connect timeout |
| `ALLOW_MANUAL_REFRESH` | `false` | Enable `POST /v1/refresh` |
| `LOG_LEVEL` | `INFO` | |

## 12. Testing strategy

TDD on the parsing path (the critical logic):
- **Per-venue parse tests** — recorded JSON fixture → assert exact canonical
  pairs (spot + perp), including venue quirks (KuCoin `XBT→BTC`, OKX `-SWAP`,
  Hyperliquid delisted skip). No live calls.
- **Canonical model tests** — port the source's `Instrument` tests.
- **Cache/TTL tests** — snapshot swap, stale retention, cold-start 503.
- **API tests** — FastAPI `TestClient` with discovery mocked: filters,
  pagination, `/venues`, `/health`.
- **Optional live integration** — one `@pytest.mark.live` test per venue hitting
  the real endpoint, skipped by default (opt-in via env), to catch schema drift.

Tooling: `uv` for env/deps, `pytest`, `ruff`, `pyright` (mirror source hygiene,
lighter config).

## 13. Port vs new vs dropped

- **Port as-is:** `Instrument`/`InstrumentKind`/`VenueRegistry`, `DomainError`,
  `InvalidInstrumentError`, all 10 symbol translators, the Binance/Bybit spot
  discovery + Hyperliquid `meta` fetch pattern.
- **New:** REST discovery for spot **and** perp across all 10 venues (source
  only had Binance/Bybit spot); `VenueDiscoverer` abstraction; in-memory cache
  + refresh loop; FastAPI app + routers + schemas; settings.
- **Dropped (YAGNI):** CoinGecko collision filter, cross-venue intersection,
  Redis, DB, auth, streaming, workers, strategies, risk/execution.

## 14. Risks / open items

- Venue REST schemas drift or rate-limit; mitigated by best-effort + optional
  live tests + retained stale data.
- Hyperliquid spot (indexed `@N` pairs) is awkward → deferred; HL ships
  perp-only in v1. Revisit if spot HL pairs are needed.
- Some venues need region-specific hosts (HTX/KuCoin futures); handled per
  venue module, documented inline.
- Quote-scope default (USDT only) may hide USDC-only listings; widen via config.

## 15. Rough milestones

1. Scaffold project (pyproject/uv, FastAPI skeleton, settings, health).
2. Port canonical model + translators + core errors (with tests).
3. `VenueDiscoverer` base + discovery orchestration + cache/refresh (with tests).
4. Implement all 10 venue discoverers spot+perp (TDD per venue, fixtures).
5. API routers + schemas + filters/pagination (with API tests).
6. Docker + README + `.env.example`; end-to-end smoke run.
