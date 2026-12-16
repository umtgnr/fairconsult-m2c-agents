import { ObjectStatus } from "@ui5/webcomponents-react";
import { STATUS, KIND_LABEL } from "../api.js";

export default function FindingsTable({ rows, selectedId, onSelect }) {
  if (!rows.length) return <div className="card empty">No findings for this filter.</div>;
  return (
    <div className="card table-card">
      <table className="grid">
        <thead>
          <tr>
            <th>Status</th>
            <th>Rule</th>
            <th>Finding</th>
            <th>Records</th>
            <th>Decision</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((f) => (
            <tr key={f.id} className={f.id === selectedId ? "is-selected" : ""} onClick={() => onSelect(f.id)}
                tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onSelect(f.id)}>
              <td><ObjectStatus state={STATUS[f.status].state} showDefaultIcon>{STATUS[f.status].label}</ObjectStatus></td>
              <td className="rule-cell"><span className="rule-id">{f.rule_id}</span>{f.rule_label}<div className="muted small">{f.agent_name}</div></td>
              <td className="text-cell">{f.text}</td>
              <td>
                {Object.entries(f.records).map(([k, v]) => (
                  <span key={k} className="chip" title={KIND_LABEL[k] || k}>{v}</span>
                ))}
              </td>
              <td>
                {f.decision
                  ? <ObjectStatus state={f.decision.decision === "approved" ? "Positive" : "None"}>{f.decision.decision === "approved" ? "Approved" : "Rejected"}</ObjectStatus>
                  : <span className="muted small">open</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
