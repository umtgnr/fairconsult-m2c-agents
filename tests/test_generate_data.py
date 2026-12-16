"""The synthetic data set builds, is reproducible and carries one planted case per rule."""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from rdflib import Graph, Namespace, RDF

ROOT = Path(__file__).resolve().parents[1]
M2C = Namespace("https://fairconsult.example/m2c#")


def build(tmp: Path, seed: int = 7) -> tuple[sqlite3.Connection, dict]:
    out = tmp / "m2c.db"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_data.py"), "--out", str(out), "--seed", str(seed)],
                   check=True, capture_output=True)
    return sqlite3.connect(out), json.loads((tmp / "planted_findings.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    return build(tmp_path_factory.mktemp("d"))


def ontology_rule_ids() -> set[str]:
    g = Graph().parse(ROOT / "ontology" / "m2c_ontology.ttl", format="turtle")
    return {str(o) for s in g.subjects(RDF.type, M2C.BusinessRule) for o in g.objects(s, M2C.ruleId)}


def test_same_seed_same_data(tmp_path, data):
    _, planted = data
    _, again = build(tmp_path)
    assert again == planted


def test_planted_rules_exist_in_ontology_and_are_unique(data):
    _, planted = data
    ids = [f["rule_id"] for f in planted["findings"]]
    assert len(ids) == len(set(ids))
    assert set(ids) <= ontology_rule_ids()


def test_every_data_rule_has_a_planted_case(data):
    """O rules are orchestration and C3 is a workflow step: no data case needed."""
    _, planted = data
    wanted = ontology_rule_ids() - {f"O{i}" for i in range(1, 6)} - {"C3"}
    assert {f["rule_id"] for f in planted["findings"]} == wanted


def one(con, sql, *args):
    return con.execute(sql, args).fetchall()


def case(planted, rule):
    return next(f["records"] for f in planted["findings"] if f["rule_id"] == rule)


def test_m1_installation_without_device(data):
    con, planted = data
    found = {r[0] for r in one(con, """SELECT c.inst_id FROM contract c WHERE c.valid_to IS NULL AND NOT EXISTS
        (SELECT 1 FROM device_history h WHERE h.inst_id = c.inst_id AND h.removed_on IS NULL)""")}
    assert found == {case(planted, "M1")["installation"]}


def test_m2_reads_without_contract(data):
    con, planted = data
    found = {r[0] for r in one(con, """SELECT DISTINCT m.inst_id FROM meter_read m WHERE NOT EXISTS
        (SELECT 1 FROM contract c WHERE c.inst_id = m.inst_id)""")}
    assert found == {case(planted, "M2")["installation"]}


def test_m6_account_without_dunning_procedure(data):
    con, planted = data
    found = {r[0] for r in one(con, "SELECT ca_id FROM contract_account WHERE dunning_proc IS NULL OR payment_terms IS NULL")}
    assert found == {case(planted, "M6")["account"]}


def test_d7_tou_rate_single_register(data):
    con, planted = data
    found = {r[0] for r in one(con, """SELECT i.inst_id FROM installation i JOIN device_history h ON h.inst_id = i.inst_id
        AND h.removed_on IS NULL JOIN device d ON d.device_id = h.device_id
        WHERE i.rate_category LIKE '%TOU' AND d.registers = 1""")}
    assert found == {case(planted, "D7")["installation"]}


def test_d8_certificate_expiring(data):
    con, planted = data
    snap = planted["snapshot"]
    found = {r[0] for r in one(con, "SELECT device_id FROM device WHERE cert_expiry <= date(?, '+90 day')", snap)}
    assert found == {case(planted, "D8")["device"]}


def test_c12_unmatched_payment(data):
    con, planted = data
    found = {r[0] for r in one(con, "SELECT pay_id FROM payment WHERE ca_id IS NULL")}
    assert found == {case(planted, "C12")["payment"]}


def test_c13_credit_on_closed_account(data):
    con, planted = data
    found = {r[0] for r in one(con, """SELECT DISTINCT o.ca_id FROM open_item o JOIN contract_account a ON a.ca_id = o.ca_id
        WHERE a.closed = 1 AND o.open_amount < 0""")}
    assert found == {case(planted, "C13")["account"]}
