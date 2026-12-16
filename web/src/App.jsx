import { useCallback, useEffect, useMemo, useState } from "react";
import { ShellBar, ShellBarBranding, Icon, SegmentedButton, SegmentedButtonItem, Select, Option } from "@ui5/webcomponents-react";
import { api } from "./api.js";
import KpiTiles from "./components/KpiTiles.jsx";
import FindingsTable from "./components/FindingsTable.jsx";
import DetailPanel from "./components/DetailPanel.jsx";

const STATUS_FILTERS = [
  { key: "open", text: "Open" },
  { key: "red", text: "Critical" },
  { key: "yellow", text: "Review" },
  { key: "decided", text: "Decided" },
  { key: "all", text: "All" },
];

export default function App() {
  const [summary, setSummary] = useState(null);
  const [findings, setFindings] = useState([]);
  const [rules, setRules] = useState({});
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState("open");
  const [agentFilter, setAgentFilter] = useState("all");
  const [selectedId, setSelectedId] = useState(null);

  const load = useCallback(async () => {
    try {
      const [s, f] = await Promise.all([api.summary(), api.findings()]);
      setSummary(s);
      setFindings(f);
      setError(null);
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    load();
    api.rules().then(setRules).catch(() => {});
  }, [load]);

  const agents = useMemo(() => [...new Map(findings.map((f) => [f.agent, f.agent_name])).entries()], [findings]);
  const shown = findings.filter((f) => {
    if (agentFilter !== "all" && f.agent !== agentFilter) return false;
    if (statusFilter === "open") return !f.decision;
    if (statusFilter === "decided") return !!f.decision;
    if (statusFilter === "all") return true;
    return f.status === statusFilter && !f.decision;
  });
  const selected = findings.find((f) => f.id === selectedId) || null;

  return (
    <div className="app-shell">
      <ShellBar
        primaryTitle="M2C Intelligence"
        secondaryTitle="Meter-to-cash · synthetic data"
        branding={
          <ShellBarBranding logo={<img className="brand-logo" src="/brand/logo-light.svg" alt="FairConsult 24|7" />}>
            M2C Intelligence
          </ShellBarBranding>
        }
      />
      <div className="app-row">
        <nav className="app-nav" aria-label="Main">
          <button className="app-nav-item is-on" aria-current="page">
            <Icon name="inspection" />
            <span>Findings</span>
          </button>
        </nav>
        <main className="app-main">
          <div className="page">
            <header className="page-head">
              <div>
                <h1>Findings</h1>
                <div className="muted small">
                  {summary ? `Data as of ${summary.snapshot} · ${summary.total} findings · ${summary.decided} decided` : "Loading…"}
                </div>
              </div>
            </header>
            {error && <div className="error">The agents could not be reached: {error}</div>}
            <KpiTiles summary={summary} findings={findings} rules={rules} />
            <div className="filters">
              <SegmentedButton onSelectionChange={(e) => setStatusFilter(e.detail.selectedItems[0].dataset.key)}>
                {STATUS_FILTERS.map((s) => (
                  <SegmentedButtonItem key={s.key} data-key={s.key} selected={statusFilter === s.key}>
                    {s.text}
                  </SegmentedButtonItem>
                ))}
              </SegmentedButton>
              <Select onChange={(e) => setAgentFilter(e.detail.selectedOption.dataset.key)} className="agent-select">
                <Option data-key="all" selected={agentFilter === "all"}>All agents</Option>
                {agents.map(([code, name]) => (
                  <Option key={code} data-key={code} selected={agentFilter === code}>{name}</Option>
                ))}
              </Select>
              <span className="muted small">{shown.length} shown</span>
            </div>
            <FindingsTable rows={shown} selectedId={selectedId} onSelect={setSelectedId} />
          </div>
        </main>
        {selected && (
          <DetailPanel
            finding={selected}
            rule={rules[selected.rule_id]}
            onClose={() => setSelectedId(null)}
            onChanged={load}
          />
        )}
      </div>
    </div>
  );
}
