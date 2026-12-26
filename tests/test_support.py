from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from backend import main


def test_ticket_and_delivery(tmp_path, monkeypatch):
    db = create_engine("sqlite:///" + str(tmp_path / "support.db"))
    monkeypatch.setattr(main, "engine", db)
    with TestClient(main.app) as c:
        assert c.get("/v1/tickets").status_code == 401
        actor = dict(sub="candidate-A", role="Candidate")
        main.app.dependency_overrides[main.identity] = lambda: actor
        try:
            ticket = c.post(
                "/v1/tickets", json=dict(body="example", subject="test")
            ).json()
            actor["sub"] = "candidate-B"
            assert c.get("/v1/tickets").json() == []
            assert (
                c.post(
                    "/v1/tickets/" + ticket["id"] + "/replies",
                    json=dict(version=1, reply="example"),
                ).status_code
                == 403
            )
            with Session(db) as conn:
                assert conn.scalar(select(main.Outbox)).ticket == ticket["id"]
        finally:
            main.app.dependency_overrides.clear()
