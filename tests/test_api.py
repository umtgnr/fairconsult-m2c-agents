"""The screen's API: findings, rules, records and the decision log."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("M2C_RUNTIME_DB", str(tmp_path / "runtime.db"))
    from m2c.api import app
    return TestClient(app)


def test_summary_counts_open_findings(client):
    s = client.get("/api/summary").json()
    assert s["snapshot"] == "2026-12-08"
    assert s["total"] == s["open"] == 16 and s["decided"] == 0
    assert s["by_status"] == {"red": 5, "yellow": 10, "green": 1}
    assert s["by_agent"] == {"M": 6, "D": 10}


def test_findings_carry_rule_label_and_id(client):
    rows = client.get("/api/findings").json()
    m1 = next(r for r in rows if r["rule_id"] == "M1")
    assert m1["rule_label"] == "Installation without device"
    assert m1["agent_name"] == "Master Data Agent"
    assert m1["id"].startswith("M1:") and m1["decision"] is None


def test_rules_come_from_the_ontology(client):
    rules = client.get("/api/rules").json()
    assert len(rules) == 34 and rules["C8"]["threshold"] == 50.0


def test_installation_record_has_context(client):
    m1 = next(r for r in client.get("/api/findings").json() if r["rule_id"] == "M1")
    rec = client.get(f"/api/records/installation/{m1['records']['installation']}").json()
    kinds = {r["kind"] for r in rec["related"]}
    assert rec["fields"]["rate_category"] and {"premise", "contract", "partner", "account"} <= kinds
    assert "device" not in kinds  # M1: no meter installed


def test_service_order_record_links_its_devices(client):
    d1 = next(r for r in client.get("/api/findings").json() if r["rule_id"] == "D1")
    rec = client.get(f"/api/records/service_order/{d1['records']['service_order']}").json()
    labels = [r["label"] for r in rec["related"]]
    assert rec["fields"]["type"] == "EXCHANGE" and "serial not in the system" in labels


def test_unknown_record_kind_is_404(client):
    assert client.get("/api/records/spaceship/X1").status_code == 404


def test_decision_round_trip(client):
    fid = client.get("/api/findings").json()[0]["id"]
    assert client.post("/api/decisions", json={"finding_id": fid, "decision": "approved", "note": "ok"}).status_code == 200
    assert client.get("/api/summary").json()["decided"] == 1
    row = next(r for r in client.get("/api/findings").json() if r["id"] == fid)
    assert row["decision"]["decision"] == "approved"
    client.delete(f"/api/decisions/{fid}")
    assert client.get("/api/summary").json()["decided"] == 0


def test_bad_decisions_are_refused(client):
    fid = client.get("/api/findings").json()[0]["id"]
    assert client.post("/api/decisions", json={"finding_id": fid, "decision": "maybe"}).status_code == 422
    assert client.post("/api/decisions", json={"finding_id": "M9:x", "decision": "approved"}).status_code == 404
