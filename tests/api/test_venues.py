from tests.api.test_pairs import _client


def test_venues_listing():
    with _client() as c:
        j = c.get("/v1/venues").json()
        venues = {v["venue"]: v for v in j["venues"]}
        assert venues["binance"]["count"] == 2 and venues["okx"]["state"] == "ok"
