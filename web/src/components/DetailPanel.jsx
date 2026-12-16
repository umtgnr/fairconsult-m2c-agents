import { useEffect, useState } from "react";
import { Button, ObjectStatus, TextArea, Icon } from "@ui5/webcomponents-react";
import { api, STATUS, KIND_LABEL } from "../api.js";

// fields worth showing per record kind, in reading order (the rest stays out of the panel)
const FIELDS = {
  installation: ["rate_category", "street", "premise_id"],
  premise: ["street", "city", "zip"],
  business_partner: ["name", "customer_type", "street", "city", "tax_id", "protected"],
  contract: ["inst_id", "bp_id", "ca_id", "valid_from", "valid_to"],
  contract_account: ["bp_id", "dunning_proc", "payment_terms", "open_balance", "closed"],
  device: ["serial", "registers", "cert_expiry"],
  service_order: ["type", "status", "inst_id", "planned_date", "done_date", "old_serial", "new_serial"],
};
const TABLE_OF = {
  installation: "installation", premise: "premise", partner: "business_partner", duplicate: "business_partner",
  contract: "contract", account: "contract_account", candidate: "contract_account", device: "device",
  service_order: "service_order",
};
const NICE = {
  rate_category: "Rate category", street: "Street", premise_id: "Premise", city: "City", zip: "ZIP", name: "Name",
  customer_type: "Customer type", tax_id: "Tax ID", protected: "Protected", inst_id: "Installation", bp_id: "Partner",
  ca_id: "Contract account", valid_from: "Valid from", valid_to: "Valid to", dunning_proc: "Dunning procedure",
  payment_terms: "Payment terms", open_balance: "Open balance", closed: "Closed", serial: "Serial number",
  registers: "Registers", cert_expiry: "Certificate expires", type: "Type", status: "Status",
  planned_date: "Planned", done_date: "Done", old_serial: "Old serial", new_serial: "New serial",
};

function show(key, value) {
  if (key === "valid_to" && !value) return "open";
  if (value === null || value === undefined || value === "") return <span className="missing">empty</span>;
  if (key === "protected" || key === "closed") return value ? "yes" : "no";
  if (key === "customer_type") return value === "RES" ? "Residential" : "Commercial";
  if (key === "open_balance") return `$${Number(value).toFixed(2)}`;
  return String(value);
}

function RecordCard({ kind, id, onOpen }) {
  const [rec, setRec] = useState(null);
  useEffect(() => {
    let alive = true;
    api.record(kind, id).then((r) => alive && setRec(r)).catch(() => alive && setRec({ fields: null }));
    return () => { alive = false; };
  }, [kind, id]);
  const keys = FIELDS[TABLE_OF[kind]] || (rec?.fields ? Object.keys(rec.fields).slice(1, 7) : []);
  return (
    <div className="rec">
      <div className="rec-head">
        <span className="rec-kind">{KIND_LABEL[kind] || kind}</span>
        <span className="rec-id">{id}</span>
      </div>
      {!rec && <div className="muted small">Loading…</div>}
      {rec && rec.fields === null && <div className="missing small">Record not found in the data set.</div>}
      {rec?.fields && (
        <dl className="rec-fields">
          {keys.map((k) => (
            <div key={k}><dt>{NICE[k] || k}</dt><dd>{show(k, rec.fields[k])}</dd></div>
          ))}
        </dl>
      )}
      {rec?.related?.length > 0 && (
        <div className="rec-related">
          {rec.related.map((r, i) => (
            <button key={`${r.kind}-${r.id}-${i}`} className="chip chip-link" onClick={() => onOpen(r.kind, r.id)}
                    title={`Open ${KIND_LABEL[r.kind] || r.kind} ${r.id}`}>
              {KIND_LABEL[r.kind] || r.kind} {r.id}<span className="chip-note">{r.label}</span>
            </button>
          ))}
        </div>
      )}
      {rec?.reads?.length > 0 && (
        <table className="reads">
          <thead><tr><th>Read</th><th>Value</th><th>Reason</th><th>Device</th></tr></thead>
          <tbody>
            {rec.reads.map((r, i) => (
              <tr key={i}>
                <td>{r.read_date}</td>
                <td>{Number(r.value).toLocaleString("en-US")}{r.estimated ? <span className="est">est.</span> : null}</td>
                <td>{r.reason.toLowerCase()}</td>
                <td>{r.device_id}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

export default function DetailPanel({ finding, rule, onClose, onChanged }) {
  const [extra, setExtra] = useState([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setExtra([]); setNote(""); }, [finding.id]);

  const open = (kind, id) => setExtra((xs) => (xs.some((x) => x.id === id) || Object.values(finding.records).includes(id)
    ? xs : [...xs, { kind, id }]));
  const decide = async (decision) => {
    setBusy(true);
    try { await api.decide(finding.id, decision, note); await onChanged(); } finally { setBusy(false); }
  };
  const undo = async () => {
    setBusy(true);
    try { await api.undo(finding.id); await onChanged(); } finally { setBusy(false); }
  };
  const inputs = Object.entries(finding.inputs || {});

  return (
    <aside className="detail" aria-label="Finding details">
      <div className="detail-head">
        <div>
          <div className="muted small">{finding.agent_name} · {finding.rule_id}</div>
          <h2>{finding.rule_label}</h2>
          <ObjectStatus state={STATUS[finding.status].state} showDefaultIcon>{STATUS[finding.status].label}</ObjectStatus>
        </div>
        <Button icon="decline" design="Transparent" tooltip="Close" onClick={onClose} />
      </div>
      <div className="detail-body">
        <p className="finding-text">{finding.text}</p>

        <section className="why">
          <div className="section-title"><Icon name="hint" /> Why</div>
          <p>{rule?.description || "Rule text not found in the ontology."}</p>
          {inputs.length > 0 && (
            <dl className="rec-fields">
              {inputs.map(([k, v]) => (
                <div key={k}><dt>{k.replaceAll("_", " ")}</dt><dd>{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>
              ))}
            </dl>
          )}
        </section>

        <div className="section-title"><Icon name="chain-link" /> Source records</div>
        {Object.entries(finding.records).map(([kind, id]) => <RecordCard key={`${kind}-${id}`} kind={kind} id={id} onOpen={open} />)}
        {extra.map((x) => <RecordCard key={`x-${x.kind}-${x.id}`} kind={x.kind} id={x.id} onOpen={open} />)}
      </div>

      <div className="detail-foot">
        {finding.decision ? (
          <div className="decided">
            <span>
              <b>{finding.decision.decision === "approved" ? "Approved" : "Rejected"}</b>
              {finding.decision.note ? ` · ${finding.decision.note}` : ""}
            </span>
            <Button design="Transparent" icon="undo" disabled={busy} onClick={undo}>Undo</Button>
          </div>
        ) : (
          <>
            <TextArea placeholder="Note for the decision (optional)" rows={2} value={note}
                      onInput={(e) => setNote(e.target.value)} />
            <div className="foot-buttons">
              <Button design="Negative" disabled={busy} onClick={() => decide("rejected")}>Reject</Button>
              <Button design="Emphasized" disabled={busy} onClick={() => decide("approved")}>Approve</Button>
            </div>
            <div className="muted small">The decision is logged in this demo only; nothing is written to SAP.</div>
          </>
        )}
      </div>
    </aside>
  );
}
