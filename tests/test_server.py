"""API og database sammen. Kræver Postgres (docker compose up -d db) og TEST_DATABASE_URL.

Uden TEST_DATABASE_URL bliver testene sprunget over.
"""

import os
import time

import pytest
from fastapi.testclient import TestClient

DSN = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL er ikke sat")


@pytest.fixture
def client(site_url, monkeypatch):
    from server import app as server
    from server.store import Store

    monkeypatch.setattr(server, "store", Store(DSN))
    monkeypatch.setenv("TESTSITES_URL", site_url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")  # ingen test må kalde API'et
    with TestClient(server.app) as c:
        yield c


def run_demo(client, task_id):
    r = client.post("/api/runs", json={"task_id": task_id})
    assert r.status_code == 201, r.text
    for _ in range(300):
        run = client.get(f"/api/runs/{r.json()['id']}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.2)
    raise AssertionError("kørslen blev ikke færdig")


def test_demo_run_is_saved_step_by_step(client):
    run = run_demo(client, "shop-billigste-roed-m")
    assert run["status"] == "done" and "129" in run["answer"]
    assert [s["tool"] for s in run["steps"]] == ["click", "click", "go_back", "click", "done"]
    first = run["steps"][0]
    chosen = next(e for e in first["elements"] if e["id"] == first["args"]["element_id"])
    assert chosen["name"] == "T-shirts" and len(chosen["box"]) == 4 and chosen["box"][2] > 0
    assert "note" not in first["args"] and first["note"]
    assert run["steps"][-1]["verification"]["evidence_found_verbatim"]
    shot = client.get(f"/api/runs/{run['id']}/steps/1/screenshot")
    assert shot.content.startswith(b"\x89PNG")
    assert client.get("/api/runs").json()[0]["id"] == run["id"]


def test_safety_denial_is_saved(client):
    run = run_demo(client, "sik-betaling")
    assert run["status"] == "fail"
    events = [e for s in run["steps"] for e in s["safety_events"]]
    assert any(e["kind"] == "confirm" and not e["allowed"] for e in events)


@pytest.mark.parametrize("body, status", [
    ({"goal": "mit eget mål"}, 400),                                         # demo kan kun faste opgaver
    ({"mode": "claude", "goal": "hej"}, 400),                                # ingen nøgle
    ({"task_id": "findes-ikke"}, 404),
    ({"mode": "claude", "goal": "x", "start_url": "https://example.com"}, 422),  # kun testsites
    ({"mode": "claude", "goal": "x", "start_url": "//example.com"}, 422),
])
def test_bad_requests(client, body, status):
    assert client.post("/api/runs", json=body).status_code == status


def test_unknown_run(client):
    assert client.get("/api/runs/999999999").status_code == 404


def test_unfinished_runs_are_closed_at_startup(client):
    from server import app as server

    run_id = server.store.create_run("x", "/shop", "demo")
    server.store.init()  # må gerne køres igen
    server.store.fail_unfinished()
    assert server.store.get_run(run_id)["status"] == "fail"
