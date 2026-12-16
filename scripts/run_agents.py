"""Run the agents over the data set and print what they found.

Usage: uv run python scripts/run_agents.py [--json data/findings.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from m2c.agents import device, master_data  # noqa: E402
from m2c.db import ROOT, connect, snapshot  # noqa: E402

AGENTS = {"Master Data Agent": master_data, "Device Agent": device}
MARK = {"red": "RED   ", "yellow": "YELLOW", "grey": "GREY  ", "green": "GREEN "}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", type=Path, default=ROOT / "data" / "findings.json")
    args = ap.parse_args()
    today = snapshot()
    con = connect()
    everything = []
    for name, agent in AGENTS.items():
        findings = agent.check(con, today)
        everything += findings
        print(f"\n{name} · data as of {today} · {len(findings)} findings")
        for f in findings:
            print(f"  {MARK[f.status]} {f.rule_id:<3} {f.text}")
    args.json.write_text(json.dumps([f.as_dict() for f in everything], indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    print(f"\nwrote {args.json}")


if __name__ == "__main__":
    main()
