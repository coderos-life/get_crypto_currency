# Crypto Pair Parser

A small, self-contained service that discovers **tradable currency pairs** from
10 crypto exchanges, normalizes them to a canonical form, and serves the list
over a REST API.

Software tool over public market data only — no trading, no accounts, no keys.

Canonical forms: spot `BTC/USDT`, perpetual `BTC-PERP`.

Selectively ported from the `ultra_trading_terminal` currency-pair logic
(canonical instrument model + per-venue symbol translators), extended with REST
pair discovery for all venues and a FastAPI serving layer.

## Venues

Binance, Bybit, OKX, Bitget, Gate.io, HTX, KuCoin, BingX, dYdX, Hyperliquid.
Spot (USDT-quoted) + perpetuals. dYdX and Hyperliquid are perp-only.

## Quickstart

```bash
uv venv
uv pip install -e ".[dev]"
uv run uvicorn crypto_parser.api.app:app --reload
```

On startup the service fetches every venue's public instrument endpoint, then
refreshes on an interval (default 15 min). Until the first fetch completes the
pair endpoints return `503 Retry-After`.

### Docker

```bash
docker build -t crypto-parser .
docker run -p 8000:8000 crypto-parser
```

## API

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Liveness + `cache_ready` |
| GET | `/v1/pairs` | All pairs. Filters: `venue`, `kind`, `base`, `quote`, `search`. Paging: `limit` (≤2000, default 500), `offset` |
| GET | `/v1/pairs/{venue}` | Pairs for one venue |
| GET | `/v1/venues` | Per-venue status: `count`, `last_updated`, `state` (ok/error) |
| POST | `/v1/refresh` | Force refresh (only if `ALLOW_MANUAL_REFRESH=true`) |

Examples:

```bash
curl 'localhost:8000/v1/pairs?venue=binance&kind=perp&limit=5'
curl 'localhost:8000/v1/pairs?base=BTC&kind=spot'
curl 'localhost:8000/v1/pairs?search=PEPE'
curl 'localhost:8000/v1/venues'
```

A pair looks like:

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

`venue` is always the exchange id; `kind` (`spot`/`perp`) disambiguates.
`quote` is `null` for perps. `venue_symbol` is the exchange-native symbol.

Interactive docs at `/docs` (Swagger) once running.

## Configuration

Environment variables (or a `.env` file — see `.env.example`):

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

## Architecture

```
background loop (every TTL) ─▶ discovery.collect_snapshot
                                 └─▶ per-venue REST fetch (concurrent, best-effort)
                                      └─▶ normalize → canonical → in-memory Snapshot
HTTP request ─▶ FastAPI router ─▶ read Snapshot   (no external calls on request path)
```

Discovery is **best-effort per venue**: one venue's REST failure never fails the
others; that venue is marked `error` and its last good pairs are retained
(stale-but-served) until the next successful refresh.

Layout:

- `instruments.py` — canonical `Instrument` model + `VenueRegistry` (ported)
- `venues/<venue>.py` — one module per venue: symbol translator (ported) + REST discoverer
- `venues/registry.py` — enabled-venue wiring
- `discovery.py` — concurrent, best-effort orchestration → `Snapshot`
- `cache.py` — in-memory snapshot + TTL refresh loop
- `api/` — FastAPI app, routers, schemas

## Adding a venue

1. Create `src/crypto_parser/venues/<venue>.py` with symbol translator functions
   and a `class <Venue>Discoverer(VenueDiscoverer)` implementing `discover()`
   (mirror `venues/binance.py`).
2. Register it in `venues/registry.py`.
3. Add `tests/unit/test_venue_<venue>.py` with recorded fixtures under
   `tests/fixtures/` (mirror `test_venue_binance.py`).

## Development

```bash
uv run pytest        # tests (fixture-mocked, no network)
uv run ruff check src tests
uv run ruff format src tests
uv run pyright
```

Spec and plan live under `docs/superpowers/`.
