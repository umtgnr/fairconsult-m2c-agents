"""Synthetic meter-to-cash data for the POC.

Builds a clean base of business partners, installations, contracts, meters, reads, bills and
payments, then plants one case per phase-1 rule on purpose. Every planted case is written to
data/planted_findings.json with its rule ID and the record IDs it touches; the agents' tests use
that list as the expected result.

Usage: uv run python scripts/generate_data.py [--partners 200] [--seed 7] [--out data/m2c.db]
No real customer data is used; names and addresses are generated.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = date(2026, 12, 8)  # "today" of the data set
BASE_START = date(2025, 12, 1)

SCHEMA = """
CREATE TABLE business_partner (bp_id TEXT PRIMARY KEY, name TEXT, street TEXT, city TEXT, zip TEXT,
  tax_id TEXT, customer_type TEXT, protected INTEGER);
CREATE TABLE premise (premise_id TEXT PRIMARY KEY, street TEXT, city TEXT, zip TEXT);
CREATE TABLE installation (inst_id TEXT PRIMARY KEY, premise_id TEXT, street TEXT, rate_category TEXT);
CREATE TABLE contract_account (ca_id TEXT PRIMARY KEY, bp_id TEXT, dunning_proc TEXT, payment_terms TEXT,
  closed INTEGER);
CREATE TABLE contract (contract_id TEXT PRIMARY KEY, inst_id TEXT, bp_id TEXT, ca_id TEXT, valid_from TEXT,
  valid_to TEXT);
CREATE TABLE device (device_id TEXT PRIMARY KEY, serial TEXT, registers INTEGER, cert_expiry TEXT);
CREATE TABLE device_history (dh_id TEXT PRIMARY KEY, inst_id TEXT, device_id TEXT, installed_on TEXT,
  removed_on TEXT);
CREATE TABLE service_order (so_id TEXT PRIMARY KEY, inst_id TEXT, type TEXT, status TEXT, planned_date TEXT,
  done_date TEXT, old_serial TEXT, new_serial TEXT);
CREATE TABLE meter_read (read_id TEXT PRIMARY KEY, device_id TEXT, inst_id TEXT, read_date TEXT, value REAL,
  reason TEXT, estimated INTEGER);
CREATE TABLE billing_doc (bill_id TEXT PRIMARY KEY, inst_id TEXT, ca_id TEXT, period_end TEXT, kwh REAL,
  amount REAL, status TEXT, estimated INTEGER);
CREATE TABLE open_item (item_id TEXT PRIMARY KEY, ca_id TEXT, bill_id TEXT, amount REAL, due_date TEXT,
  open_amount REAL);
CREATE TABLE payment (pay_id TEXT PRIMARY KEY, ca_id TEXT, amount REAL, pay_date TEXT, payer_name TEXT,
  reference TEXT);
