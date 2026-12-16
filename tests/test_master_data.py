"""The Master Data Agent finds exactly the planted M cases, each with its source records."""
import json
from pathlib import Path

import pytest
from rdflib import Graph, Namespace, RDF

from m2c.agents import master_data
from m2c.db import ROOT, connect, snapshot

M2C = Namespace("https://fairconsult.example/m2c#")


@pytest.fixture(scope="module")
def findings():
    return master_data.check(connect(), snapshot())


@pytest.fixture(scope="module")
def planted():
    data = json.loads((ROOT / "data" / "planted_findings.json").read_text(encoding="utf-8"))
    return {f["rule_id"]: f["records"] for f in data["findings"] if f["rule_id"].startswith("M")}


def test_one_finding_per_planted_case(findings, planted):
    assert sorted(f.rule_id for f in findings) == sorted(planted)


@pytest.mark.parametrize("rule", ["M1", "M2", "M3", "M4", "M5", "M6"])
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
        assert f.agent == "M" and f.status in {"red", "yellow"} and f.records and f.text.endswith(".")


def test_m3_threshold_is_a_parameter():
    con, today = connect(), snapshot()
    assert master_data.m3_duplicate_partner(con, today, threshold=1.01) == []
