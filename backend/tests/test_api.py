from contextlib import asynccontextmanager

import uvicorn
from fastapi.testclient import TestClient

from app import run
from app.config import load_config
from app.main import create_app
from app.parts import build_parts


def test_health_reports_the_database(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


def test_options_lists_schemes_semesters_and_branches(client):
    r = client.get("/api/options")
    assert r.status_code == 200
    body = r.json()
    assert body["schemes"] == ["2021", "2022", "2025"]
    assert body["semesters"] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert [b["code"] for b in body["branches"]] == ["CS", "CV", "EC", "EE", "IS", "ME"]
    assert all(set(b) == {"code", "name"} and b["name"] for b in body["branches"])
    assert body["categories"] == sorted(body["categories"])
    assert set(body["categories"]) == {
        "Registration and fees",
        "Eligibility",
        "Timetable and hall ticket",
        "Exam day",
        "Absence and special cases",
        "Marks and grading",
        "Results",
        "Revaluation",
        "Backlogs and promotion",
        "Documents",
    }


def test_options_follow_the_config(settings, pool):
    app = create_app(
        parts=build_parts(settings, fake=True),
        pool=pool,
        config=load_config().model_copy(update={"schemes": ["2022"], "semesters": [5]}),
    )
    with TestClient(app) as c:
        body = c.get("/api/options").json()
    assert body["schemes"] == ["2022"]
    assert body["semesters"] == [5]


def test_the_app_runs_the_lifespan_it_is_given(settings, pool):
    seen = []

    @asynccontextmanager
    async def lifespan(_):
        seen.append("start")
        yield
        seen.append("stop")

    app = create_app(
        parts=build_parts(settings, fake=True),
        pool=pool,
        config=load_config(),
        lifespan=lifespan,
    )
    with TestClient(app) as c:
        assert c.get("/api/health").status_code == 200
        assert seen == ["start"]
    assert seen == ["start", "stop"]


def test_the_run_command_uses_the_host_and_port_from_the_settings(settings, monkeypatch):
    started = []
    monkeypatch.setenv("BACKEND_HOST", "127.0.0.9")
    monkeypatch.setenv("BACKEND_PORT", "8123")
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: started.append((args, kwargs)))
    run.main()
    assert started == [
        (("app.main:build",), {"factory": True, "host": "127.0.0.9", "port": 8123}),
    ]
