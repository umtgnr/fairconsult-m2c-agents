# FairConsult M2C Agents

Agentic AI for the utilities meter-to-cash process on SAP S/4HANA Utilities. Proof of concept on synthetic data.

## Start (Windows)

Double-click `Demo-Baslat.bat`. It installs what is missing, builds the test data on first run, starts the API
(port 8010) and opens the screen at http://localhost:5190. Node.js and uv must be installed.

## By hand

```
uv sync
uv run python scripts/generate_data.py      # data/m2c.db + data/planted_findings.json
uv run uvicorn m2c.api:app --port 8010      # API
cd web && npm install && npm run dev        # screen on http://localhost:5190
uv run pytest                               # tests
uv run python scripts/run_agents.py         # findings as a text report
```

The project blueprint is `docs/BLUEPRINT.md`.