CREATE TABLE dunning (dun_id TEXT PRIMARY KEY, ca_id TEXT, level INTEGER, notice_date TEXT);
CREATE TABLE payment_promise (promise_id TEXT PRIMARY KEY, ca_id TEXT, valid_to TEXT);
CREATE TABLE dispute (dispute_id TEXT PRIMARY KEY, bill_id TEXT, amount REAL, status TEXT);
"""

FIRST = ["Maria", "James", "Linda", "Robert", "Ana", "David", "Grace", "Daniel", "Sofia", "Kevin",
         "Emily", "Luis", "Hannah", "Victor", "Chloe", "Samuel", "Nora", "Oscar", "Paula", "Ethan"]
LAST = ["Garcia", "Nguyen", "Smith", "Lopez", "Kim", "Patel", "Brown", "Martinez", "Chen", "Davis",
        "Hernandez", "Wilson", "Lee", "Anderson", "Rivera", "Thomas", "Moore", "Flores", "Clark", "Young"]
STREETS = ["Oak Ave", "Maple St", "Mission Rd", "Palm Dr", "Cedar Ln", "Sunset Blvd", "Vista Way",
           "Harbor St", "Canyon Rd", "Willow Ct"]
CITIES = [("Irvine", "92614"), ("Tustin", "92780"), ("Santa Ana", "92701"), ("Orange", "92866")]
RATES = {"RES": ["R-RES-1", "R-RES-TOU"], "COM": ["C-COM-1", "C-COM-TOU"]}
PRICE = {"R-RES-1": 0.32, "R-RES-TOU": 0.35, "C-COM-1": 0.28, "C-COM-TOU": 0.30}


def registers_for(rate: str) -> int:
    return 2 if rate.endswith("TOU") else 1


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


@dataclass
class Data:
    rows: dict[str, list[tuple]] = field(default_factory=dict)
    planted: list[dict] = field(default_factory=list)

    def add(self, table: str, *values) -> None:
        self.rows.setdefault(table, []).append(values)

    def plant(self, rule_id: str, note: str, **records: str) -> None:
        self.planted.append({"rule_id": rule_id, "note": note, "records": records})


class Builder:
    def __init__(self, partners: int, seed: int):
        self.rnd = random.Random(seed)
        self.n = partners
        self.d = Data()
        self.counter: dict[str, int] = {}
        self.serials: set[str] = set()

    def next_id(self, prefix: str) -> str:
        self.counter[prefix] = self.counter.get(prefix, 0) + 1
        return f"{prefix}{self.counter[prefix]:05d}"

    def serial(self) -> str:
        while True:
            s = f"SN{self.rnd.randint(10_000_000, 99_999_999)}"
            if s not in self.serials:
                self.serials.add(s)
                return s

    # ---------- clean base
    def customer(self, ctype: str | None = None) -> dict:
        r = self.rnd
        ctype = ctype or ("RES" if r.random() < 0.85 else "COM")
        name = f"{r.choice(FIRST)} {r.choice(LAST)}" if ctype == "RES" else f"{r.choice(LAST)} {r.choice(['Dental', 'Market', 'Bakery', 'Auto', 'Studio'])} LLC"
        city, zipc = r.choice(CITIES)
        street = f"{r.randint(100, 9999)} {r.choice(STREETS)}"
        bp, prem, inst, ca, con = (self.next_id(p) for p in ("BP", "PR", "IN", "CA", "CO"))
        rate = r.choice(RATES[ctype])
        self.d.add("business_partner", bp, name, street, city, zipc, f"TX{r.randint(1_000_000, 9_999_999)}", ctype, 0)
        self.d.add("premise", prem, street, city, zipc)
        self.d.add("installation", inst, prem, street, rate)
        self.d.add("contract_account", ca, bp, "STD", "NET14", 0)
        self.d.add("contract", con, inst, bp, ca, iso(BASE_START), None)
        dev = self.next_id("DV")
        self.d.add("device", dev, self.serial(), registers_for(rate), iso(date(2031, 6, 30)))
        self.d.add("device_history", self.next_id("DH"), inst, dev, iso(BASE_START), None)
        c = dict(bp=bp, premise=prem, inst=inst, ca=ca, contract=con, device=dev, rate=rate, name=name,
                 ctype=ctype, bills=[])
        self.reads_and_bills(c, dev, BASE_START, SNAPSHOT)
        return c

    def reads_and_bills(self, c: dict, dev: str, start: date, end: date, estimated_after: date | None = None,
                        jump_at: date | None = None) -> None:
        r = self.rnd
        value = float(r.randint(1_000, 20_000))
        self.d.add("meter_read", self.next_id("MR"), dev, c["inst"], iso(start), value, "INITIAL", 0)
        month = start
        while True:
            month = (month.replace(day=1) + timedelta(days=32)).replace(day=1)
            if month > end:
                break
            kwh = r.randint(350, 900) if c["ctype"] == "RES" else r.randint(1_500, 4_000)
            if jump_at and month >= jump_at:
                kwh *= 4
            value += kwh
            est = int(bool(estimated_after and month > estimated_after))
            self.d.add("meter_read", self.next_id("MR"), dev, c["inst"], iso(month), value, "PERIODIC", est)
            bill = self.next_id("BD")
            amount = round(kwh * PRICE[c["rate"]], 2)
            self.d.add("billing_doc", bill, c["inst"], c["ca"], iso(month), kwh, amount, "BILLED", est)
            due = month + timedelta(days=14)
            paid = due < SNAPSHOT - timedelta(days=20) or r.random() < 0.6
            item = self.next_id("OI")
            self.d.add("open_item", item, c["ca"], bill, amount, iso(due), 0.0 if paid else amount)
            if paid:
                self.d.add("payment", self.next_id("PY"), c["ca"], amount, iso(due - timedelta(days=r.randint(0, 10))),
                           c["name"], c["ca"])
            c["bills"].append(dict(bill=bill, item=item, amount=amount, due=due, paid=paid, est=est))

    def overdue(self, c: dict, months: int, level: int) -> list[str]:
        """Mark the last `months` bills of a customer unpaid and past due; add a dunning notice."""
        items = []
        for b in c["bills"][-months:]:
            b["paid"] = False
            items.append(b["item"])
        self.d.rows["open_item"] = [
            (i, ca, bill, amt, due, amt if i in items else op) for (i, ca, bill, amt, due, op) in self.d.rows["open_item"]]
        self.d.rows["payment"] = [p for p in self.d.rows["payment"]
                                  if not (p[1] == c["ca"] and any(p[2] == b["amount"] for b in c["bills"][-months:]))]
        if level:
            dun = self.next_id("DN")
            self.d.add("dunning", dun, c["ca"], level, iso(SNAPSHOT - timedelta(days=12)))
            return items + [dun]
        return items

    # ---------- planted cases, one per rule
    def plant_all(self, pool: list[dict]) -> None:
        p = iter(pool)
        d = self.d

        c = next(p)  # M1 installation with active contract, no device
        d.rows["device_history"] = [h for h in d.rows["device_history"] if h[1] != c["inst"]]
        d.rows["meter_read"] = [m for m in d.rows["meter_read"] if m[2] != c["inst"]]
        d.plant("M1", "Active contract, no installed meter", installation=c["inst"], contract=c["contract"])

        c = next(p)  # M2 consumption without contract
        d.rows["contract"] = [k for k in d.rows["contract"] if k[0] != c["contract"]]
        d.plant("M2", "Reads continue after the contract was removed", installation=c["inst"], device=c["device"])

        c = next(p)  # M3 duplicate partner
        dup = self.next_id("BP")
        orig = next(b for b in d.rows["business_partner"] if b[0] == c["bp"])
        d.add("business_partner", dup, orig[1].upper(), orig[2], orig[3], orig[4], orig[5], orig[6], 0)
        d.plant("M3", "Same name, address and tax ID as another partner", partner=c["bp"], duplicate=dup)

        c = next(p)  # M4 address mismatch
        d.rows["installation"] = [(i, pr, "1 Wrong Way" if i == c["inst"] else st, rc)
                                  for (i, pr, st, rc) in d.rows["installation"]]
        d.plant("M4", "Installation street differs from its premise", installation=c["inst"], premise=c["premise"])

        c = next(p)  # M5 residential partner on a commercial rate
        if c["ctype"] == "RES":
            d.rows["installation"] = [(i, pr, st, "C-COM-1" if i == c["inst"] else rc)
                                      for (i, pr, st, rc) in d.rows["installation"]]
        else:
            d.rows["installation"] = [(i, pr, st, "R-RES-1" if i == c["inst"] else rc)
                                      for (i, pr, st, rc) in d.rows["installation"]]
        d.plant("M5", "Rate category does not fit the customer type", installation=c["inst"], partner=c["bp"])

        c = next(p)  # M6 missing dunning procedure
        d.rows["contract_account"] = [(a, bp, None if a == c["ca"] else dp, pt, cl)
                                      for (a, bp, dp, pt, cl) in d.rows["contract_account"]]
        d.plant("M6", "Contract account without dunning procedure", account=c["ca"])

        c = next(p)  # D1 closed exchange order, no exchange in device history
        so = self.next_id("SO")
        old = next(x for x in d.rows["device"] if x[0] == c["device"])[1]
        d.add("service_order", so, c["inst"], "EXCHANGE", "CLOSED", iso(date(2026, 10, 20)), iso(date(2026, 10, 21)),
              old, self.serial())
        d.plant("D1", "Exchange order closed, device history unchanged", service_order=so, installation=c["inst"])

        c = next(p)  # D2 serial on the order differs from the device record
        so = self.next_id("SO")
        new_dev, new_serial = self.exchange(c, date(2026, 9, 15))
        d.add("service_order", so, c["inst"], "EXCHANGE", "CLOSED", iso(date(2026, 9, 15)), iso(date(2026, 9, 15)),
              next(x for x in d.rows["device"] if x[0] == c["device"])[1], self.serial())
        d.plant("D2", "Serial on the order is not the installed device's serial", service_order=so, device=new_dev)

        c = next(p)  # D3 date mismatch
        so = self.next_id("SO")
        new_dev, new_serial = self.exchange(c, date(2026, 8, 20))
        d.add("service_order", so, c["inst"], "EXCHANGE", "CLOSED", iso(date(2026, 8, 12)), iso(date(2026, 8, 12)),
              next(x for x in d.rows["device"] if x[0] == c["device"])[1], new_serial)
        d.plant("D3", "Order done on 2026-08-12, device history says 2026-08-20", service_order=so, device=new_dev)

        c = next(p)  # D4 consumption jump explained by an exchange (no finding, a note)
        new_dev, new_serial = self.exchange(c, date(2026, 7, 1), jump=True)
        d.plant("D4", "Consumption x4 from the month the meter was exchanged", installation=c["inst"], device=new_dev)

        c = next(p)  # D5 removed meter without final read
        new_dev, _ = self.exchange(c, date(2026, 6, 10), final_read=False)
        d.plant("D5", "Removed meter has no final read", device=c["device"], installation=c["inst"])

        c = next(p)  # D6 installed meter without initial read
        new_dev, _ = self.exchange(c, date(2026, 5, 5), initial_read=False)
        d.plant("D6", "Installed meter has no initial read", device=new_dev, installation=c["inst"])

        c = next(p)  # D7 single-register meter on a time-of-use rate
        tou = "R-RES-TOU" if c["ctype"] == "RES" else "C-COM-TOU"
        d.rows["installation"] = [(i, pr, st, tou if i == c["inst"] else rc) for (i, pr, st, rc) in d.rows["installation"]]
        d.rows["device"] = [(x, s, 1 if x == c["device"] else rg, ce) for (x, s, rg, ce) in d.rows["device"]]
        d.plant("D7", "Time-of-use rate, single-register meter", installation=c["inst"], device=c["device"])

        c = next(p)  # D8 certificate expires within 90 days
        d.rows["device"] = [(x, s, rg, iso(SNAPSHOT + timedelta(days=40)) if x == c["device"] else ce)
                            for (x, s, rg, ce) in d.rows["device"]]
        d.plant("D8", "Calibration certificate expires in 40 days", device=c["device"])

        c = next(p)  # D9 overdue exchange order, installation billed on estimates
        so = self.next_id("SO")
        d.add("service_order", so, c["inst"], "EXCHANGE", "OPEN", iso(date(2026, 9, 30)), None,
              next(x for x in d.rows["device"] if x[0] == c["device"])[1], None)
        est_bills = [b["bill"] for b in c["bills"] if b["due"] > date(2026, 10, 14)]
        d.rows["billing_doc"] = [(b, i, ca, pe, k, a, st, 1 if b in est_bills else e)
                                 for (b, i, ca, pe, k, a, st, e) in d.rows["billing_doc"]]
        d.plant("D9", "Exchange planned for 2026-09-30 still open; bills since then estimated", service_order=so,
                installation=c["inst"])

        c = next(p)  # D10 two exchanges within 12 months
        self.exchange(c, date(2026, 3, 1))
        dev2, _ = self.exchange(c, date(2026, 9, 1), from_device=self.last_new_device)
        d.plant("D10", "Two exchanges in 2026 at the same installation", installation=c["inst"])

        c = next(p)  # C1 overdue, next dunning step
        recs = self.overdue(c, 2, 1)
        d.plant("C1", "Two bills overdue, dunning level 1", account=c["ca"], items=",".join(recs))

        c = next(p)  # C2 protected customer, overdue
        d.rows["business_partner"] = [(b, n, s, ci, z, t, ct, 1 if b == c["bp"] else pr)
                                      for (b, n, s, ci, z, t, ct, pr) in d.rows["business_partner"]]
        self.overdue(c, 3, 2)
        d.plant("C2", "Protected customer at dunning level 2", account=c["ca"], partner=c["bp"])

        c = next(p)  # C4 payment arrives while a disconnection is open
        self.overdue(c, 3, 3)
        so = self.next_id("SO")
        d.add("service_order", so, c["inst"], "DISCONNECT", "OPEN", iso(SNAPSHOT + timedelta(days=2)), None, None, None)
        pay = self.next_id("PY")
        d.add("payment", pay, c["ca"], round(sum(b["amount"] for b in c["bills"][-3:]), 2), iso(SNAPSHOT - timedelta(days=1)),
              c["name"], c["ca"])
        d.plant("C4", "Full payment received, disconnection still open", service_order=so, payment=pay)

        c = next(p)  # C5 valid payment promise
        self.overdue(c, 2, 1)
        pr = self.next_id("PP")
        d.add("payment_promise", pr, c["ca"], iso(SNAPSHOT + timedelta(days=20)))
        d.plant("C5", "Overdue but under a valid payment promise", account=c["ca"], promise=pr)

        c = next(p)  # C6 open dispute on an overdue bill
        self.overdue(c, 1, 1)
        disp = self.next_id("DP")
        d.add("dispute", disp, c["bills"][-1]["bill"], c["bills"][-1]["amount"], "OPEN")
        d.plant("C6", "The only overdue bill is disputed", account=c["ca"], dispute=disp)

        # C7: overdue debt from estimated bills at the D9 installation (open device finding there)
        d9 = next(x for x in d.planted if x["rule_id"] == "D9")
        inst = d9["records"]["installation"]
        ca = next(k[3] for k in d.rows["contract"] if k[1] == inst)
        est_items = [o for o in d.rows["open_item"]
                     if o[1] == ca and any(b[0] == o[2] and b[7] == 1 for b in d.rows["billing_doc"])]
        ids = {o[0] for o in est_items}
        d.rows["open_item"] = [(i, a, b, amt, due, amt if i in ids else op) for (i, a, b, amt, due, op) in d.rows["open_item"]]
        dun = self.next_id("DN")
        d.add("dunning", dun, ca, 3, iso(SNAPSHOT - timedelta(days=5)))
        d.plant("C7", "Debt from estimated bills where an exchange is overdue (D9)", account=ca, installation=inst)

        c = next(p)  # C8 overdue below the minimum amount
        self.overdue(c, 1, 1)
        small = 18.40
        d.rows["open_item"] = [(i, a, b, amt, due, small if i == c["bills"][-1]["item"] else op)
                               for (i, a, b, amt, due, op) in d.rows["open_item"]]
        d.plant("C8", "Only $18.40 overdue", account=c["ca"])

        c = next(p)  # C9 disconnection planned on a weekend
        self.overdue(c, 3, 3)
        sat = SNAPSHOT + timedelta(days=(5 - SNAPSHOT.weekday()) % 7 or 7)
        so = self.next_id("SO")
        d.add("service_order", so, c["inst"], "DISCONNECT", "OPEN", iso(sat), None, None, None)
        d.plant("C9", f"Disconnection planned for Saturday {sat.isoformat()}", service_order=so)

        c = next(p)  # C10 disconnection overdue
        self.overdue(c, 3, 3)
        so = self.next_id("SO")
        d.add("service_order", so, c["inst"], "DISCONNECT", "OPEN", iso(SNAPSHOT - timedelta(days=12)), None, None, None)
        d.plant("C10", "Approved disconnection 12 days past its date", service_order=so)

        c = next(p)  # C11 reconnection overdue after payment
        so = self.next_id("SO")
        d.add("service_order", so, c["inst"], "RECONNECT", "OPEN", iso(SNAPSHOT - timedelta(days=3)), None, None, None)
        d.plant("C11", "Reconnection 3 days past its date", service_order=so)

        c = next(p)  # C12 unmatched payment from a known payer name
        pay = self.next_id("PY")
        d.add("payment", pay, None, c["bills"][-1]["amount"], iso(SNAPSHOT - timedelta(days=4)), c["name"], "INV ???")
        d.plant("C12", "Payment with unreadable reference; amount and name fit one account", payment=pay,
                candidate=c["ca"])

        c = next(p)  # C13 closed account with a credit balance
        d.rows["contract_account"] = [(a, bp, dp, pt, 1 if a == c["ca"] else cl) for (a, bp, dp, pt, cl) in d.rows["contract_account"]]
        d.rows["contract"] = [(k, i, b, a, f, iso(date(2026, 10, 31)) if k == c["contract"] else t)
                              for (k, i, b, a, f, t) in d.rows["contract"]]
        d.rows["meter_read"] = [m for m in d.rows["meter_read"] if not (m[2] == c["inst"] and m[3] > "2026-10-31")]
        credit = self.next_id("OI")
        d.add("open_item", credit, c["ca"], None, -42.75, iso(date(2026, 11, 14)), -42.75)
        d.plant("C13", "Closed account holds a $42.75 credit", account=c["ca"], item=credit)

    last_new_device: str = ""

    def exchange(self, c: dict, on: date, jump: bool = False, final_read: bool = True, initial_read: bool = True,
                 from_device: str | None = None) -> tuple[str, str]:
        """Exchange the customer's meter on `on`: close the old history row, install a new device."""
        d = self.d
        old = from_device or c["device"]
        d.rows["device_history"] = [(h, i, dv, ins, iso(on) if (i == c["inst"] and dv == old and rem is None) else rem)
                                    for (h, i, dv, ins, rem) in d.rows["device_history"]]
        new = self.next_id("DV")
        serial = self.serial()
        d.add("device", new, serial, registers_for(c["rate"]), iso(date(2032, 6, 30)))
        d.add("device_history", self.next_id("DH"), c["inst"], new, iso(on), None)
        later = [m for m in d.rows["meter_read"] if m[2] == c["inst"] and m[3] > iso(on)]
        d.rows["meter_read"] = [(m[0], new, *m[2:]) if m in later else m for m in d.rows["meter_read"]]
        if final_read:
            d.add("meter_read", self.next_id("MR"), old, c["inst"], iso(on), 0.0, "FINAL", 0)
        if initial_read:
            d.add("meter_read", self.next_id("MR"), new, c["inst"], iso(on), 0.0, "INITIAL", 0)
        if jump:
            d.rows["meter_read"] = [(m[0], m[1], m[2], m[3], m[4] * (1 + 3 * (m[3] >= iso(on))), m[5], m[6])
                                    if (m[2] == c["inst"] and m[5] == "PERIODIC") else m for m in d.rows["meter_read"]]
            d.rows["billing_doc"] = [(b, i, ca, pe, k * 4, round(a * 4, 2), st, e) if (i == c["inst"] and pe >= iso(on)) else
                                     (b, i, ca, pe, k, a, st, e) for (b, i, ca, pe, k, a, st, e) in d.rows["billing_doc"]]
        self.last_new_device = new
        return new, serial

    def build(self) -> Data:
        customers = [self.customer() for _ in range(self.n)]
        pool = customers[: len(customers) // 4]  # planted cases sit among the first quarter, the rest stays clean
        self.rnd.shuffle(pool)
        self.plant_all(pool)
        return self.d


def write(data: Data, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    con = sqlite3.connect(out)
    con.executescript(SCHEMA)
    for table, rows in data.rows.items():
        if rows:
            marks = ",".join("?" * len(rows[0]))
            con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
    con.commit()
    con.close()
    (out.parent / "planted_findings.json").write_text(
        json.dumps({"snapshot": SNAPSHOT.isoformat(), "findings": data.planted}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--partners", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "m2c.db")
    args = ap.parse_args()
    if args.partners < 120:
        raise SystemExit("--partners must be at least 120 so every planted case gets its own customer")
    data = Builder(args.partners, args.seed).build()
    write(data, args.out)
    counts = {t: len(r) for t, r in data.rows.items()}
    print(f"wrote {args.out} · {len(data.planted)} planted cases · " + ", ".join(f"{t} {n}" for t, n in counts.items()))


if __name__ == "__main__":
    main()
