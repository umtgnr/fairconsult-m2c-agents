"""The ontology parses, every rule is complete and rule IDs match the blueprint."""
import re
from pathlib import Path

from rdflib import OWL, RDF, RDFS, Graph, Namespace

ROOT = Path(__file__).resolve().parents[1]
M2C = Namespace("https://fairconsult.example/m2c#")

EXPECTED = (
    [f"O{i}" for i in range(1, 6)]
    + [f"M{i}" for i in range(1, 7)]
    + [f"D{i}" for i in range(1, 11)]
    + [f"C{i}" for i in range(1, 14)]
)


def load() -> Graph:
    g = Graph()
    g.parse(ROOT / "ontology" / "m2c_ontology.ttl", format="turtle")
    return g


def rule_ids(g: Graph) -> list[str]:
    return [str(o) for s in g.subjects(RDF.type, M2C.BusinessRule) for o in g.objects(s, M2C.ruleId)]


def test_ontology_parses_with_classes():
    g = load()
    assert len(set(g.subjects(RDF.type, OWL.Class))) == 20


def test_every_expected_rule_exists_once():
    ids = rule_ids(load())
    assert sorted(ids) == sorted(EXPECTED)


def test_every_rule_has_label_comment_and_owner():
    g = load()
    for rule in g.subjects(RDF.type, M2C.BusinessRule):
        assert g.value(rule, RDFS.comment) is not None, rule
        assert len(list(g.objects(rule, RDFS.label))) == 2, rule  # en + tr
        owner = g.value(rule, M2C.ownedBy)
        assert owner is not None and (owner, RDF.type, M2C.Agent) in g, rule


def test_blueprint_lists_the_same_rules():
    text = (ROOT / "docs" / "BLUEPRINT.md").read_text(encoding="utf-8")
    in_tables = set(re.findall(r"^\| ([OMDC]\d{1,2}) ", text, flags=re.M))
    assert in_tables == set(EXPECTED)
