"""The shape every agent returns: one finding per rule hit, with its source records."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Status = Literal["red", "yellow", "grey", "green"]
SEVERITY = {"green": 0, "grey": 1, "yellow": 2, "red": 3}


@dataclass(frozen=True)
class Finding:
    rule_id: str              # must exist in the ontology as m2c:ruleId
    agent: str                # O, M, D or C
    status: Status
    text: str                 # one plain sentence for the specialist
    records: dict[str, str]   # source record IDs, e.g. {"installation": "IN00012"}
    inputs: dict[str, object] = field(default_factory=dict)  # the values the rule compared

    def as_dict(self) -> dict:
        return asdict(self)


def worst(findings: list[Finding]) -> Status:
    """O4: the status of a case is its most severe finding."""
    return max((f.status for f in findings), key=SEVERITY.__getitem__, default="green")
