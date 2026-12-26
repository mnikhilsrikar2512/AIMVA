"""2026-12-24: Home loads the leads several times at once. Each request kept its database connection while the AI
translated after the response, so a few people froze the whole app for 30 seconds."""
from fastapi import BackgroundTasks, Depends, FastAPI
from fastapi.testclient import TestClient

from app import db as D
from app import owner_lang


def test_the_connection_is_free_before_work_after_the_response(monkeypatch):
    order = []

    class Fake:
        def close(self):
            order.append("closed")

    monkeypatch.setattr(D, "SessionLocal", Fake)
    app = FastAPI()

    @app.get("/x")
    def x(bg: BackgroundTasks, db=Depends(D.get_db)):
        bg.add_task(order.append, "slow work")
        return {}

    TestClient(app).get("/x")
    assert order[:2] == ["closed", "slow work"]


def test_only_one_translation_runs_for_an_owner(monkeypatch):
    monkeypatch.setattr(owner_lang, "_filling", {(1, "en")})
    monkeypatch.setattr(D, "SessionLocal", lambda: 1 / 0)
    assert owner_lang.fill(1, ["నమస్తే"], "en") == 0
