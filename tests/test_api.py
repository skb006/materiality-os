"""API smoke tests for the counsel workbench."""
from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from materiality_os.api import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_list_dossiers_includes_scenario_a(client: TestClient) -> None:
    res = client.get("/api/dossiers")
    assert res.status_code == 200
    ids = {d["id"] for d in res.json()["dossiers"]}
    assert "scenario_a" in ids
    assert "unfi_2025" in ids


def test_run_scenario_a(client: TestClient) -> None:
    res = client.post(
        "/api/run",
        json={"dossier_id": "scenario_a", "seed": 42, "n_iterations": 2000},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["verdict"] == "material"
    assert body["attorney_review_required"] is True
    assert "ATTORNEY REVIEW REQUIRED" in body["memo_md"] or "material" in body["memo_md"].lower()
    assert body["p_material_pct"]
    assert body["ground_truth"] is None


def test_run_corpus_includes_ground_truth(client: TestClient) -> None:
    res = client.post(
        "/api/run",
        json={"dossier_id": "unfi_2025", "seed": 42, "n_iterations": 2000},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ground_truth"] == "material"
    assert body["matches_ground_truth"] is True
    assert body["verdict"] == "material"


def test_run_zip_returns_archive(client: TestClient) -> None:
    res = client.post(
        "/api/run/zip",
        json={"dossier_id": "scenario_a", "seed": 42, "n_iterations": 2000},
    )
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("application/zip")
    assert res.content[:2] == b"PK"


def test_workbench_html_served(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    assert b"Materiality OS" in res.content
    assert b"Download drafts ZIP" in res.content
    assert b"Upload JSON" in res.content
