"""Rule texts and labels from the ontology, for the screen and the LLM."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from rdflib import RDF, RDFS, Graph, Namespace

ROOT = Path(__file__).resolve().parents[1]
M2C = Namespace("https://fairconsult.example/m2c#")
AGENT_NAMES = {"O": "Orchestrator", "M": "Master Data Agent", "D": "Device Agent", "C": "Collections Agent"}


@lru_cache(maxsize=1)
def graph() -> Graph:
    return Graph().parse(ROOT / "ontology" / "m2c_ontology.ttl", format="turtle")


def _label(g: Graph, node, lang: str) -> str:
    return next((str(o) for o in g.objects(node, RDFS.label) if getattr(o, "language", None) == lang), "")


@lru_cache(maxsize=1)
def rules() -> dict[str, dict]:
    g = graph()
    out = {}
    for node in g.subjects(RDF.type, M2C.BusinessRule):
        rid = str(g.value(node, M2C.ruleId))
        agent = g.value(g.value(node, M2C.ownedBy), M2C.agentCode)
        threshold = g.value(node, M2C.threshold)
        out[rid] = {
            "rule_id": rid,
            "label": _label(g, node, "en"),
            "label_tr": _label(g, node, "tr"),
            "description": str(g.value(node, RDFS.comment) or ""),
            "agent": str(agent),
            "agent_name": AGENT_NAMES.get(str(agent), str(agent)),
            "threshold": float(threshold) if threshold is not None else None,
        }
    return dict(sorted(out.items(), key=lambda kv: (kv[0][0], int(kv[0][1:]))))
