from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from naadi.config import Settings, get_settings
from naadi.main import app


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app.dependency_overrides[get_settings] = lambda: Settings(data_dir=str(tmp_path))
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    "path",
    [
        "/api/domains/hyderabad",
        "/api/domains/hyderabad/places",
        "/api/domains/hyderabad/provenance",
        "/api/domains/hyderabad/files/population.f32",
    ],
)
def test_missing_area_says_no_data(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 404
    assert response.json() == {"detail": "No data available for this area."}


@pytest.mark.parametrize("name", ["..", "Hyderabad", "a" * 41, "hyd%2F..%2F.."])
def test_rejects_unsafe_domain_names(client: TestClient, name: str) -> None:
    assert client.get(f"/api/domains/{name}").status_code == 404


def test_only_known_files_are_served(client: TestClient, tmp_path: Path) -> None:
    domain = tmp_path / "processed" / "hyderabad"
    domain.mkdir(parents=True)
    (domain / "domain.json").write_text("{}", "utf-8")
    for name in ["domain.json", "provenance.json", "..%2Fdomain.json", "secrets.env"]:
        assert client.get(f"/api/domains/hyderabad/files/{name}").status_code == 404
