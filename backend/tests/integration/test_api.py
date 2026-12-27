from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from promptguard.api import Page, RunInfo, SuiteInfo, create_app
from promptguard.contracts import DiffReport, Run
from promptguard.storage import repository
from promptguard.storage.database import database_engine
from promptguard.storage.replay import replay


def catalog(client: TestClient) -> dict[str, SuiteInfo]:
    response = client.get("/api/suites")
    assert response.status_code == 200
    page = Page[SuiteInfo].model_validate_json(response.content)
    return {item.slug: item for item in page.items}


def test_restart_seeds_once(database_url: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url)
    with TestClient(create_app()) as first:
        assert first.get("/health").json() == {"status": "ok"}
        original = catalog(first)
        assert set(original) == {"support", "safety", "flaky"}
        assert first.get("/api/runs").json()["total"] == 6
    with (
        patch("promptguard.storage.replay.replay", side_effect=AssertionError),
        TestClient(create_app()) as second,
    ):
        assert catalog(second) == original
        assert second.get("/api/suites").json()["total"] == 3
        assert second.get("/api/runs").json()["total"] == 6


@pytest.mark.parametrize("slug", ["support", "safety", "flaky"])
def test_persisted_evidence_and_diff(client: TestClient, slug: str) -> None:
    expected = replay(slug)
    suite = catalog(client)[slug]
    response = client.get(f"/api/suites/{suite.suite_id}")
    assert SuiteInfo.model_validate_json(response.content) == suite
    page = Page[RunInfo].model_validate_json(
        client.get(f"/api/runs?suite_id={suite.suite_id}").content
    )
    assert page.total == 2 and [item.role for item in page.items] == ["baseline", "candidate"]
    assert all(item.slug == slug and item.suite_id == suite.suite_id for item in page.items)
    base, candidate = page.items
    assert base.passed_cases == expected.baseline.passed_cases
    assert candidate.passed_cases == expected.candidate.passed_cases
    url = f"/api/runs/{candidate.run_id}"
    with patch("promptguard.service.gate", side_effect=AssertionError):
        response = client.get(url)
        assert "example.invalid" not in response.text and "pg_test_" not in response.text
        run = Run.model_validate_json(response.content)
        assert run.cases == [row.candidate for row in expected.cases]
        assert run.summary == suite.candidate
        response = client.get(f"{url}/diff?baseline_id={base.run_id}")
        report = DiffReport.model_validate_json(response.content)
        assert report.gate == "fail" and report.cases == expected.cases
        assert report.created_at == suite.created_at and report.suite_id == suite.suite_id
        assert report.baseline == suite.baseline and report.candidate == suite.candidate


@pytest.mark.parametrize(("version", "gate"), [("v1", "pass"), ("v2", "fail")])
def test_replay_round_trip(database_url: str, version: str, gate: str) -> None:
    with TestClient(create_app(database_url)) as client:
        source = catalog(client)["flaky"]
        result = client.post(
            "/api/runs/replay", json={"suite_id": str(source.suite_id), "version": version}
        )
        assert result.status_code == 201
        run = Run.model_validate_json(result.content)
        assert run.summary.label == version and run.summary.run_id != source.candidate.run_id
        assert result.headers["location"] == f"/api/runs/{run.summary.run_id}"
        diff_url = result.headers["link"].split(">")[0].removeprefix("<")
    with TestClient(create_app(database_url)) as client:
        assert client.get("/api/suites").json()["total"] == 4
        assert client.get("/api/runs").json()["total"] == 8
        assert client.get(result.headers["location"]).json() == result.json()
        report = DiffReport.model_validate_json(client.get(diff_url).content)
        assert report.gate == gate and report.suite_id != source.suite_id
        assert report.candidate == run.summary and report.baseline.run_id != source.baseline.run_id
        earlier = client.get(
            f"/api/runs/{run.summary.run_id}/diff?baseline_id={source.baseline.run_id}"
        )
        assert earlier.json()["gate"] == gate


