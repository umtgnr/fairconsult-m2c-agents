"""The POC's own decision log (data/runtime.db). Nothing is written to SAP or to the data set."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from m2c.db import ROOT

SCHEMA = """CREATE TABLE IF NOT EXISTS decision (
  finding_id TEXT PRIMARY KEY, decision TEXT NOT NULL, note TEXT, decided_at TEXT NOT NULL)"""
CHOICES = {"approved", "rejected"}


def path() -> Path:
    return Path(os.environ.get("M2C_RUNTIME_DB", ROOT / "data" / "runtime.db"))


def _con() -> sqlite3.Connection:
    con = sqlite3.connect(path())
    con.row_factory = sqlite3.Row
    con.execute(SCHEMA)
    return con


def all_decisions() -> dict[str, dict]:
    with _con() as con:
        return {r["finding_id"]: dict(r) for r in con.execute("SELECT * FROM decision")}


def record(finding_id: str, decision: str, note: str = "") -> dict:
    if decision not in CHOICES:
        raise ValueError(f"decision must be one of {sorted(CHOICES)}")
    row = {"finding_id": finding_id, "decision": decision, "note": note.strip(),
           "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with _con() as con:
        con.execute("INSERT OR REPLACE INTO decision VALUES (:finding_id, :decision, :note, :decided_at)", row)
    return row


def undo(finding_id: str) -> None:
    with _con() as con:
        con.execute("DELETE FROM decision WHERE finding_id = ?", (finding_id,))
