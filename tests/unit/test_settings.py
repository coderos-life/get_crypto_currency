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
