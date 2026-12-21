// AddsUp site: reads recorded data from data/ (works offline) and calls the API to check
// a text. No numbers are written in this file; every number shown comes from data/ or
// from the API, with its source.

const $ = (sel) => document.querySelector(sel);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else n.setAttribute(k, v);
  }
  for (const k of kids) n.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return n;
};
const getJSON = async (path) => {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
};
const note = (id, text) => {
  const n = $(id);
  if (text) { n.textContent = text; n.hidden = false; }
};

const METRICS = {
  revenue: "Revenue", operating_income: "Operating income", net_income: "Net income",
  eps_diluted: "Diluted EPS", total_assets: "Total assets", total_liabilities: "Total liabilities",
  shareholders_equity: "Shareholders' equity", operating_cash_flow: "Operating cash flow",
  cash: "Cash", shares_outstanding: "Shares outstanding",
};

async function firstScreen() {
  try {
    const d = await getJSON("data/first_screen.json");
    note("#first-note", d.note);
    $("#first-label").textContent = `${d.company}: ${d.label}`;
    const box = $("#first-values");
    for (const v of d.values) {
      box.append(el("div", { class: "value" },
        el("div", { class: "num" }, v.value),
        el("div", {}, v.basis),
        el("div", { class: "small" }, `${v.form}, filed ${v.filed} · `,
          el("a", { href: v.url, rel: "noopener" }, "filing"))));
    }
  } catch (e) {
    $("#first-label").textContent = "The recorded figure could not be loaded.";
  }
}

function verdictRow(v) {
  const c = v.claim;
  const fact = v.fact;
  return el("tr", {},
    el("td", {}, `${c.value_text ?? c.value} ${c.scale !== "one" ? c.scale : ""}`),
    el("td", {}, `${METRICS[c.metric] ?? c.metric}, ${c.period}`),
    el("td", { class: `status-${v.status}` }, v.status.replace("_", " ")),
    el("td", {}, v.reason.replaceAll("_", " ")),
    el("td", {}, fact ? el("a", { href: fact.url, rel: "noopener" }, `${fact.form} ${fact.filed}`) : ""));
}

function reportTable(report) {
  const t = el("table", {},
    el("thead", {}, el("tr", {}, ...["Number", "Meant as", "Verdict", "Why", "Filing"].map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...report.verdicts.map(verdictRow)));
  const s = report.summary;
  return el("div", {},
    el("p", {}, `${s.verified} verified, ${s.contradicted} contradicted, ${s.not_checkable} not checkable, ${s.unbound} not bound to a metric.`),
    el("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Scrollable table" }, t),
    el("p", { class: "small" }, `Snapshot: ${report.snapshot}`));
}

function checkForm() {
  $("#check-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const out = $("#check-result");
    out.textContent = "Checking…";
    try {
      const r = await fetch("api/verify/text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: $("#check-text").value, company: $("#check-company").value }),
      });
      if (!r.ok) throw new Error((await r.json()).detail ?? r.status);
      out.replaceChildren(reportTable(await r.json()));
    } catch (e) {
      out.textContent = navigator.onLine
        ? `The check failed: ${e.message}`
        : "Checking needs a connection; the recorded pages below work offline.";
    }
  });
}

