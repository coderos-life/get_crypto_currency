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
    http_connect_timeout_seconds: float = Field(
        default=10.0, alias="HTTP_CONNECT_TIMEOUT_SECONDS"
    )
    allow_manual_refresh: bool = Field(default=False, alias="ALLOW_MANUAL_REFRESH")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def enabled_venues_list(self) -> list[str]:
        """Enabled venue ids, lowercased, in declared order."""
        return [v.strip().lower() for v in self.enabled_venues.split(",") if v.strip()]

    @property
    def kinds_set(self) -> frozenset[str]:
        """Instrument kinds to discover, e.g. ``{"spot", "perp"}``."""
        return frozenset(k.strip().lower() for k in self.instrument_kinds.split(",") if k.strip())

    @property
    def spot_quotes_set(self) -> frozenset[str]:
        """Quote whitelist for spot pairs, uppercased, e.g. ``{"USDT"}``."""
        return frozenset(q.strip().upper() for q in self.spot_quotes.split(",") if q.strip())
