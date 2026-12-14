from fastapi.testclient import TestClient

from naadi.config import Settings, get_settings
from naadi.main import app

UNREACHABLE = Settings(
    database_url="postgresql://naadi:naadi@127.0.0.1:1/naadi",
    redis_url="redis://127.0.0.1:1/0",
    dependency_timeout_s=1.0,
)


def test_health_reports_degraded_when_services_are_down() -> None:
    app.dependency_overrides[get_settings] = lambda: UNREACHABLE
    try:
        response = TestClient(app).get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["version"] == "0.1.0"
    for name in ("postgis", "redis"):
        service = body["services"][name]
        assert service["ok"] is False
        assert service["latency_ms"] is None
        assert service["detail"].startswith("Can't reach")