async function facts() {
  const sel = $("#facts-company");
  const per = $("#facts-period");
  let index;
  try { index = await getJSON("data/companies.json"); } catch { return; }
  note("#facts-note", index.note);
  for (const c of index.companies) sel.append(el("option", { value: c.ticker }, `${c.ticker}, ${c.name}`));
  const show = async () => {
    const d = await getJSON(`data/facts/${sel.value}.json`);
    const periods = Object.keys(d.periods);
    if (![...per.options].some((o) => o.value === per.value) || per.dataset.company !== sel.value) {
      per.replaceChildren(...periods.map((p) => el("option", { value: p }, p)));
      per.value = periods[periods.length - 1];
      per.dataset.company = sel.value;
    }
    const rows = [];
    for (const [m, h] of Object.entries(d.periods[per.value] ?? {})) {
      if (!h.versions.length) {
        rows.push(el("tr", {}, el("th", { scope: "row" }, METRICS[m] ?? m), el("td", { colspan: "3" }, h.message ?? "not filed")));
        continue;
      }
      h.versions.forEach((v, i) => rows.push(el("tr", {},
        el("th", { scope: "row" }, i === 0 ? (METRICS[m] ?? m) : ""),
        el("td", {}, v.value),
        el("td", {}, `${v.kind.replace("_", " ")} (${v.basis.replace("_", " ")})`),
        el("td", {}, el("a", { href: v.fact.url, rel: "noopener" }, `${v.fact.form} ${v.fact.filed}`)))));
    }
    $("#facts-table").replaceChildren(el("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Scrollable table" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Metric", "Value", "Version", "Filing"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, ...rows))));
  };
  sel.addEventListener("change", show);
  per.addEventListener("change", show);
  await show();
}

async function studies() {
  const d = await getJSON("data/studies.json").catch(() => ({ studies: [], note: "" }));
  const body = $("#studies-body");
  if (!d.studies.length) { body.append(el("p", { class: "note" }, d.note || "No results yet.")); return; }
  for (const s of d.studies) {
    body.append(el("h3", {}, s.title), el("p", {}, s.summary), el("p", { class: "small" }, `Record: ${s.record}`));
  }
}

const fmt = (x, d = 2) => (x === null || x === undefined ? "–" : Number(x).toFixed(d));

async function serving() {
  const d = await getJSON("data/serving.json").catch(() => ({ rows: [], note: "", limit: "" }));
  note("#serving-note", d.note);
  const body = $("#serving-body");
  if (!d.rows.length) return;
  body.append(el("p", { class: "small" }, d.limit));
  const head = ["Setting", "Model", "GPU", "Parallel", "TTFT p50 / p95 / p99 (s)", "Tokens/s", "Good answers/h", "Cost per 1,000 good", "Record"];
  const rows = d.rows.map((r) => el("tr", {},
    el("th", { scope: "row" }, [r.engine, ...Object.entries(r.settings).map(([k, v]) => `${k}=${v}`), r.shape, r.bucket].filter(Boolean).join(", ")),
    el("td", {}, r.model ?? "–"),
    el("td", {}, `${r.gpu ?? "–"}, ${r.date}`),
    el("td", {}, String(r.concurrency ?? "–")),
    el("td", {}, r.ttft_s ? `${fmt(r.ttft_s.p50)} / ${fmt(r.ttft_s.p95)} / ${fmt(r.ttft_s.p99)}` : "–"),
    el("td", {}, fmt(r.tokens_per_second, 1)),
    el("td", {}, fmt(r.good_per_hour, 0)),
    el("td", {}, fmt(r.cost_per_1000_good)),
    el("td", { class: "small" }, r.record)));
  body.append(el("div", { class: "scroll", tabindex: "0", role: "region", "aria-label": "Study 3 results" }, el("table", {},
    el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))),
    el("tbody", {}, ...rows))));
}

function span(s, children) {
  const a = s.attributes ?? {};
  const bits = [s.name];
  if (a["gen_ai.usage.input_tokens"] !== undefined) bits.push(`${a["gen_ai.usage.input_tokens"]} in / ${a["gen_ai.usage.output_tokens"]} out tokens`);
  const d = el("details", {}, el("summary", {}, bits.join(" · ")));
  for (const ev of s.events ?? []) d.append(el("pre", {}, JSON.stringify(ev.attributes, null, 1).slice(0, 4000)));
  for (const c of children.get(s.span_id) ?? []) d.append(span(c, children));
  return d;
}

async function answer() {
  let d;
  try { d = await getJSON("data/answer.json"); } catch { return; }
  note("#answer-note", d.note);
  const children = new Map();
  const ids = new Set(d.trace.map((s) => s.span_id));
  for (const s of d.trace) {
    const k = ids.has(s.parent_span_id) ? s.parent_span_id : null;
    if (!children.has(k)) children.set(k, []);
    children.get(k).push(s);
  }
  for (const v of children.values()) v.sort((a, b) => a.start_time_unix_nano - b.start_time_unix_nano);
  const body = $("#answer-body");
  body.append(el("p", {}, `Question: ${d.question.company}, ${d.question.template.replaceAll("_", " ")}, ${d.question.period}. Arm ${d.result.arm}.`));
  if (d.result.answer) body.append(el("blockquote", {}, d.result.answer.prose));
  body.append(reportTable({ verdicts: d.verdicts, summary: { verified: d.score.verified, contradicted: d.score.contradicted, not_checkable: d.score.not_checkable, unbound: d.score.unlisted }, snapshot: d.source }));
  for (const root of children.get(null) ?? []) body.append(span(root, children));
}

if ("serviceWorker" in navigator && location.protocol !== "file:") {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
firstScreen();
checkForm();
facts();
studies();
serving();
answer();
