import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_MODE", "mock")
    from app.seed import seed

    seed(str(tmp_path / "api.db"))
    from app import api

    api.agent = api.make_agent("mock")
    return TestClient(api.app)


def test_refund_approval_flow(client):
    r = client.post("/chat", json={"message": "My headphones from ORD-1002 stopped working. Refund please."})
    assert r.status_code == 200 and r.json()["outcome"] == "pending_approval"

    pending = client.get("/approvals").json()
    assert len(pending) == 1 and pending[0]["order_id"] == "ORD-1002"

    d = client.post(f"/approvals/{pending[0]['id']}/decide", json={"decision": "approve", "reviewer": "qa"})
    assert d.json()["status"] == "approved"
    assert client.post(f"/approvals/{pending[0]['id']}/decide",
                       json={"decision": "reject", "reviewer": "qa"}).status_code == 409

    audit = client.get("/audit").json()
    assert {"approval_decision", "issue_refund", "check_eligibility", "get_order"} <= {a["tool"] for a in audit}


def test_health(client):
    assert client.get("/health").json()["mode"] == "mock"
