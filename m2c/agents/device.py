"""Device Agent (D): meter exchanges, reads around them, register fit and certificates.

Each rule is a plain function over the read-only database and returns findings with the record
IDs it is based on. Thresholds are parameters (blueprint §4.3).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from statistics import median

from m2c.findings import Finding

AGENT = "D"
MATCH_WINDOW_DAYS = 30   # D1–D3: a device history row this close to the order belongs to it
DATE_TOLERANCE_DAYS = 1  # D3
JUMP_FACTOR = 2.5        # D4: monthly consumption at least this many times the earlier median
CERT_WARNING_DAYS = 90   # D8
REPEAT_COUNT = 2         # D10: exchanges within REPEAT_WINDOW_DAYS
REPEAT_WINDOW_DAYS = 365


def _d(text: str) -> date:
    return date.fromisoformat(text)


def _closed_exchanges(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute("""SELECT * FROM service_order WHERE type = 'EXCHANGE' AND status = 'CLOSED'
                          ORDER BY so_id""").fetchall()


def _history_near(con: sqlite3.Connection, inst: str, day: date, window: int) -> sqlite3.Row | None:
    """The device that went in at this installation closest to `day`, within the window."""
    rows = con.execute("""SELECT h.*, d.serial FROM device_history h JOIN device d ON d.device_id = h.device_id
                          WHERE h.inst_id = ?""", (inst,)).fetchall()
    near = [r for r in rows if abs((_d(r["installed_on"]) - day).days) <= window and _d(r["installed_on"]) > _first_install(rows)]
    return min(near, key=lambda r: abs((_d(r["installed_on"]) - day).days), default=None)


def _first_install(rows: list[sqlite3.Row]) -> date:
    return min(_d(r["installed_on"]) for r in rows) if rows else date.min


def d1_unprocessed_exchange(con: sqlite3.Connection, today: date, window: int = MATCH_WINDOW_DAYS) -> list[Finding]:
    out = []
    for so in _closed_exchanges(con):
        if _history_near(con, so["inst_id"], _d(so["done_date"]), window) is None:
            out.append(Finding(
                "D1", AGENT, "red",
                f"Exchange order {so['so_id']} was closed on {so['done_date']}, but the device history of "
                f"installation {so['inst_id']} shows no exchange; bills still use the old meter.",
                {"service_order": so["so_id"], "installation": so["inst_id"]},
                {"done_date": so["done_date"], "old_serial": so["old_serial"], "new_serial": so["new_serial"],
                 "window_days": window}))
    return out


def d2_serial_mismatch(con: sqlite3.Connection, today: date, window: int = MATCH_WINDOW_DAYS) -> list[Finding]:
    out = []
    for so in _closed_exchanges(con):
        h = _history_near(con, so["inst_id"], _d(so["done_date"]), window)
        if h is not None and so["new_serial"] and h["serial"] != so["new_serial"]:
            out.append(Finding(
                "D2", AGENT, "yellow",
                f"Exchange order {so['so_id']} installed meter {so['new_serial']}, but device {h['device_id']} "
                f"in the system has serial {h['serial']}.",
                {"service_order": so["so_id"], "device": h["device_id"]},
                {"order_serial": so["new_serial"], "device_serial": h["serial"]}))
    return out


def d3_date_mismatch(con: sqlite3.Connection, today: date, window: int = MATCH_WINDOW_DAYS,
                     tolerance: int = DATE_TOLERANCE_DAYS) -> list[Finding]:
    out = []
    for so in _closed_exchanges(con):
        h = _history_near(con, so["inst_id"], _d(so["done_date"]), window)
        if h is None:
            continue
        gap = abs((_d(h["installed_on"]) - _d(so["done_date"])).days)
        if gap > tolerance:
            out.append(Finding(
                "D3", AGENT, "yellow",
                f"Exchange order {so['so_id']} was done on {so['done_date']}, the device history says "
                f"{h['installed_on']} ({gap} days apart); consumption is split at the wrong date.",
                {"service_order": so["so_id"], "device": h["device_id"]},
                {"order_date": so["done_date"], "history_date": h["installed_on"], "days_apart": gap,
                 "tolerance_days": tolerance}))
    return out


def d4_explained_jump(con: sqlite3.Connection, today: date, factor: float = JUMP_FACTOR) -> list[Finding]:
    exchanges: dict[str, list[sqlite3.Row]] = {}
    for h in con.execute("SELECT * FROM device_history ORDER BY installed_on"):
        exchanges.setdefault(h["inst_id"], []).append(h)
    out = []
    for inst, hist in exchanges.items():
        first = _d(hist[0]["installed_on"])
        swaps = [h for h in hist if _d(h["installed_on"]) > first]
        if not swaps:
            continue
        bills = con.execute("SELECT period_end, kwh FROM billing_doc WHERE inst_id = ? ORDER BY period_end",
                            (inst,)).fetchall()
        for i, b in enumerate(bills[3:], start=3):
            base = median(x["kwh"] for x in bills[:i])
            month = _d(b["period_end"])
            swap = next((h for h in swaps if month - timedelta(days=31) <= _d(h["installed_on"]) <= month), None)
            if base and b["kwh"] >= factor * base and swap is not None:
                out.append(Finding(
                    "D4", AGENT, "green",
                    f"Consumption at installation {inst} rose to {b['kwh']:,.0f} kWh in the period ending "
                    f"{b['period_end']} ({b['kwh'] / base:.1f}× the earlier median); meter {swap['device_id']} "
                    f"was installed on {swap['installed_on']}, which explains the jump. Check the new meter's "
                    "multiplier before treating it as real consumption.",
                    {"installation": inst, "device": swap["device_id"]},
                    {"kwh": b["kwh"], "earlier_median_kwh": base, "factor": factor}))
                break
    return out


def d5_missing_final_read(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT h.* FROM device_history h WHERE h.removed_on IS NOT NULL AND NOT EXISTS
             (SELECT 1 FROM meter_read m WHERE m.device_id = h.device_id AND m.reason = 'FINAL'
              AND m.read_date = h.removed_on)
           ORDER BY h.inst_id""").fetchall()
    return [Finding("D5", AGENT, "red",
                    f"Meter {r['device_id']} was removed from installation {r['inst_id']} on {r['removed_on']} "
                    "without a final read; the billing period cannot be closed.",
                    {"device": r["device_id"], "installation": r["inst_id"]}, {"removed_on": r["removed_on"]})
            for r in rows]


