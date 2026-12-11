const $ = id => document.getElementById(id);
const esc = v => String(v === null || v === undefined ? "—" : v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const money = v => v === null || v === undefined ? "Unknown" : Number(v).toFixed(2) + " €";

function render(d) {
  $("system-state").textContent = "EPOCH CYCLE VERIFIED / " + d.audit.events + " LEDGER EVENTS";
  $("stamp").textContent = "LAST SNAPSHOT " + new Date(d.captured_at).toLocaleString();
  $("updated").textContent = "CYCLE " + d.cycle_id;
  $("entities").textContent = d.totals.entities;
  $("agents").textContent = d.totals.declared_agents;
  $("services").textContent = d.totals.active_units;
  $("decisions").textContent = d.actions.length;

  const caps = d.capabilities || [];
  const covered = caps.filter(x => x.coverage === "covered").length;
  $("coverage-summary").textContent = covered + "/" + caps.length + " COVERED";
  $("capabilities").innerHTML = caps.map(x => {
    const width = x.coverage === "covered" ? 100 : x.coverage === "partial" ? 55 : 0;
    return '<div class="cap"><div class="caprow"><span class="capname">' +
      esc(x.id.replaceAll("_"," ")) + '</span><span class="state ' + esc(x.coverage) + '">' +
      esc(x.coverage.toUpperCase()) + '</span></div><div class="capmeta">PROVIDERS: ' +
      esc((x.providers || []).join(", ") || "NONE") + ' · MISSING: ' +
      esc((x.missing_capabilities || []).join(", ") || "NONE") +
      '</div><div class="bar"><i style="width:' + width + '%"></i></div></div>';
  }).join("");

  $("actions").innerHTML = d.actions.length ? d.actions.map(a =>
    '<div class="action"><strong>' + esc(a.type) + ' / ' + esc(a.severity) +
    '</strong><p>' + esc(a.subject) + ' — ' + esc(a.reason) + '</p></div>'
  ).join("") : '<div class="empty">No action proposal in this cycle.</div>';

  const gaps = d.evidence_gaps || {};
  $("gaps").innerHTML = Object.entries(gaps).map(([k,v]) =>
    '<div class="gap"><span>' + esc(k.replaceAll("_"," ")) + '</span><span>' +
    esc(Array.isArray(v) ? v.length + " unobserved" : v) + '</span></div>'
  ).join("");

  $("candidates").innerHTML = d.candidates.length ? d.candidates.map(c =>
    '<tr><td>' + esc(c.id) + '</td><td>' + esc(c.capability) +
    '</td><td><span class="pill quarantine">' + esc(c.lifecycle) +
    '</span></td><td><span class="pill ' + (c.test === "PASS" ? "pass" : c.test === "FAIL" ? "fail" : "quarantine") +
    '">' + esc(c.test) + '</span></td><td>' + esc(c.sandbox) + '</td></tr>'
  ).join("") : '<tr><td colspan="5" class="empty">No candidate yet.</td></tr>';

  $("units").innerHTML = d.units.map(u =>
    '<tr><td>' + esc(u.scope) + '</td><td>' + esc(u.unit) +
    '</td><td><span class="pill ' + (u.state === "active" ? "pass" : u.state === "failed" ? "fail" : "quarantine") +
    '">' + esc(u.state) + '</span></td><td>' + esc(u.substate) + '</td><td>' +
    (u.restarts === null ? "Unknown" : esc(u.restarts)) + '</td></tr>'
  ).join("");

  $("audit-state").textContent = d.audit.valid ? "VALID" : "BROKEN";
  $("audit-count").textContent = d.audit.events + " events";
  $("audit-head").textContent = d.audit.head;
  const asset = d.asset_audit || {};
  const ac = asset.classification_counts || {};
  const archived = asset.archived_roots || [];
  const quarantined = asset.quarantine_roots || [];
  const archivedDbOk = archived.reduce((n, r) => n + Number(r.database_integrity_counts?.ok || 0), 0);
  const archivedDbTotal = archived.reduce((n, r) => n + Number(r.totals?.database_files || 0), 0);
  const archivedRows = archived.reduce((n, r) => n + Number(r.totals?.database_rows || 0), 0);
  $("asset-audit-stamp").textContent = asset.generated_at ? "SCAN " + new Date(asset.generated_at).toLocaleString() : "AUDIT NOT RUN";
  $("asset-total").textContent = asset.total_paths ?? "—";
  $("asset-unique").textContent = asset.unique_directory_names ?? "—";
  $("asset-source").textContent = ac.SOURCE_PRESENT_UNQUALIFIED ?? "—";
  $("asset-unknown").textContent = ac.PLACEHOLDER_OR_UNKNOWN ?? "—";
  $("asset-archived").textContent = asset.archived_project_count ?? "—";
  $("asset-quarantined").textContent = asset.quarantined_project_count ?? "—";
  $("asset-archive-db").textContent = archivedDbOk + " / " + archivedDbTotal;
  $("asset-archive-note").textContent =
    archivedRows.toLocaleString() + " rows preserved across archived DBs. " +
    archivedDbOk + "/" + archivedDbTotal + " archived SQLite quick checks passed. " +
    (asset.archived_name_matches_with_current_projects || []).length +
    " archived names also exist in current roots; name overlap is not proof of duplicate content or a safe restore. " +
    "Archive and quarantine folders remain excluded from the active agent count.";
  const roots = asset.root_summaries || {};
  $("asset-roots").innerHTML = Object.entries(roots).map(([root, row]) =>
    '<tr><td>' + esc(root) + '</td><td>' + esc(row.path_count) + '</td><td>' +
    esc(Object.entries(row.classification_counts || {}).map(([k,v]) => k + ": " + v).join(" · ")) +
    '</td></tr>'
  ).join("") || '<tr><td colspan="3" class="empty">Run audit_assets.py --write.</td></tr>';

  const econ = d.economics || {};
  const revenue = econ.revenue_eur_declared ?? econ.revenue_eur ?? econ.revenue_declared_eur;
  const net = econ.net_contribution_eur_declared ?? econ.net_eur ?? econ.net_declared_eur;
  const hours = econ.hours_saved_declared ?? econ.hours_saved;
  $("revenue").textContent = money(revenue);
  $("net").textContent = money(net);
  $("hours").textContent = hours === null || hours === undefined ? "Unknown" : Number(hours).toFixed(2);
}

async function refresh() {
  $("system-state").textContent = "READING LOCAL SNAPSHOT";
  try {
    const response = await fetch("/api/state", {cache:"no-store"});
    if (!response.ok) throw new Error("API " + response.status);
    render(await response.json());
  } catch (error) {
    $("system-state").textContent = "LOCAL SNAPSHOT UNAVAILABLE";
    $("stamp").textContent = String(error);
  }
}
$("refresh").addEventListener("click", refresh);
refresh();
setInterval(refresh, 30000);
