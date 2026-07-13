from fastapi.testclient import TestClient

from crypto_parser.api.app import create_app
from crypto_parser.cache import PairCache
from crypto_parser.settings import Settings


def test_refresh_disabled_by_default():
    app = create_app(settings=Settings(), start_refresh=False)
    app.state.cache = PairCache()
    with TestClient(app) as c:
        # route is absent unless ALLOW_MANUAL_REFRESH is enabled
        assert c.post("/v1/refresh").status_code == 404