def d6_missing_initial_read(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT h.* FROM device_history h WHERE NOT EXISTS
             (SELECT 1 FROM meter_read m WHERE m.device_id = h.device_id AND m.reason = 'INITIAL'
              AND m.read_date = h.installed_on)
           ORDER BY h.inst_id""").fetchall()
    return [Finding("D6", AGENT, "red",
                    f"Meter {r['device_id']} was installed at {r['inst_id']} on {r['installed_on']} without an "
                    "initial read; its first bill has no starting value.",
                    {"device": r["device_id"], "installation": r["inst_id"]}, {"installed_on": r["installed_on"]})
            for r in rows]


def d7_register_fit(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT i.inst_id, i.rate_category, d.device_id, d.registers FROM installation i
           JOIN device_history h ON h.inst_id = i.inst_id AND h.removed_on IS NULL
           JOIN device d ON d.device_id = h.device_id
           WHERE i.rate_category LIKE '%TOU' AND d.registers < 2 ORDER BY i.inst_id""").fetchall()
    return [Finding("D7", AGENT, "yellow",
                    f"Installation {r['inst_id']} is on time-of-use rate {r['rate_category']}, but meter "
                    f"{r['device_id']} has {r['registers']} register; peak and off-peak cannot be billed apart.",
                    {"installation": r["inst_id"], "device": r["device_id"]},
                    {"rate_category": r["rate_category"], "registers": r["registers"], "required": 2})
            for r in rows]


def d8_certificate(con: sqlite3.Connection, today: date, days: int = CERT_WARNING_DAYS) -> list[Finding]:
    limit = (today + timedelta(days=days)).isoformat()
    rows = con.execute(
        """SELECT d.device_id, d.cert_expiry, h.inst_id FROM device d
           JOIN device_history h ON h.device_id = d.device_id AND h.removed_on IS NULL
           WHERE d.cert_expiry <= ? ORDER BY d.cert_expiry""", (limit,)).fetchall()
    out = []
    for r in rows:
        left = (_d(r["cert_expiry"]) - today).days
        when = f"expires in {left} days ({r['cert_expiry']})" if left >= 0 else f"expired on {r['cert_expiry']}"
        out.append(Finding("D8", AGENT, "yellow",
                           f"The calibration certificate of meter {r['device_id']} at {r['inst_id']} {when}; "
                           "add it to the periodic exchange list.",
                           {"device": r["device_id"], "installation": r["inst_id"]},
                           {"cert_expiry": r["cert_expiry"], "days_left": left, "warning_days": days}))
    return out


def d9_overdue_exchange(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT so.*, (SELECT COUNT(*) FROM billing_doc b WHERE b.inst_id = so.inst_id AND b.estimated = 1
                          AND b.period_end >= so.planned_date) AS estimated_bills
           FROM service_order so
           WHERE so.type = 'EXCHANGE' AND so.status = 'OPEN' AND so.planned_date < ?
           ORDER BY so.planned_date""", (today.isoformat(),)).fetchall()
    return [Finding("D9", AGENT, "yellow",
                    f"Exchange order {r['so_id']} was planned for {r['planned_date']} and is still open; "
                    f"installation {r['inst_id']} has been billed on {r['estimated_bills']} estimated reads since. "
                    "Raise its priority.",
                    {"service_order": r["so_id"], "installation": r["inst_id"]},
                    {"planned_date": r["planned_date"], "days_late": (today - _d(r["planned_date"])).days,
                     "estimated_bills": r["estimated_bills"]})
            for r in rows if r["estimated_bills"] > 0]


def d10_repeated_exchange(con: sqlite3.Connection, today: date, count: int = REPEAT_COUNT,
                          window: int = REPEAT_WINDOW_DAYS) -> list[Finding]:
    since = today - timedelta(days=window)
    hist: dict[str, list[sqlite3.Row]] = {}
    for h in con.execute("SELECT * FROM device_history ORDER BY installed_on"):
        hist.setdefault(h["inst_id"], []).append(h)
    out = []
    for inst, rows in sorted(hist.items()):
        first = _d(rows[0]["installed_on"])
        swaps = [r for r in rows if _d(r["installed_on"]) > first and _d(r["installed_on"]) >= since]
        if len(swaps) >= count:
            out.append(Finding("D10", AGENT, "yellow",
                               f"Installation {inst} had {len(swaps)} meter exchanges in the last 12 months "
                               f"({', '.join(r['installed_on'] for r in swaps)}); look for the root cause.",
                               {"installation": inst},
                               {"exchanges": [r["installed_on"] for r in swaps], "count": count, "window_days": window}))
    return out


RULES = [d1_unprocessed_exchange, d2_serial_mismatch, d3_date_mismatch, d4_explained_jump, d5_missing_final_read,
         d6_missing_initial_read, d7_register_fit, d8_certificate, d9_overdue_exchange, d10_repeated_exchange]


def check(con: sqlite3.Connection, today: date) -> list[Finding]:
    """Run every device rule over the whole data set."""
    return [f for rule in RULES for f in rule(con, today)]
