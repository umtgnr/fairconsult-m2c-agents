"""Master Data Agent (M): breaks in the business partner, installation, device and contract chain.

Each rule is a plain function over the read-only database and returns findings with the record
IDs it is based on. Thresholds are parameters (blueprint §4.2).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from difflib import SequenceMatcher

from m2c.findings import Finding

AGENT = "M"
NAME_SIMILARITY = 0.9  # M3: name similarity at or above this, with the same address and tax ID
RATE_PREFIX = {"RES": "R-", "COM": "C-"}  # M5: rate category family per customer type


def m1_installation_without_device(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT c.contract_id, c.inst_id FROM contract c
           WHERE (c.valid_to IS NULL OR c.valid_to >= ?)
             AND NOT EXISTS (SELECT 1 FROM device_history h
                             WHERE h.inst_id = c.inst_id AND h.removed_on IS NULL)
           ORDER BY c.inst_id""", (today.isoformat(),)).fetchall()
    return [Finding("M1", AGENT, "red",
                    f"Installation {r['inst_id']} has an active contract but no installed meter; it cannot be billed.",
                    {"installation": r["inst_id"], "contract": r["contract_id"]})
            for r in rows]


def m2_consumption_without_contract(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT m.inst_id, COUNT(*) AS reads, MIN(m.read_date) AS first_read, MAX(m.read_date) AS last_read
           FROM meter_read m
           WHERE NOT EXISTS (SELECT 1 FROM contract c WHERE c.inst_id = m.inst_id
                             AND c.valid_from <= m.read_date
                             AND (c.valid_to IS NULL OR c.valid_to >= m.read_date))
           GROUP BY m.inst_id ORDER BY m.inst_id""").fetchall()
    return [Finding("M2", AGENT, "red",
                    f"Installation {r['inst_id']} has {r['reads']} meter reads without a contract "
                    f"({r['first_read']} to {r['last_read']}); this consumption is not billed.",
                    {"installation": r["inst_id"]},
                    {"reads": r["reads"], "first_read": r["first_read"], "last_read": r["last_read"]})
            for r in rows]


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def m3_duplicate_partner(con: sqlite3.Connection, today: date, threshold: float = NAME_SIMILARITY) -> list[Finding]:
    partners = con.execute(
        "SELECT bp_id, name, street, zip, tax_id FROM business_partner ORDER BY bp_id").fetchall()
    groups: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
    for p in partners:  # compare only partners at the same address with the same tax ID
        groups.setdefault((_norm(p["street"]), p["zip"], p["tax_id"]), []).append(p)
    out = []
    for group in groups.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                score = SequenceMatcher(None, _norm(a["name"]), _norm(b["name"])).ratio()
                if score >= threshold:
                    out.append(Finding(
                        "M3", AGENT, "yellow",
                        f"Business partners {a['bp_id']} and {b['bp_id']} look like the same customer "
                        f"(same address and tax ID, name similarity {score:.0%}); review a merge.",
                        {"partner": a["bp_id"], "duplicate": b["bp_id"]},
                        {"name_similarity": round(score, 3), "threshold": threshold}))
    return out


def m4_address_mismatch(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT i.inst_id, i.premise_id, i.street AS inst_street, p.street AS premise_street
           FROM installation i JOIN premise p ON p.premise_id = i.premise_id
           ORDER BY i.inst_id""").fetchall()
    return [Finding("M4", AGENT, "yellow",
                    f"Installation {r['inst_id']} says '{r['inst_street']}', its premise {r['premise_id']} "
                    f"says '{r['premise_street']}'.",
                    {"installation": r["inst_id"], "premise": r["premise_id"]},
                    {"installation_street": r["inst_street"], "premise_street": r["premise_street"]})
            for r in rows if _norm(r["inst_street"]) != _norm(r["premise_street"])]


def m5_rate_category(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT i.inst_id, i.rate_category, b.bp_id, b.customer_type
           FROM contract c JOIN installation i ON i.inst_id = c.inst_id
           JOIN business_partner b ON b.bp_id = c.bp_id
           WHERE c.valid_to IS NULL OR c.valid_to >= ?
           ORDER BY i.inst_id""", (today.isoformat(),)).fetchall()
    out = []
    for r in rows:
        family = RATE_PREFIX.get(r["customer_type"])
        if family and not r["rate_category"].startswith(family):
            out.append(Finding(
                "M5", AGENT, "yellow",
                f"Installation {r['inst_id']} is on rate {r['rate_category']} but its customer {r['bp_id']} "
                f"is {'residential' if r['customer_type'] == 'RES' else 'commercial'}.",
                {"installation": r["inst_id"], "partner": r["bp_id"]},
                {"rate_category": r["rate_category"], "customer_type": r["customer_type"]}))
    return out


def m6_missing_account_settings(con: sqlite3.Connection, today: date) -> list[Finding]:
    rows = con.execute(
        """SELECT ca_id, dunning_proc, payment_terms FROM contract_account
           WHERE closed = 0 AND (dunning_proc IS NULL OR payment_terms IS NULL)
           ORDER BY ca_id""").fetchall()
    out = []
    for r in rows:
        missing = [n for n, v in (("dunning procedure", r["dunning_proc"]), ("payment terms", r["payment_terms"])) if not v]
        out.append(Finding("M6", AGENT, "yellow",
                           f"Contract account {r['ca_id']} has no {' and no '.join(missing)}; "
                           "collection steps will not run for it.",
                           {"account": r["ca_id"]}, {"missing": missing}))
    return out


RULES = [m1_installation_without_device, m2_consumption_without_contract, m3_duplicate_partner,
         m4_address_mismatch, m5_rate_category, m6_missing_account_settings]


def check(con: sqlite3.Connection, today: date) -> list[Finding]:
    """Run every master data rule over the whole data set."""
    return [f for rule in RULES for f in rule(con, today)]
