"use strict";

const $ = selector => document.querySelector(selector);
const work = $("#workspace");
const state = { page: "plan", campaign: "DS01", catalog: null, generation: 0, objective: "Conversions", channelObjective: "" };
const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const e = value => String(value ?? "").replace(/[&<>"']/g, character => entities[character]);
const round = (value, digits = 0) => new Intl.NumberFormat("en", {
  maximumFractionDigits: digits, minimumFractionDigits: digits,
}).format(value);
const money = (value, currency) => `${e(currency)} ${round(value / 100, value % 100 ? 2 : 0)}`;
const pct = value => value == null ? "n/a" : `${round(100 * value, 1)}%`;
const delta = value => value == null ? "n/a" : `${value > 0 ? "+" : ""}${pct(value)}`;
const pill = (text, tone = "") => `<span class="pill ${e(tone)}">${e(text)}</span>`;
const fact = (label, value) => `<div class="fact"><span>${e(label)}</span><strong>${value}</strong></div>`;
const list = values => `<ul>${values.map(item => `<li>${item}</li>`).join("")}</ul>`;
const metrics = line => line.kpi === "Video completion rate" ? pct(line.actual) : decimal(line.actual);
const decimal = value => value == null ? "n/a"
  : round(value, Math.abs(value) < 1 ? 4 : 2);

async function api(path, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
  return data;
}

function notice(text = "", error = false) {
  const node = $("#notice");
  node.hidden = !text;
  node.textContent = text;
  node.classList.toggle("error", error);
}

function sourceLink(caseId, file) {
  const endpoint = `/api/source/${encodeURIComponent(caseId)}/${encodeURIComponent(file)}`;
  return `<a href="${endpoint}">${e(file)}</a>`;
}

function sources(caseId, entries) {
  return `<div class="source-list">${list(entries.map(item => `${sourceLink(caseId, item.file)} &middot; ${e(item.detail)}`))}</div>`;
}

function sourceItems(entries) {
  return `<div class="source-list">${list(entries.map(item => `${e(item.campaign)} &middot; ${sourceLink(item.campaign, item.file)} &middot; ${e(item.detail)}`))}</div>`;
}

const statusTone = status => status === "Meeting target" ? "ok"
  : ["Below target", "Insufficient evidence"].includes(status) ? "warn" : "bad";

function renderChannelMix() {
  const catalog = state.catalog.channels;
  const option = (value, label = value) => `<option value="${e(value)}">${e(label)}</option>`;
  work.innerHTML = `<div class="grid">
    <article class="card">
      <p class="eyebrow">01 &middot; Brief intake</p><h2>Channel mix brief</h2>
      <p class="muted">Split a budget across DV360 and social platforms, using observed performance from
        ${state.catalog.campaigns.length} DV360 and ${state.catalog.social_count} social campaigns.</p>
      <form class="form-grid" id="mix-form">
        <label>Objective<select name="objective" id="objective">${Object.keys(catalog.objectives).map(name => option(name)).join("")}</select></label>
        <div class="form-row"><label>Primary KPI<select name="kpi" id="kpi"></select></label>
          <label>KPI target<input name="target" id="target" type="number" min="0.0001" step="any" required></label></div>
        <div class="form-row"><label>Market<select name="market">${option("", "Not specified")}${catalog.markets.map(m => option(m)).join("")}</select></label>
          <label>Currency<select name="currency">${catalog.currencies.map(c => option(c)).join("")}</select></label></div>
        <div class="form-row"><label>Budget ceiling<input name="budget" type="number" min="0.01" step="0.01" value="1000000" required></label>
          <label>Max share per channel (%)<input name="max_share" type="number" min="20" max="100" step="1" value="60" required></label></div>
        <fieldset class="checks" id="exclusions"></fieldset>
        <button class="button" type="submit">Recommend channel mix</button>
      </form>
    </article>
    <article class="card" id="channel-mix" aria-live="polite">
      <p class="eyebrow">02 &middot; Channel mix</p><h2>Preparing recommendation</h2>
    </article>
  </div><div id="channel-details"></div>`;
  const form = $("#mix-form");
  const objective = $("#objective");
  const kpi = $("#kpi");
  objective.value = state.objective;
  const syncTarget = () => { $("#target").value = catalog.objectives[objective.value].targets[kpi.value] ?? ""; };
  const syncObjective = () => {
    const spec = catalog.objectives[objective.value];
    kpi.innerHTML = spec.kpis.map(name => option(name)).join("");
    syncTarget();
    $("#exclusions").innerHTML = `<legend>Exclude channels (optional)</legend>${spec.channels.map(channel =>
      `<label><input type="checkbox" name="excluded" value="${e(channel)}"> ${e(channel)}</label>`).join("")}`;
  };
  const inputs = () => {
    const data = new FormData(form);
    return {
      objective: data.get("objective"), kpi: data.get("kpi"), target: data.get("target"), market: data.get("market"),
      currency: data.get("currency"), budget: data.get("budget"), max_share: data.get("max_share"),
      excluded: data.getAll("excluded"),
    };
  };
  const generate = async () => {
    const ticket = state.generation;
    const button = form.querySelector("button");
    notice();
    button.disabled = true;
    try {
      const body = inputs();
      const plan = await api("/api/channel-plan", body);
      if (ticket === state.generation) updateChannelMix(plan, body);
    } catch (error) {
      if (ticket !== state.generation) return;
      $("#channel-mix").innerHTML = `<p class="eyebrow">02 &middot; Channel mix</p><h2>No plan generated</h2>
        <p>Correct the brief inputs to continue.</p>`;
      $("#channel-details").replaceChildren();
      notice(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
  objective.addEventListener("change", () => { state.objective = objective.value; syncObjective(); generate(); });
  kpi.addEventListener("change", () => { syncTarget(); generate(); });
  form.addEventListener("submit", event => { event.preventDefault(); generate(); });
  syncObjective();
  generate();
}

function updateChannelMix(plan, body) {
  const currency = plan.currency;
  const projection = row => row.projection == null
    ? `<span class="muted">Not projected</span><small>No evidence line measures ${e(plan.kpi)} in the same unit.</small>`
    : `~${round(row.projection.value)} ${e(row.projection.unit)}<small>at ${plan.kpi === "ROAS" ? `ROAS ${decimal(row.projection.rate)}`
      : `${e(currency)} ${decimal(row.projection.rate)} ${e(plan.kpi)}`} (target / observed index)</small>`;
  $("#channel-mix").innerHTML = `<p class="eyebrow">02 &middot; Channel mix</p>
    <h2>${e(plan.objective)} &middot; ${e(plan.kpi)} mix</h2>
    <div class="facts">${fact("Recommended allocation", money(plan.total_cents, currency))}
      ${fact("Submitted ceiling", money(plan.ceiling_cents, currency))}
      ${fact("Unallocated", money(plan.unallocated_cents, currency))}
      ${fact("Max per channel", pct(plan.max_share))}</div>
    ${plan.rows.map(row => `<div class="bar-row"><strong>${e(row.channel)}</strong>
      <div class="bar" aria-hidden="true"><span style="width:${100 * row.share}%"></span></div>
      <span class="mono">${money(row.amount_cents, currency)} &middot; ${pct(row.share)}</span></div>`).join("")}
    ${plan.excluded.length ? `<div class="callout warning"><strong>Not funded</strong>${list(plan.excluded.map(row =>
      `${e(row.channel)}: ${e(row.reason)}`))}</div>` : ""}`;
  $("#channel-details").innerHTML = `<article class="card">
    <div class="toolbar"><h3>Channel allocations</h3>${pill("Observed evidence")} ${pill("Projected volume", "warn")}</div>
    <div class="table-wrap"><table><thead><tr><th>Channel</th><th>Observed evidence</th><th>Recommended</th><th>Projected / unverified</th></tr></thead><tbody>
      ${plan.rows.map(row => `<tr><td class="item-name"><strong>${e(row.channel)}</strong>
          <small>${row.campaigns.length} campaign(s): ${e(row.campaigns.join(", "))}</small></td>
        <td>Median KPI index <strong>${decimal(row.index)}</strong> across ${row.evidence_lines} clean line(s)
          <small>${pct(row.quality_pass)} of ${row.lines} lines pass quality &middot; ${row.data_qa} data-QA &middot; weight ${decimal(row.weight)}</small></td>
        <td class="mono"><strong>${money(row.amount_cents, currency)}</strong><small>${pct(row.share)} of ceiling</small></td>
        <td>${projection(row)}</td></tr>`).join("")}
    </tbody></table></div>
    <details open><summary>Assumptions</summary>${list(plan.assumptions.map(e))}</details>
    <details><summary>Source evidence</summary>${sourceItems(plan.rows.flatMap(row => row.sources))}</details>
    <div class="decision"><button class="button" id="submit-mix" type="button">Submit channel mix for human review</button></div>
  </article>`;
  $("#submit-mix").addEventListener("click", async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api("/api/drafts", { ...body, kind: "channel_mix" });
      setPage("audit");
    } catch (error) {
      notice(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

async function renderChannels(ticket) {
  const objective = state.channelObjective;
  const data = await api(`/api/channels${objective ? `?objective=${encodeURIComponent(objective)}` : ""}`);
  if (ticket !== state.generation) return;
  const objectives = Object.keys(state.catalog.channels.objectives);
  const cellDelta = value => `<span class="${value !== null && Math.abs(value) >= data.movement_threshold ? "impact" : ""}">${delta(value)}</span>`;
  work.innerHTML = `<article class="card">
    <div class="toolbar"><p class="eyebrow">Observed &middot; Channel performance</p>${pill("Reported data only", "ok")}</div>
    <h2>Which channels are delivering?</h2>
    <div class="toolbar"><label for="channel-objective">Objective</label>
      <select id="channel-objective"><option value="">All objectives</option>${objectives.map(name =>
        `<option value="${e(name)}" ${name === objective ? "selected" : ""}>${e(name)}</option>`).join("")}</select></div>
    <div class="table-wrap"><table><thead><tr><th>Channel</th><th>Campaigns / lines</th><th>KPI index</th><th>Pacing</th>
      <th>Recent vs prior 3d<br>Spend / KPI trend</th><th>Controls</th><th>Status</th></tr></thead><tbody>
      ${data.channels.map(row => `<tr><td class="item-name"><strong>${e(row.channel)}</strong><small>${e(row.objectives.join(", "))}</small></td>
        <td class="mono">${row.campaigns} / ${row.lines}</td>
        <td><strong>${decimal(row.index)}</strong><small>${pct(row.meeting)} of ${row.scored} scored lines meet target</small></td>
        <td class="mono">${pct(row.pacing)}<small>${row.pace.under} under &middot; ${row.pace["on track"]} on &middot; ${row.pace.over} over</small></td>
        <td class="mono">${cellDelta(row.spend_delta)} / ${cellDelta(row.kpi_trend)}</td>
        <td>${row.quality_holds ? pill(`${row.quality_holds} quality hold`, "bad") : pill("Quality OK", "ok")}
          ${row.data_qa ? pill(`${row.data_qa} data QA`, "warn") : ""}</td>
        <td>${pill(row.status, statusTone(row.status))}</td></tr>`).join("")}
    </tbody></table></div>
    <p class="muted">Medians across line items. KPI trend is signed so positive means better. Bold moves meet or exceed ${pct(data.movement_threshold)}.</p>
    <details><summary>Calculation rules</summary>${list(data.notes.map(e))}</details>
  </article>
  ${data.channels.map(row => `<article class="card channel-card">
    <h3>${e(row.channel)} ${pill(row.status, statusTone(row.status))}</h3>
    <div class="facts">${fact("Median KPI index", decimal(row.index))}${fact("Median pacing", pct(row.pacing))}
      ${fact("Quality holds", `${row.quality_holds} / ${row.lines}`)}${fact("Data QA lines", row.data_qa)}
      ${Object.entries(row.drivers).filter(([, value]) => value != null).map(([name, value]) => fact(`${name} change`, delta(value))).join("")}</div>
    <h4>Contributing factors (${row.finding_count})</h4>
    ${row.findings.length ? list(row.findings.map(item => `${pill(item.type, item.severity <= 2 ? "bad" : "warn")}
      <strong>${e(item.campaign)}</strong> ${e(item.advertiser)} &middot; ${e(item.name)}: ${e(item.text)}
      <small>${item.sources.map(source => sourceLink(source.campaign, source.file)).join(" &middot; ")}</small>`))
      : `<p class="muted">No line-level issue detected.</p>`}
    <details><summary>Campaigns in this channel</summary><div class="table-wrap"><table><thead><tr>
      <th>Campaign</th><th>Spend (reported unit)</th><th>Pacing</th><th>KPI index</th><th>Line quadrants</th><th>Controls</th></tr></thead><tbody>
      ${row.campaign_rows.map(c => `<tr><td class="item-name"><strong>${e(c.campaign)}</strong>
          <small>${e(c.advertiser)} &middot; ${e(c.market)} &middot; ${e(c.objective || "Unmapped")} &middot; ${e(c.kpis.join("/"))} &middot; as of ${e(c.as_of)}</small>
          ${c.warning ? `<small class="impact">${e(c.warning)}</small>` : ""}</td>
        <td class="mono">${money(c.spent_cents, c.unit)}<small>of ${money(c.signed_cents, c.unit)}</small></td>
        <td class="mono">${pct(c.pacing)}</td><td>${decimal(c.index)}</td>
        <td>${e(c.quadrants.join(" "))}</td>
        <td>${c.quality_holds ? pill(`${c.quality_holds} hold`, "bad") : ""} ${c.data_qa ? pill(`${c.data_qa} QA`, "warn") : ""}</td></tr>`).join("")}
    </tbody></table></div>
    <p class="muted">Social unit codes (e.g. USR, UKR) are copied from the source column names and are not verified currencies. Spend is never summed across units.</p></details>
  </article>`).join("")}`;
  $("#channel-objective").addEventListener("change", event => {
    state.channelObjective = event.currentTarget.value;
    render();
  });
}

function activeBrief() {
  if (state.campaign === "A04") return state.catalog.cross;
  return state.catalog.campaigns.find(campaign => campaign.id === state.campaign);
}

function setPage(page) {
  state.page = page;
  for (const button of document.querySelectorAll("[data-page]")) {
    const active = button.dataset.page === page;
    button.classList.toggle("selected", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  render();
}

function renderPlan(brief) {
  const cross = brief.id === "A04";
  const budget = cross ? brief.working_cents : brief.signed_cents;
  const audienceOptions = cross
    ? `<div class="callout"><strong>Audience</strong><p>${e(brief.audience)} &middot; ${e(brief.regions)}</p>
        <small>${e(brief.exclusions)}</small></div>`
    : `<label>Audience scope<select id="audience" name="audience">
        <option value="">All supplied DV360 audiences</option>
        ${brief.audiences.map(audience => `<option>${e(audience)}</option>`).join("")}
        </select></label>`;
  work.innerHTML = `<div class="grid">
    <article class="card">
      <p class="eyebrow">01 &middot; Brief intake</p><h2>${e(brief.advertiser)}</h2>
      <div class="facts">${fact("Objective", e(brief.objective))}${fact("Market", e(brief.market))}
        ${fact("Budget basis", cross ? "Working media" : "Advertiser billed")}</div>
      <p><strong>Flight:</strong> ${e(brief.start)} to ${e(brief.end)}</p>
      ${cross ? `<p>${e(brief.goal)}</p><p><strong>Gross authorization:</strong> ${money(brief.gross_cents, brief.currency)}</p>` : ""}
      <small>${e(brief.basis)}</small>
      <form class="form-grid" id="plan-form">
        ${audienceOptions}
        <label>Budget ceiling (${e(brief.currency)})<input name="budget" id="budget" type="number" required
          min="${brief.currency === "JPY" ? "1" : "0.01"}" max="${budget / 100}"
          step="${brief.currency === "JPY" ? "1" : "0.01"}" value="${budget / 100}"></label>
        <button class="button" type="submit">Recommend mix</button>
      </form>
    </article>
    <article class="card" id="mix" aria-live="polite">
      <p class="eyebrow">02 &middot; Media mix</p><h2>Preparing recommendation</h2>
    </article>
  </div><div id="mix-details"></div><div id="flow1"></div>`;
  renderFlow1(brief);
  const form = $("#plan-form");
  const generate = async () => {
    const ticket = state.generation;
    notice();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const inputs = new FormData(form);
      const plan = await api("/api/plan", {
        campaign: brief.id, budget: inputs.get("budget"), audience: inputs.get("audience") || "",
      });
      if (ticket === state.generation) updateMix(brief, plan);
    } catch (error) {
      if (ticket !== state.generation) return;
      $("#mix").innerHTML = `<p class="eyebrow">02 &middot; Media mix</p><h2>No plan generated</h2>
        <p>Correct the brief inputs to continue.</p>`;
      $("#mix-details").replaceChildren();
      notice(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
  form.addEventListener("submit", event => { event.preventDefault(); generate(); });
  generate();
}

function updateMix(brief, plan) {
  const cross = brief.id === "A04";
  const currency = brief.currency;
  const splitLabel = row => cross ? `${row.channel} / ${row.platform}` : row.channel;
  $("#mix").innerHTML = `<p class="eyebrow">02 &middot; Media mix</p>
    <h2>${cross ? "Cross-platform plan" : "DV360 format mix"}</h2>
    <div class="facts">${fact("Recommended allocation", money(plan.total_cents, currency))}
      ${fact("Submitted ceiling", money(plan.ceiling_cents, currency))}
      ${fact("Unallocated", money(plan.unallocated_cents, currency))}</div>
    ${plan.groups.map(group => `<div class="bar-row"><strong>${e(splitLabel(group))}</strong>
      <div class="bar" aria-hidden="true"><span style="width:${100 * group.amount_cents / plan.total_cents}%"></span></div>
      <span class="mono">${money(group.amount_cents, currency)} &middot; ${pct(group.amount_cents / plan.total_cents)}</span>
    </div>`).join("")}
    <p class="muted">${cross ? "Worked brief A04. No corresponding observed campaign delivery." : "Scoped to DV360. Search and Social are not implied by these reports."}</p>`;
  $("#mix-details").innerHTML = `<article class="card">
    <div class="toolbar"><h3>Line allocations</h3>${pill("Planned / not observed")}</div>
    <div class="table-wrap"><table><thead><tr><th>Line / role</th><th>${cross ? "Buying model" : "Targeting &amp; limits"}</th>
      <th>Recommended</th><th>${cross ? "Modeled volume at brief rate" : "Indicative volume at signed KPI"}</th></tr></thead><tbody>
      ${plan.rows.map(row => `<tr><td class="item-name"><strong>${e(cross ? `${row.id} / ${row.platform}` : row.name)}</strong>
        <small>${e(cross ? row.placement : `${row.channel} / IO ${row.io_id}`)} &middot; ${e(row.role)}</small></td>
        <td>${cross ? `${e(row.buy)} ${e(currency)} ${decimal(row.rate)}`
          : `${e(row.audience)}<small>${e(row.geo)} &middot; ${row.frequency}/week${row.deal ? " &middot; deal held fixed" : ""}</small>`}</td>
        <td class="mono"><strong>${money(row.amount_cents, currency)}</strong>
          <small>Cap ${money(cross ? row.working_cents : row.signed_cents, currency)}</small></td>
        <td>${row.modeled_units == null ? "Starts unknown" : `${round(row.modeled_units)} ${e(row.unit || row.units)}`}
          ${cross ? "" : `<small>${e(row.kpi)} target ${row.kpi === "Video completion rate" ? pct(row.target) : decimal(row.target)}</small>`}</td>
        </tr>`).join("")}
    </tbody></table></div>
    <details open><summary>Assumptions and source evidence</summary>${list(plan.assumptions.map(e))}
      ${cross ? `<p>${e(brief.measurement)}</p><p>Source: ${sourceLink("A04", brief.source)} &middot; Budget and Channel Plan sheets.</p>`
        : sources(brief.id, plan.sources)}
    </details>
  </article>`;
}

function renderFlow1(brief) {
  const llm = state.catalog.llm || {};
  const bundled = brief.id !== "A04";
  $("#flow1").innerHTML = `<article class="card">
    <div class="toolbar"><h3>Flow 1 &middot; Client brief &rarr; LLM strategy JSON</h3>
      ${pill(llm.configured ? `LLM: ${llm.model}` : "LLM not configured", llm.configured ? "ok" : "warn")}</div>
    <p class="muted">Extract the brief, then generate an advertiser-specific channel strategy grounded in the SME playbook.
      Budget, availability and quality guardrails are re-checked in code; nothing is applied without approval.</p>
    <div class="form-row">
      <label>Upload client brief (.xlsx)<input type="file" id="brief-file" accept=".xlsx"></label>
      ${bundled ? `<button class="button secondary" type="button" id="use-selected">Use selected brief (${e(brief.id)})</button>` : ""}
    </div>
    <div id="extracted"></div><div id="strategy-out" aria-live="polite"></div>
  </article>`;
  const extracted = async request => {
    notice();
    try {
      showExtracted(await request());
    } catch (error) {
      $("#extracted").replaceChildren();
      notice(error.message, true);
    }
  };
  $("#brief-file").addEventListener("change", event => {
    const file = event.target.files[0];
    if (file) extracted(async () => {
      const response = await fetch("/api/brief/upload", {
        method: "POST", body: file,
        headers: { "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          "X-Filename": encodeURIComponent(file.name) },
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || `Upload failed (${response.status}).`);
      return data;
    });
  });
  if (bundled) $("#use-selected").addEventListener("click", () => extracted(() => api("/api/brief/extract", { campaign: brief.id })));
}

function showExtracted(brief) {
  const kpi = brief.primary_kpi;
  $("#strategy-out").replaceChildren();
  $("#extracted").innerHTML = `<div class="callout">
    <strong>Extracted: ${e(brief.advertiser)} &middot; ${e(brief.brief_id)} (${e(brief.template)})</strong>
    <div class="facts">${fact("Objective", e(brief.objective))}${fact("Market", e(brief.market))}
      ${fact("Budget ceiling", `${e(brief.currency)} ${round(brief.budget_ceiling, 2)}`)}
      ${fact("Primary KPI", `${e(kpi.name)} ${kpi.target == null ? "missing" : decimal(kpi.target)}`)}</div>
    <small>${e(kpi.derived_from)} &middot; Flight ${e(brief.flight.start)} to ${e(brief.flight.end)} &middot; ${brief.lines.length} line(s)</small>
    <details><summary>Extracted brief JSON</summary><pre class="mono">${e(JSON.stringify(brief, null, 2))}</pre></details>
    <div class="form-row">
      <label>Max share per channel (%)<input id="strategy-share" type="number" min="20" max="100" step="1" value="60"></label>
      <button class="button" type="button" data-engine="llm">Generate strategy (LLM)</button>
      <button class="button secondary" type="button" data-engine="sample">Sample JSON (no LLM)</button>
    </div></div>`;
  for (const button of $("#extracted").querySelectorAll("[data-engine]")) {
    button.addEventListener("click", async () => {
      notice();
      button.disabled = true;
      $("#strategy-out").innerHTML = `<p class="muted">Generating strategy...</p>`;
      try {
        showStrategy(await api("/api/strategy", {
          brief_id: brief.brief_id, engine: button.dataset.engine, max_share: $("#strategy-share").value,
        }));
      } catch (error) {
        $("#strategy-out").replaceChildren();
        notice(error.message, true);
      } finally {
        button.disabled = false;
      }
    });
  }
}

function showStrategy(s) {
  const cur = s.budget_summary.currency;
  const amount = value => `${e(cur)} ${round(value, 2)}`;
  const refs = values => values.length ? `<small>${e(values.join(", "))}</small>` : "";
  const check = s.guardrail_check;
  $("#strategy-out").innerHTML = `
    <div class="toolbar"><h3>Strategy ${e(s.strategy_id)}</h3>
      ${pill(s.status === "pending_review" ? "Guardrails passed / pending review" : "Blocked by guardrail check", check.passed ? "ok" : "bad")}
      ${pill(s.generated_by.engine === "llm" ? `LLM: ${s.generated_by.model}` : "Sample, no LLM call")}</div>
    ${s.summary ? `<p>${e(s.summary)}</p>` : ""}
    ${check.violations.length ? `<div class="callout warning"><strong>Guardrail violations</strong>
      ${list(check.violations.map(v => `${e(v.rule_id)}: ${e(v.message)}`))}</div>` : ""}
    <div class="facts">${fact("Ceiling", amount(s.budget_summary.ceiling))}${fact("Allocated", amount(s.budget_summary.allocated))}
      ${fact("Unallocated", amount(s.budget_summary.unallocated))}${fact("Max per channel", `${s.budget_summary.max_channel_share_pct}%`)}</div>
    <div class="table-wrap"><table><thead><tr><th>Channel / role</th><th>Budget</th><th>Observed evidence</th>
      <th>Projected / unverified</th><th>Rationale &amp; citations</th></tr></thead><tbody>
      ${s.channel_mix.map(c => `<tr><td class="item-name"><strong>${e(c.channel)}</strong><small>${e(c.role)} &middot; ${e(c.confidence)} confidence</small></td>
        <td class="mono"><strong>${amount(c.budget)}</strong><small>${c.share_pct}% of ceiling</small></td>
        <td>Advertiser index ${c.observed.advertiser_kpi_index ?? "n/a"} (${c.observed.advertiser_lines} line(s), ${c.observed.advertiser_quality_holds} quality hold)
          <small>Benchmark ${c.observed.benchmark_kpi_index ?? "n/a"} &middot; ${pct(c.observed.quality_pass_rate)} pass quality</small></td>
        <td>${c.projected ? `~${round(c.projected.value)} ${e(c.projected.metric)}<small>${e(c.projected.basis)}</small>` : "No matching KPI evidence"}</td>
        <td>${e(c.rationale)}${refs(c.evidence_refs)}${refs(c.playbook_refs)}</td></tr>`).join("")}
    </tbody></table></div>
    ${s.excluded_channels.length ? `<details open><summary>Excluded channels</summary>${list(s.excluded_channels.map(c =>
      `<strong>${e(c.channel)}</strong>: ${e(c.reason)} ${refs(c.playbook_refs)}`))}</details>` : ""}
    <details><summary>Assumptions (system and LLM)</summary>${list(s.assumptions.map(a => `${pill(a.source)} ${e(a.text)}`))}</details>
    ${s.risks.length ? `<details><summary>Risks</summary>${list(s.risks.map(r => `${e(r.risk)} <small>${e(r.mitigation)}</small>`))}</details>` : ""}
    <p>${pill("Approval required")} ${e(s.approval.approver)} &middot; applied: ${s.approval.applied}
      &middot; <a href="/api/strategy/${encodeURIComponent(s.strategy_id)}">Download strategy JSON</a></p>
    <details><summary>Strategy JSON</summary><pre class="mono">${e(JSON.stringify(s, null, 2))}</pre></details>`;
}

function spendChart(observed, currency) {
  const top = Math.max(observed.daily_expected_cents, ...observed.trend.map(row => row.spend_cents ?? 0), 1);
  const y = value => 108 - 94 * value / top;
  const x = index => 16 + 568 * index / Math.max(1, observed.trend.length - 1);
  let path = "";
  let connect = false;
  for (const [index, row] of observed.trend.entries()) {
    if (row.spend_cents === null) {
      connect = false;
      continue;
    }
    path += `${connect ? "L" : "M"}${x(index)} ${y(row.spend_cents)} `;
    connect = true;
  }
  return `<svg class="chart" viewBox="0 0 600 120" preserveAspectRatio="none" role="img"
    aria-label="Observed daily spend compared with signed even pacing">
    <path d="M16 ${y(observed.daily_expected_cents)} H584" class="chart-guide"/>
    <path d="${path}" class="chart-spend"/>
  </svg><div class="chart-labels"><span>${e(observed.trend[0].date)}</span>
    <span>Dashed: ${money(observed.daily_expected_cents, currency)} / day target</span>
    <span>${e(observed.trend.at(-1).date)}</span></div>`;
}

function lineTable(campaign, observed) {
  const currency = campaign.currency;
  const cellDelta = value => `<span class="${value !== null && Math.abs(value) >= observed.movement_threshold ? "impact" : ""}">${delta(value)}</span>`;
  return `<div class="table-wrap"><table><thead><tr><th>Line item</th><th>Observed spend</th><th>Pacing</th>
    <th>Recent KPI / target</th><th>vs. prior 3d<br>Spend / KPI</th><th>Controls</th></tr></thead><tbody>
    ${observed.lines.map(line => `<tr><td class="item-name"><strong>${e(line.name)}</strong><small>${e(line.id)} / ${e(line.channel)}</small></td>
      <td class="mono">${money(line.spent_cents, currency)}<small>of ${money(line.signed_cents, currency)}</small></td>
      <td class="mono">${pct(line.pacing)}<small>${e(line.exhausted_early ? `Exhausted ${line.exhausted_date}` : line.pace)}</small></td>
      <td><strong>${e(line.kpi)} ${metrics(line)}</strong><small>Target ${line.higher ? pct(line.target) : decimal(line.target)} &middot; index ${decimal(line.index)}</small></td>
      <td class="mono">${cellDelta(line.spend_delta)} / ${cellDelta(line.kpi_delta)}</td>
      <td>${pill(line.quadrant || (line.low_volume ? "Low sample" : "Unscored"))}
        ${line.quality_hold ? pill("Quality hold", "bad") : pill("Quality OK", "ok")}
        ${line.flags.length ? pill("Data QA", "warn") : ""}</td></tr>`).join("")}
    </tbody></table></div>`;
}

function renderDraft(campaign, observed) {
  const currency = campaign.currency;
  const draft = observed.draft;
  const line = observed.lines.find(row => row.id === draft.line_id);
  const quality = line.guardrails.map(guard => `${e(guard.metric)}: ${pct(guard.value)} ${
    pill(`${guard.status} / limit ${pct(guard.limit)}`, guard.status === "breach" ? "bad" : "")}`);
  const counters = `<strong>${pct(line.pacing)} pacing</strong> &middot; ${e(line.kpi)} ${metrics(line)} &middot;
    ${money(line.latest.spend_cents, currency)} recent spend versus ${money(line.prior.spend_cents, currency)} prior spend.`;
  return `<article class="card">
    <p class="eyebrow">Decision support &middot; Draft recommendation</p><h2>${e(draft.title)}</h2>
    <p class="muted">${e(line.name)} &middot; ${e(line.id)}</p>
    <div class="callout"><strong>Observed evidence</strong><p>${counters}</p>
      ${list(quality)}
      ${draft.supply ? `<p>${e(draft.supply.exchange)} / ${e(draft.supply.inventory)}: ${pct(draft.supply.value)}
        across ${round(draft.supply.measured)} measurable impressions.</p>` : ""}
      ${draft.changes.length ? list(draft.changes.map(change => `${e(change["Date/Time (UTC)"])} &middot;
        ${e(change.Field)}: ${e(change["Old Value"])} &rarr; ${e(change["New Value"])}`)) : ""}
    </div>
    <p><strong>Proposal:</strong> ${e(draft.proposal)}</p>
    <div class="callout warning"><strong>Projected / unverified</strong><p>${e(draft.projection)}</p></div>
    <p><strong>Success check:</strong> ${e(draft.success_check)}</p>
    <p><strong>Budget delta:</strong> ${money(draft.budget_delta_cents, currency)} &middot; Human approval required.</p>
    <details><summary>Open source evidence</summary>${sources(campaign.id, draft.sources)}</details>
    <div class="decision"><button class="button" id="submit-draft" type="button">Submit for human review</button></div>
  </article>`;
}

async function renderPerformance(campaign, ticket) {
  if (campaign.id === "A04") {
    work.innerHTML = `<article class="card"><h2>Planning reference only</h2>
      <p>Set A provides a brief and planned rates, not campaign performance. Select a DS01-DS05 campaign to review observed delivery.</p></article>`;
    return;
  }
  const observed = await api(`/api/campaigns/${campaign.id}`);
  if (ticket !== state.generation) return;
  const currency = campaign.currency;
  work.innerHTML = `<article class="card">
    <div class="toolbar"><p class="eyebrow">Observed &middot; DV360 report snapshot</p>
      ${pill(`${campaign.stage} / ${campaign.as_of}`, "ok")}</div>
    <h2>${e(campaign.advertiser)} performance</h2>
    <div class="facts">${fact("Flight-to-date spend", money(observed.spent_cents, currency))}
      ${fact("Expected to date", money(observed.expected_cents, currency))}
      ${fact("Signed less spent", money(observed.remaining_cents, currency))}
      ${fact("Flight days after report", round(observed.days_left))}</div>
    ${spendChart(observed, currency)}
  </article>
  <article class="card"><h3>Line health and meaningful movements</h3>
    <p class="muted">Recent ${e(observed.recent.join(" to "))} vs. prior ${e(observed.baseline.join(" to "))}.
      Bold changes exceed or meet ${pct(observed.movement_threshold)} in either direction.</p>
    ${lineTable(campaign, observed)}
    <details><summary>Line evidence, drivers and calculation rules</summary>
      ${observed.lines.map(line => `<p><strong>${e(line.id)} &middot; ${e(line.name)}</strong></p>
        ${list([...line.drivers.map(driver => `${e(driver.metric)}: ${driver.metric === "CPM" ? decimal(driver.recent) : pct(driver.recent)}
          now (${delta(driver.delta)} vs. prior)`),
          ...line.flags.map(e), ...line.guardrails.map(guard => `${e(guard.metric)}: ${pct(guard.value)} (${e(guard.status)})`)])}
        ${sources(campaign.id, line.sources)}`).join("")}
      ${list(observed.notes.map(e))}
    </details>
  </article>${renderDraft(campaign, observed)}`;
  $("#submit-draft").addEventListener("click", async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api("/api/drafts", { campaign: campaign.id });
      setPage("audit");
    } catch (error) {
      notice(error.message, true);
    } finally {
      button.disabled = false;
    }
  });
}

async function renderAudit(ticket) {
  const records = await api("/api/audit");
  if (ticket !== state.generation) return;
  work.innerHTML = `<article class="card"><p class="eyebrow">Human-in-the-loop</p>
    <h2>Approval history</h2>
    <p>Each submission stores the proposal and observed evidence as reviewed. Approval records a decision only; no budget, bid, or targeting can be changed here.</p>
    ${records.length ? "" : `<p class="muted">No drafts yet. Submit a channel mix or a campaign recommendation.</p>`}</article>
    ${records.map(record => {
      const { brief, observed, proposal, plan } = record.snapshot;
      const pending = record.status === "pending";
      const mix = record.snapshot.kind === "channel_mix";
      const line = mix ? null : observed.lines.find(row => row.id === proposal.line_id);
      return `<article class="card audit-card">
        <div class="toolbar"><div><p class="eyebrow">Draft #${record.id} &middot; ${e(brief.id)} &middot; ${e(brief.advertiser)}</p>
          <h3>${e(proposal.title)}</h3></div>${pill(record.status, pending ? "warn" : record.status === "approved" ? "ok" : "bad")}</div>
        <p>${e(proposal.proposal)}</p>
        <p><strong>Recorded:</strong> ${e(record.created_at)} &middot; Snapshot ${e(brief.as_of)} &middot;
          Budget delta ${money(proposal.budget_delta_cents, brief.currency)} &middot; Not applied</p>
        <details><summary>Reviewed evidence snapshot</summary>
          ${mix ? `<p>${e(plan.kpi)} target ${decimal(plan.target)} &middot; ceiling ${money(plan.ceiling_cents, plan.currency)}
            &middot; max ${pct(plan.max_share)} per channel${plan.market ? ` &middot; market ${e(plan.market)}` : ""}</p>
            ${list(plan.rows.map(row => `${e(row.channel)}: ${money(row.amount_cents, plan.currency)} &middot; observed index
              ${decimal(row.index)} &middot; ${pct(row.quality_pass)} lines pass quality`))}
            <p>${e(proposal.projection)}</p>${sourceItems(proposal.sources)}`
          : `<p>Line ${e(line.id)} &middot; ${pct(line.pacing)} pacing &middot; ${e(line.kpi)} ${metrics(line)} &middot;
            Recent spend ${money(line.latest.spend_cents, brief.currency)}</p>
          <p>${e(proposal.projection)}</p>${sources(brief.id, proposal.sources)}`}
        </details>
        ${pending ? `<form class="form-grid decision" data-draft="${record.id}">
          <label>Reviewer<input name="reviewer" required maxlength="80" placeholder="Name (self-declared)"></label>
          <label>Decision reason<textarea name="reason" required maxlength="600" placeholder="What evidence supports this decision?"></textarea></label>
          <div class="toolbar"><button class="button" type="submit" value="approved">Approve draft</button>
          <button class="button secondary" type="submit" value="rejected">Reject draft</button></div>
        </form>` : `<div class="callout"><strong>${e(record.reviewer)} &middot; ${e(record.decided_at)}</strong>
          <p>${e(record.reason)}</p></div>`}
      </article>`;
    }).join("")}`;
  for (const form of work.querySelectorAll("[data-draft]")) {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const fields = new FormData(form);
      const buttons = [...form.querySelectorAll("button")];
      buttons.forEach(button => { button.disabled = true; });
      try {
        await api(`/api/drafts/${form.dataset.draft}/decision`, {
          choice: event.submitter?.value, reviewer: fields.get("reviewer"), reason: fields.get("reason"),
        });
        await render();
        notice("Decision recorded. No live change was applied.");
      } catch (error) {
        notice(error.message, true);
      } finally {
        buttons.forEach(button => { button.disabled = false; });
      }
    });
  }
}

async function renderFeedback(ticket) {
  const scenarios = await api("/api/scenarios");
  if (ticket !== state.generation) return;
  const defaults = state.campaign === "A04" ? "DS01" : state.campaign;
  work.innerHTML = `<article class="card">
    <p class="eyebrow">Model evaluation &middot; ${scenarios.length} scenarios</p><h2>Feedback lab</h2>
    <p>Five independent response grades per DV360 case, each with feedback and an evidence-grounded expected revision.
      Low-rated responses are deliberately wrong and are never executable.</p>
    <div class="toolbar"><label for="feedback-case">Dataset</label>
      <select id="feedback-case">${state.catalog.campaigns.map(case_ => `<option value="${e(case_.id)}" ${
        case_.id === defaults ? "selected" : ""}>${e(case_.id)} / ${e(case_.advertiser)}</option>`).join("")}</select>
      <a class="button secondary" href="/evaluation/scenarios.jsonl">Download JSONL</a>
      <a class="button secondary" href="/evaluation/scenarios.csv">Download CSV</a></div>
    <div id="samples"></div></article>`;
  const select = $("#feedback-case");
  const show = () => {
    const rows = scenarios.filter(row => row.campaign_id === select.value);
    $("#samples").innerHTML = `<p><strong>Model task:</strong> ${e(rows[0].input.task)}</p>
      ${rows.map(row => `<details class="sample"><summary>${e(row.scenario_id)} &middot; ${
        pill(row.rating, row.score >= 4 ? "ok" : row.score === 3 ? "warn" : "bad")}</summary>
        <p class="sample-text"><strong>Candidate:</strong> ${e(row.candidate_response)}</p>
        <p><strong>Reviewer feedback:</strong> ${e(row.feedback.assessment)}</p>
        <p><strong>Revision instruction:</strong> ${e(row.feedback.next_revision)}</p>
        <p class="sample-text"><strong>Expected response:</strong> ${e(row.expected_response)}</p>
      </details>`).join("")}`;
  };
  select.addEventListener("change", show);
  show();
}

async function render() {
  const ticket = ++state.generation;
  notice();
  const brief = activeBrief();
  $("#context").hidden = !["plan", "performance"].includes(state.page);
  $("#campaign-mode").textContent = brief.id === "A04" ? "Planning only" : "DV360";
  work.setAttribute("aria-busy", "true");
  work.innerHTML = `<p class="muted">Loading workspace...</p>`;
  try {
    if (state.page === "plan") renderPlan(brief);
    else if (state.page === "channel-mix") renderChannelMix();
    else if (state.page === "channels") await renderChannels(ticket);
    else if (state.page === "performance") await renderPerformance(brief, ticket);
    else if (state.page === "audit") await renderAudit(ticket);
    else await renderFeedback(ticket);
  } catch (error) {
    if (ticket !== state.generation) return;
    work.innerHTML = `<p class="muted">This view could not be loaded.</p>`;
    notice(error.message, true);
  } finally {
    if (ticket === state.generation) work.setAttribute("aria-busy", "false");
  }
}

async function start() {
  try {
    state.catalog = await api("/api/catalog");
    const briefs = [...state.catalog.campaigns, ...(state.catalog.cross ? [state.catalog.cross] : [])];
    const select = $("#campaign");
    select.innerHTML = briefs.map(brief => `<option value="${e(brief.id)}">${e(brief.id)} / ${e(brief.advertiser)} &middot; ${e(brief.market)}</option>`).join("");
    select.addEventListener("change", () => { state.campaign = select.value; render(); });
    document.querySelectorAll("[data-page]").forEach(button => {
      button.addEventListener("click", () => setPage(button.dataset.page));
    });
    await render();
  } catch (error) {
    work.textContent = "Could not read the campaign catalog.";
    work.setAttribute("aria-busy", "false");
    notice(error.message, true);
  }
}

start();
