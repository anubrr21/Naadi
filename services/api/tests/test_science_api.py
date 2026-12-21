import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import fakeredis
import pytest
from fastapi.testclient import TestClient

from naadi.jobs import JobStore, input_hash
from naadi.main import app
from naadi.science import HANDLERS
from naadi.science_routes import RATE_LIMIT_PER_MIN, get_store

FIXTURE = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "hyderabad_places_top12.json"


def places() -> list[dict[str, Any]]:
    data = json.loads(FIXTURE.read_text("utf-8"))
    return [
        {"lon": p["lon"], "lat": p["lat"], "population": p["population"], "name": p["name"]}
        for p in data["places"]
    ]


@pytest.fixture
def store() -> JobStore:
    return JobStore(fakeredis.FakeRedis())


@pytest.fixture
def client(store: JobStore) -> Iterator[TestClient]:
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app)
    app.dependency_overrides.clear()


def tero_body(**extra: Any) -> dict[str, Any]:
    return {"nodes": places(), "params": {"max_steps": 300, "seed": 1}, **extra}


def test_input_hash_is_order_independent_for_keys() -> None:
    assert input_hash("tero", {"a": 1, "b": 2}) == input_hash("tero", {"b": 2, "a": 1})
    assert input_hash("tero", {"a": 1}) != input_hash("tero", {"a": 2})


def test_tero_job_runs_and_reports_metrics(client: TestClient, store: JobStore) -> None:
    submitted = client.post("/api/tero/run", json=tero_body()).json()
    assert submitted["status"] == "queued"
    assert store.run_next(HANDLERS, timeout=1) == submitted["id"]
    job = client.get(f"/api/jobs/{submitted['id']}").json()
    assert job["status"] == "done", job["message"]
    result = job["result"]
    assert result["provenance"]["references"]
    assert result["assumptions"]
    slime, mst = result["metrics"]["slime"], result["metrics"]["mst"]
    assert slime["disconnected_pairs"] == 0
    assert slime["total_length_km"] >= mst["total_length_km"]
    assert slime["fault_tolerance"] >= mst["fault_tolerance"]
    assert mst["fault_tolerance"] == 0.0
    assert len(result["edges"]) > 0
    assert any(e["kept"] for e in result["edges"])


def test_same_input_is_served_from_cache(client: TestClient, store: JobStore) -> None:
    first = client.post("/api/tero/run", json=tero_body()).json()
    store.run_next(HANDLERS, timeout=1)
    second = client.post("/api/tero/run", json=tero_body()).json()
    assert second["status"] == "done"
    assert second["cached"] is True
    a = client.get(f"/api/jobs/{first['id']}").json()["result"]
    b = client.get(f"/api/jobs/{second['id']}").json()["result"]
    assert a == b


def test_progress_events_stream_until_done(client: TestClient, store: JobStore) -> None:
    job = client.post("/api/tero/run", json=tero_body()).json()
    store.run_next(HANDLERS, timeout=1)
    with client.stream("GET", f"/api/jobs/{job['id']}/events") as response:
        lines = [line for line in response.iter_lines() if line.startswith("data: ")]
    last = json.loads(lines[-1][len("data: ") :])
    assert last["status"] == "done"
    assert last["progress"] == 1.0


def test_failed_job_explains_why(client: TestClient, store: JobStore) -> None:
    body = tero_body(edges=[{"u": 0, "v": 1}, {"u": 2, "v": 3}])
    job = client.post("/api/tero/run", json=body).json()
    store.run_next(HANDLERS, timeout=1)
    status = client.get(f"/api/jobs/{job['id']}").json()
    assert status["status"] == "failed"
    assert "connected" in status["message"]


def test_unknown_job_is_404(client: TestClient) -> None:
    assert client.get("/api/jobs/nope").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"nodes": [{"lon": 78.0, "lat": 17.0}]},
        {"nodes": [{"lon": 200, "lat": 17.0}, {"lon": 78.0, "lat": 17.0}]},
        {"nodes": places(), "edges": [{"u": 0, "v": 0}]},
        {"nodes": places(), "terminals": [99]},
        {"nodes": places(), "params": {"max_steps": 10_000_000}},
    ],
)
def test_invalid_requests_are_rejected(client: TestClient, body: dict[str, Any]) -> None:
    assert client.post("/api/tero/run", json=body).status_code == 422


def test_metrics_endpoint_scores_a_network_and_baselines(client: TestClient) -> None:
    nodes = places()[:5]
    edges = [{"u": i, "v": j} for i in range(5) for j in range(i + 1, 5)]
    response = client.post("/api/metrics", json={"nodes": nodes, "edges": edges})
    assert response.status_code == 200
    metrics = response.json()["metrics"]
    assert (
        metrics["network"]["global_efficiency_per_km"] > metrics["mst"]["global_efficiency_per_km"]
    )
    assert metrics["network"]["fault_tolerance"] == 1.0
    assert metrics["steiner"]["total_length_km"] <= metrics["network"]["total_length_km"]


def test_rate_limit(client: TestClient) -> None:
    body = {"nodes": places()[:3], "edges": [{"u": 0, "v": 1}, {"u": 1, "v": 2}]}
    codes = [
        client.post("/api/metrics", json=body).status_code for _ in range(RATE_LIMIT_PER_MIN + 1)
    ]
    assert codes[:RATE_LIMIT_PER_MIN] == [200] * RATE_LIMIT_PER_MIN
    assert codes[-1] == 429
