// Thin client for the M2C API (proxied to the Python server by Vite).
async function call(path, options = {}) {
  const res = await fetch(`/api${path}`, { headers: { "Content-Type": "application/json" }, ...options });
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`);
  return res.json();
}

export const api = {
  summary: () => call("/summary"),
  findings: () => call("/findings"),
  rules: () => call("/rules"),
  record: (kind, id) => call(`/records/${kind}/${encodeURIComponent(id)}`),
  decide: (findingId, decision, note) =>
    call("/decisions", { method: "POST", body: JSON.stringify({ finding_id: findingId, decision, note }) }),
  undo: (findingId) => call(`/decisions/${encodeURIComponent(findingId)}`, { method: "DELETE" }),
};

export const STATUS = {
  red: { label: "Critical", state: "Negative" },
  yellow: { label: "Review", state: "Critical" },
  grey: { label: "Data missing", state: "None" },
  green: { label: "Note", state: "Information" },
};

export const KIND_LABEL = {
  installation: "Installation", premise: "Premise", partner: "Business partner", duplicate: "Duplicate partner",
  contract: "Contract", account: "Contract account", candidate: "Candidate account", device: "Device",
  service_order: "Service order", payment: "Payment", item: "Open item", promise: "Payment promise",
  dispute: "Dispute",
};
