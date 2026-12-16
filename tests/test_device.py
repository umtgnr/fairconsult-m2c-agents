"""The Device Agent finds exactly the planted D cases, each with its source records."""
import json
from pathlib import Path

import pytest
from rdflib import Graph, Namespace, RDF

from m2c.agents import device
from m2c.db import ROOT, connect, snapshot

M2C = Namespace("https://fairconsult.example/m2c#")


@pytest.fixture(scope="module")
def findings():
    return device.check(connect(), snapshot())


@pytest.fixture(scope="module")
def planted():
    data = json.loads((ROOT / "data" / "planted_findings.json").read_text(encoding="utf-8"))
    return {f["rule_id"]: f["records"] for f in data["findings"] if f["rule_id"].startswith("D")}


def test_one_finding_per_planted_case(findings, planted):
    assert sorted(f.rule_id for f in findings) == sorted(planted)


@pytest.mark.parametrize("rule", [f"D{i}" for i in range(1, 11)])
def test_finding_points_at_the_planted_records(findings, planted, rule):
    found = next(f for f in findings if f.rule_id == rule)
    for key, value in planted[rule].items():
        if key in found.records:
            assert found.records[key] == value, (rule, key)
    assert set(found.records) & set(planted[rule]), rule


def test_rule_ids_exist_in_ontology(findings):
    g = Graph().parse(ROOT / "ontology" / "m2c_ontology.ttl", format="turtle")
    ids = {str(o) for s in g.subjects(RDF.type, M2C.BusinessRule) for o in g.objects(s, M2C.ruleId)}
    assert {f.rule_id for f in findings} <= ids


def test_every_finding_says_something_and_has_a_source(findings):
    for f in findings:
        assert f.agent == "D" and f.status in {"red", "yellow", "green"} and f.records and f.text.endswith(".")


def test_thresholds_are_parameters():
    con, today = connect(), snapshot()
    assert device.d3_date_mismatch(con, today, tolerance=30) == []
    assert device.d8_certificate(con, today, days=10) == []
    assert device.d10_repeated_exchange(con, today, count=3) == []


def test_d4_is_a_note_not_a_problem(findings):
    assert next(f for f in findings if f.rule_id == "D4").status == "green"
