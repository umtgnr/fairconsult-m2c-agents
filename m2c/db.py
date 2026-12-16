"""Read-only access to the synthetic M2C data set."""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "m2c.db"


def connect(path: Path = DB) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def snapshot(path: Path = DB) -> date:
    """The 'today' of the data set, written by the generator next to the database."""
    meta = json.loads((path.parent / "planted_findings.json").read_text(encoding="utf-8"))
    return date.fromisoformat(meta["snapshot"])
