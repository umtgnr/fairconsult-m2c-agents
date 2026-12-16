import { Icon } from "@ui5/webcomponents-react";

const AGENTS = [
  { code: "M", name: "Master Data Agent", icon: "database" },
  { code: "D", name: "Device Agent", icon: "machine" },
  { code: "C", name: "Collections Agent", icon: "lead" },
];

export default function KpiTiles({ summary, findings, rules }) {
  const open = summary?.by_status || {};
  const rulesOf = (code) => Object.values(rules).filter((r) => r.agent === code).length;
  const foundBy = (code) => findings.filter((f) => f.agent === code).length;
  const live = new Set(findings.map((f) => f.agent));
  return (
    <section className="kpis" aria-label="Summary">
      <div className="kpi is-red">
        <div className="kpi-label">Critical</div>
        <div className="kpi-value">{open.red ?? 0}</div>
        <div className="kpi-sub">revenue at risk, open</div>
      </div>
      <div className="kpi is-yellow">
        <div className="kpi-label">Review</div>
        <div className="kpi-value">{open.yellow ?? 0}</div>
        <div className="kpi-sub">data to correct, open</div>
      </div>
      <div className="kpi">
        <div className="kpi-label">Decided</div>
        <div className="kpi-value">{summary?.decided ?? 0}</div>
        <div className="kpi-sub">of {summary?.total ?? 0} findings</div>
      </div>
      <div className="kpi kpi-agents">
        <div className="kpi-label">Agents</div>
        {AGENTS.map((a) => (
          <div key={a.code} className={`agent-row${live.has(a.code) ? "" : " is-planned"}`}>
            <Icon name={a.icon} />
            <span className="agent-name">{a.name}</span>
            <span className="agent-meta">
              {live.has(a.code) ? `${foundBy(a.code)} findings · ${rulesOf(a.code)} rules` : `planned · ${rulesOf(a.code)} rules`}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}
