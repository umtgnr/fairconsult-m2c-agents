"""HTTP API for the M2C screen. Read-only over the data set; decisions go to the POC's own log.

Run: uv run uvicorn m2c.api:app --port 8010
"""
from __future__ import annotations

import sqlite3
from collections import Counter

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from m2c import decisions, ontology
from m2c.agents import device, master_data
from m2c.db import connect, snapshot
from m2c.findings import Finding

app = FastAPI(title="FairConsult M2C Agents")
AGENTS = [master_data, device]

# record kind -> (table, key column, title)
RECORDS = {
    "installation": ("installation", "inst_id", "Installation"),
    "premise": ("premise", "premise_id", "Premise"),
    "partner": ("business_partner", "bp_id", "Business partner"),
    "duplicate": ("business_partner", "bp_id", "Business partner"),
    "contract": ("contract", "contract_id", "Contract"),
    "account": ("contract_account", "ca_id", "Contract account"),
    "candidate": ("contract_account", "ca_id", "Contract account"),
    "device": ("device", "device_id", "Device"),
    "service_order": ("service_order", "so_id", "Service order"),
    "payment": ("payment", "pay_id", "Payment"),
    "item": ("open_item", "item_id", "Open item"),
    "promise": ("payment_promise", "promise_id", "Payment promise"),
    "dispute": ("dispute", "dispute_id", "Dispute"),
}


def finding_id(f: Finding) -> str:
    return f.rule_id + ":" + "|".join(f"{k}={v}" for k, v in sorted(f.records.items()))


def run_agents() -> list[Finding]:
    con = connect()
    today = snapshot()
    return [f for agent in AGENTS for f in agent.check(con, today)]


def present(f: Finding, decided: dict[str, dict]) -> dict:
    rule = ontology.rules().get(f.rule_id, {})
    fid = finding_id(f)
    return {"id": fid, **f.as_dict(), "rule_label": rule.get("label", f.rule_id),
            "agent_name": rule.get("agent_name", f.agent), "decision": decided.get(fid)}


@app.get("/api/summary")
def summary() -> dict:
    findings = run_agents()
    decided = decisions.all_decisions()
    open_ = [f for f in findings if finding_id(f) not in decided]
    return {
        "snapshot": snapshot().isoformat(),
        "total": len(findings),
        "open": len(open_),
        "decided": len(findings) - len(open_),
        "by_status": dict(Counter(f.status for f in open_)),
        "by_agent": dict(Counter(f.agent for f in findings)),
    }


@app.get("/api/findings")
def findings() -> list[dict]:
    decided = decisions.all_decisions()
    return [present(f, decided) for f in run_agents()]


@app.get("/api/rules")
def rules() -> dict:
    return ontology.rules()


def _row(con: sqlite3.Connection, table: str, key: str, value: str) -> dict | None:
    r = con.execute(f"SELECT * FROM {table} WHERE {key} = ?", (value,)).fetchone()
    return dict(r) if r else None


@app.get("/api/records/{kind}/{record_id}")
def record(kind: str, record_id: str) -> dict:
    if kind not in RECORDS:
        raise HTTPException(404, f"unknown record kind {kind}")
    table, key, title = RECORDS[kind]
    con = connect()
    row = _row(con, table, key, record_id)
    if row is None:
        return {"kind": kind, "id": record_id, "title": title, "fields": None, "related": [], "reads": []}
    related, reads = [], []
    if table == "installation":
        prem = _row(con, "premise", "premise_id", row["premise_id"])
        if prem:
            related.append({"kind": "premise", "id": prem["premise_id"], "label": f"{prem['street']}, {prem['city']}"})
        for c in con.execute("SELECT * FROM contract WHERE inst_id = ? ORDER BY valid_from", (record_id,)):
            bp = _row(con, "business_partner", "bp_id", c["bp_id"])
            related.append({"kind": "contract", "id": c["contract_id"],
                            "label": f"{c['valid_from']} – {c['valid_to'] or 'open'}"})
            if bp:
                related.append({"kind": "partner", "id": bp["bp_id"], "label": bp["name"]})
            related.append({"kind": "account", "id": c["ca_id"], "label": "contract account"})
        for h in con.execute("""SELECT h.*, d.serial FROM device_history h JOIN device d ON d.device_id = h.device_id
                                WHERE h.inst_id = ? ORDER BY h.installed_on""", (record_id,)):
            related.append({"kind": "device", "id": h["device_id"],
                            "label": f"{h['serial']} · {h['installed_on']} – {h['removed_on'] or 'installed'}"})
        reads = [dict(r) for r in con.execute(
            """SELECT read_date, value, reason, estimated, device_id FROM meter_read WHERE inst_id = ?
               ORDER BY read_date DESC LIMIT 6""", (record_id,))]
    elif table == "business_partner":
        for c in con.execute("SELECT * FROM contract WHERE bp_id = ?", (record_id,)):
            related.append({"kind": "installation", "id": c["inst_id"], "label": "installation"})
            related.append({"kind": "account", "id": c["ca_id"], "label": "contract account"})
    elif table == "contract_account":
        bp = _row(con, "business_partner", "bp_id", row["bp_id"])
        if bp:
            related.append({"kind": "partner", "id": bp["bp_id"], "label": bp["name"]})
        bal = con.execute("SELECT ROUND(SUM(open_amount), 2) FROM open_item WHERE ca_id = ?", (record_id,)).fetchone()[0]
        row["open_balance"] = bal or 0.0
    elif table == "service_order":
        related.append({"kind": "installation", "id": row["inst_id"], "label": "installation"})
        for serial in (row["old_serial"], row["new_serial"]):
            d = con.execute("SELECT device_id FROM device WHERE serial = ?", (serial,)).fetchone() if serial else None
            if d:
                related.append({"kind": "device", "id": d["device_id"], "label": f"serial {serial}"})
            elif serial:
                related.append({"kind": "device", "id": serial, "label": "serial not in the system"})
    elif table == "device":
        for h in con.execute("SELECT * FROM device_history WHERE device_id = ?", (record_id,)):
            related.append({"kind": "installation", "id": h["inst_id"],
                            "label": f"{h['installed_on']} – {h['removed_on'] or 'installed'}"})
        reads = [dict(r) for r in con.execute(
            """SELECT read_date, value, reason, estimated, device_id FROM meter_read WHERE device_id = ?
               ORDER BY read_date DESC LIMIT 6""", (record_id,))]
    return {"kind": kind, "id": record_id, "title": title, "fields": row, "related": related, "reads": reads}


class DecisionIn(BaseModel):
    finding_id: str
    decision: str
    note: str = ""


@app.post("/api/decisions")
def decide(body: DecisionIn) -> dict:
    if body.finding_id not in {finding_id(f) for f in run_agents()}:
        raise HTTPException(404, "no such finding")
    try:
        return decisions.record(body.finding_id, body.decision, body.note)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.delete("/api/decisions/{fid:path}")
def undo(fid: str) -> dict:
    decisions.undo(fid)
    return {"finding_id": fid, "decision": None}