def test_history_paging(client: TestClient) -> None:
    for route in ("/api/runs", "/api/suites"):
        all_rows = client.get(route).json()
        page = client.get(f"{route}?limit=1&offset=1").json()
        assert page == {"items": all_rows["items"][1:2], "total": all_rows["total"]}


def test_incompatible_scoring_policy(client: TestClient, database_url: str) -> None:
    source = catalog(client)["flaky"]
    changed = replay("flaky")
    for result in (changed.cases[0].baseline, changed.cases[0].candidate):
        result.score.min_pass_at_k_bps = 9900
    engine = database_engine(database_url)
    try:
        with Session(engine) as session, session.begin():
            repository.save(session, changed)
    finally:
        engine.dispose()
    response = client.get(
        f"/api/runs/{changed.candidate.run_id}/diff?baseline_id={source.baseline.run_id}"
    )
    assert response.status_code == 400
    assert response.json()["error"]["path"] == "/baseline_id"


def test_invalid_lookups_and_comparisons(client: TestClient) -> None:
    data = catalog(client)
    baseline = data["support"].baseline.run_id
    candidate = data["support"].candidate.run_id
    other = data["safety"].baseline.run_id
    diff = f"/api/runs/{candidate}/diff"
    for url in (
        "/api/suites/nonsense",
        "/api/runs/bad",
        "/api/runs?limit=0",
        "/api/runs?limit=1&limit=2",
        "/api/suites?extra=1",
        diff,
        f"{diff}?baseline_id={other}",
        f"{diff}?baseline_id=invalid",
    ):
        response = client.get(url)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "invalid_input"
    for url in (
        "/missing",
        f"/api/suites/{uuid4()}",
        f"/api/runs/{uuid4()}",
        f"{diff}?baseline_id={uuid4()}",
        f"{diff}?baseline_id={candidate}",
        f"/api/runs/{baseline}/diff?baseline_id={baseline}",
    ):
        response = client.get(url)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


def test_rejected_replays_create_nothing(client: TestClient) -> None:
    suite_id = str(catalog(client)["safety"].suite_id)
    route = "/api/runs/replay"
    for payload in (
        {"suite_id": suite_id, "version": "v3"},
        {"suite_id": suite_id, "version": 1},
        {"suite_id": suite_id},
        {"suite_id": "bad", "version": "v1"},
        {"suite_id": suite_id, "version": "v2", "alex@example.invalid": "value"},
    ):
        response = client.post(route, json=payload)
        assert response.status_code == 400 and response.json()["error"]["code"] == "invalid_input"
        assert "alex" not in response.text and "Traceback" not in response.text
    assert client.post(route, json={"suite_id": str(uuid4()), "version": "v1"}).status_code == 404
    for body, status in [
        (b"not-json", 400),
        (b'{"version":1,"version":2}', 400),
        (b" " * 1025, 413),
        (b"[" * 21 + b"]" * 21, 413),
    ]:
        response = client.post(route, content=body, headers={"content-type": "application/json"})
        assert response.status_code == status
        assert set(response.json()["error"]) == {"message", "code", "path"}
    assert client.post(route, content=b"plain text").status_code == 415
    assert client.post(route, json={}, headers={"content-encoding": "gzip"}).status_code == 415
    assert client.get("/api/runs").json()["total"] == 6


def test_storage_error_is_sanitized(client: TestClient) -> None:
    suite = catalog(client)["support"]
    with patch.object(repository, "save", side_effect=SQLAlchemyError("private@internal.invalid")):
        result = client.post(
            "/api/runs/replay", json={"suite_id": str(suite.suite_id), "version": "v1"}
        )
    assert result.status_code == 500 and result.json()["error"]["code"] == "execution_error"
    assert "Traceback" not in result.text and "private" not in result.text
