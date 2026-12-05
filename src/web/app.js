/* InvestFlow control room — dependency-free SPA. All data comes from /api/*. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------- formatting ---------- */
const pct = (x, d = 2) => (x == null ? "—" : (x * 100).toFixed(d) + "%");
const spct = (x, d = 2) => (x == null ? "—" : (x >= 0 ? "+" : "") + (x * 100).toFixed(d) + "%");
const inr = (x) => "₹" + Math.round(x).toLocaleString("en-IN");
const inrC = (x) => { const a = Math.abs(x); const s = x < 0 ? "-" : ""; return a >= 1e7 ? `${s}₹${(a / 1e7).toFixed(2)}Cr` : a >= 1e5 ? `${s}₹${(a / 1e5).toFixed(2)}L` : `${s}₹${Math.round(a).toLocaleString("en-IN")}`; };
const num = (x, d = 3) => (x == null ? "—" : Number(x).toFixed(d));
const cls = (x) => (x > 0 ? "pos" : x < 0 ? "neg" : "");
const nice = (s) => String(s).replace(/_/g, " ").toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
const COLORS = { conservative: "var(--c-cons)", balanced: "var(--c-bal)", growth: "var(--c-grow)", benchmark: "var(--c-bench)", all: "var(--accent)" };
const CLASS_COLORS = { EQUITY: "#0072b2", GOVERNMENT_BOND: "#009e73", CORPORATE_BOND: "#56b4e9", GOLD: "#e69f00", REAL_ASSET: "#cc79a7", CASH_EQUIVALENT: "#8d99a3", CASH: "#c5ced5" };
const SCEN_COLORS = ["#7a8791", "#d55e00", "#0072b2", "#cc79a7", "#e69f00", "#009e73"];

/* ---------- api ---------- */
const state = { cache: new Map(), params: {} };
function qs(obj) { return Object.entries(obj).filter(([, v]) => v !== "" && v != null).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&"); }
async function api(path, extra = {}, opts = {}) {
  const url = `/api/${path}?${qs({ ...state.params, ...extra })}`;
  const key = opts.method === "POST" ? null : url;
  if (key && state.cache.has(key)) return state.cache.get(key);
  const res = await fetch(url, opts.method === "POST" ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(opts.body) } : undefined);
  const data = await res.json().catch(() => ({ error: "bad response" }));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  if (key) state.cache.set(key, data);
  return data;
}
function readParams() {
  const f = new FormData($("#controls"));
  const p = {};
  for (const [k, v] of f.entries()) p[k] = v;
  state.params = p;
}

/* ---------- charts ---------- */
const tip = $("#tip");
function showTip(html, x, y) { tip.innerHTML = html; tip.hidden = false; const w = tip.offsetWidth; tip.style.left = Math.min(x + 14, innerWidth - w - 8) + "px"; tip.style.top = y + 14 + "px"; }
function hideTip() { tip.hidden = true; }

/** Multi-series line chart. series: [{name,color,values,dash}] */
function lineChart(target, { series, height = 280, yFmt = (v) => v.toFixed(1), regimes = [], xFmt = (i) => "d" + i, area = false, zero = false }) {
  const W = 900, H = height, L = 54, R = 12, T = 10, B = 26;
  const n = Math.max(...series.map((s) => s.values.length));
  const all = series.flatMap((s) => s.values);
  let lo = Math.min(...all, zero ? 0 : Infinity), hi = Math.max(...all, zero ? 0 : -Infinity);
  const pad = (hi - lo || 1) * 0.08; lo -= pad; hi += pad;
  const X = (i) => L + (i / Math.max(1, n - 1)) * (W - L - R), Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="line chart">`;
  for (let t = 0; t <= 4; t++) { const v = lo + ((hi - lo) * t) / 4, y = Y(v); svg += `<line class="grid-line" x1="${L}" x2="${W - R}" y1="${y}" y2="${y}"/><text x="${L - 8}" y="${y + 4}" text-anchor="end">${yFmt(v)}</text>`; }
  for (let t = 0; t <= 5; t++) { const i = Math.round((t / 5) * (n - 1)); svg += `<text x="${X(i)}" y="${H - 6}" text-anchor="middle">${xFmt(i)}</text>`; }
  const rc = { market_shock: "var(--bad)", high_volatility: "var(--warn)" };
  for (const r of regimes) svg += `<rect x="${X(r.start)}" y="${T}" width="${Math.max(3, X(r.end + 1) - X(r.start))}" height="${H - T - B}" fill="${rc[r.regime] || "var(--muted)"}" opacity=".10"><title>${esc(nice(r.regime))} · days ${r.start}–${r.end}</title></rect>`;
  for (const s of series) {
    const d = s.values.map((v, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("");
    if (area) svg += `<path d="${d}L${X(s.values.length - 1)},${Y(0)}L${X(0)},${Y(0)}Z" fill="${s.color}" opacity=".18"/>`;
    svg += `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="${s.dash ? 1.6 : 2.2}" ${s.dash ? 'stroke-dasharray="5 4"' : ""} stroke-linejoin="round"/>`;
  }
  svg += `<line id="cx" x1="0" x2="0" y1="${T}" y2="${H - B}" stroke="var(--ink)" opacity="0" stroke-width="1"/><rect id="ov" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent"/></svg>`;
  target.innerHTML = svg;
  const el = $("svg", target), ov = $("#ov", el), cx = $("#cx", el);
  ov.addEventListener("mousemove", (e) => {
    const r = el.getBoundingClientRect(), px = ((e.clientX - r.left) / r.width) * W;
    const i = Math.max(0, Math.min(n - 1, Math.round(((px - L) / (W - L - R)) * (n - 1))));
    cx.setAttribute("x1", X(i)); cx.setAttribute("x2", X(i)); cx.setAttribute("opacity", ".35");
    showTip(`<b>${xFmt(i)}</b>` + series.map((s) => `<div><span class="dot" style="background:${s.color}"></span> ${esc(s.name)}: ${yFmt(s.values[Math.min(i, s.values.length - 1)])}</div>`).join(""), e.clientX, e.clientY);
  });
  ov.addEventListener("mouseleave", () => { cx.setAttribute("opacity", "0"); hideTip(); });
}
const legend = (items) => `<div class="legend">${items.map((s) => `<span><i style="background:${s.color};${s.dash ? "opacity:.7" : ""}"></i>${esc(s.name)}</span>`).join("")}</div>`;

function donut(slices, size = 170) {
  const total = slices.reduce((a, s) => a + s.value, 0) || 1, r = 62, C = 2 * Math.PI * r;
  let off = 0, svg = `<svg viewBox="0 0 170 170" width="${size}" height="${size}" role="img" aria-label="allocation donut"><g transform="rotate(-90 85 85)">`;
  for (const s of slices) { const len = (s.value / total) * C; svg += `<circle cx="85" cy="85" r="${r}" fill="none" stroke="${s.color}" stroke-width="26" stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-off}"><title>${esc(s.label)} ${pct(s.value / total, 1)}</title></circle>`; off += len; }
  return svg + "</g></svg>";
}
function hbars(rows, color = "var(--accent)", fmt = (v) => v) {
  const max = Math.max(...rows.map((r) => r.value), 1e-9);
  return rows.map((r) => `<div class="hbar"><span>${esc(r.label)}</span><div class="track"><div class="fill" style="width:${(r.value / max) * 100}%;background:${r.color || color}"></div></div><b class="num">${fmt(r.value)}</b></div>`).join("") || `<div class="empty">Nothing to show</div>`;
}

/* ---------- views ---------- */
const view = $("#view");
const loading = (t = "Running simulation…") => (view.innerHTML = `<div class="loading"><span class="spin"></span>${esc(t)}</div>`);
const fail = (e) => (view.innerHTML = `<div class="card error"><b>Couldn't load this view.</b><br>${esc(e.message)}</div>`);
const kpi = (label, value, sub, tone = "") => `<div class="card kpi ${tone}"><small>${label}</small><b>${value}</b><span>${sub}</span></div>`;

const VIEWS = {
  async overview() {
    loading();
    const o = await api("overview"), h = o.headline;
    const clean = h.post_trade_breaches === 0 && h.ledger_matches;
    $("#runinfo").textContent = `${h.accounts} accounts · ${h.days} days · engine ${h.runtime_seconds.toFixed(2)}s`;
    const ser = [
      ...["conservative", "balanced", "growth"].filter((r) => o.series[r].length).map((r) => ({ name: nice(r), color: COLORS[r], values: o.series[r] })),
      { name: "Equal-weight market index", color: COLORS.benchmark, values: o.series.benchmark, dash: true },
    ];
    view.innerHTML = `
      <div class="hero-note"><div class="chip ${clean ? "good" : "bad"}" style="font-size:13px;padding:5px 12px">${clean ? "✔ 0 EXECUTED BREACHES" : "✖ BREACHES FOUND"}</div>
        <p>Every one of <b>${h.fills}</b> fills was re-checked by an independent post-trade auditor and the cash/holdings ledger was rebuilt from the order log
        (${h.ledger_matches ? "matches" : "DOES NOT match"}). <b>${h.rejections}</b> proposals were blocked by the compliance gate. The audit trail is hash-chained — head <span class="mono">${esc(h.chain_head.slice(0, 16))}…</span></p></div>
      <div class="kpis">
        ${kpi("Executed breaches", h.post_trade_breaches, h.ledger_matches ? "ledger reconciled ✓" : "ledger mismatch", clean ? "good" : "bad")}
        ${kpi("Total NAV", inrC(h.final_nav), `from ${inrC(h.start_nav)} (flows incl.)`)}
        ${kpi("Avg return (TWR)", spct(h.avg_return), `${spct(h.avg_annualized)} annualised`, h.avg_return >= 0 ? "good" : "bad")}
        ${kpi("Avg Sharpe", num(h.avg_sharpe, 2), `vol ${pct(h.avg_volatility)}`)}
        ${kpi("Avg max drawdown", pct(h.avg_drawdown), `CVaR95 ${pct(h.avg_cvar, 2)} / day`)}
        ${kpi("Orders", `${h.fills} <small style="display:inline">filled</small>`, `${h.rejections} rejected · ${h.warnings} risk warnings`)}
      </div>
      <div class="grid g2">
        <div class="card"><h2>Growth of 100 · time-weighted</h2><div class="sub">Average per risk profile, cash-flow adjusted, vs a policy-blind equal-weight index. Shaded bands are market regimes.</div>
          ${legend(ser)}<div class="chart" id="growth"></div></div>
        <div class="card"><h2>Why trades were blocked</h2><div class="sub">Rejections by reason code (fail-closed gate)</div>
          ${hbars(Object.entries(o.rejection_reasons).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: nice(k), value: v })), "var(--bad)")}
          <h2 style="margin-top:20px">Risk profiles</h2><div class="sub">Averages across accounts</div>
          <div class="tw"><table><thead><tr><th>Profile</th><th class="n">#</th><th class="n">Return</th><th class="n">Sharpe</th><th class="n">Max DD</th></tr></thead><tbody>
          ${o.profiles.map((p) => `<tr><td><span class="tag"><i class="dot" style="background:${COLORS[p.risk]}"></i>${nice(p.risk)}</span></td><td class="n">${p.accounts}</td><td class="n ${cls(p.avg_return)}">${spct(p.avg_return)}</td><td class="n">${num(p.avg_sharpe, 2)}</td><td class="n neg">${pct(p.avg_drawdown)}</td></tr>`).join("")}
          </tbody></table></div></div>
      </div>
      <div class="grid g-eq" style="margin-top:16px">
        <div class="card"><h2>Rebalancing strategies</h2><div class="sub">Same market path, same policies — only the trading cadence differs.</div><div id="strat" class="muted"><span class="spin"></span>Comparing…</div></div>
        <div class="card"><h2>How a trade gets made</h2><div class="sub">Agents propose, only the independent gate can authorise.</div>
          <div class="pipe"><div class="node"><b>Market agent</b><span>prices, vol, regime</span></div><span class="arrow">→</span>
          <div class="node"><b>Optimizer</b><span>target weights, drift bands, sells first</span></div><span class="arrow">→</span>
          <div class="node gate"><b>Compliance gate</b><span>projects post-trade state; fail-closed</span></div><span class="arrow">→</span>
          <div class="node"><b>Execution</b><span>atomic, idempotent, fees</span></div><span class="arrow">→</span>
          <div class="node"><b>Audit</b><span>hash-chained, replayed</span></div></div></div>
      </div>`;
    lineChart($("#growth"), { series: ser, regimes: o.regimes, yFmt: (v) => v.toFixed(1) });
    api("strategies").then((s) => {
      const el = $("#strat"); if (!el) return;
      el.className = "tw";
      el.innerHTML = `<table><thead><tr><th>Strategy</th><th class="n">Return</th><th class="n">Sharpe</th><th class="n">Max DD</th><th class="n">Fees</th><th class="n">Fills</th></tr></thead><tbody>${s.strategies.map((x) => `<tr><td>${nice(x.strategy)}${x.strategy === "adaptive" ? ' <span class="chip good">live</span>' : ""}</td><td class="n ${cls(x.avg_return)}">${spct(x.avg_return)}</td><td class="n">${num(x.avg_sharpe, 2)}</td><td class="n neg">${pct(x.avg_drawdown)}</td><td class="n">${inrC(x.fees)}</td><td class="n">${x.fills}</td></tr>`).join("")}</tbody></table>`;
    }).catch(() => {});
  },

  async accounts(sel) {
    loading();
    const o = await api("overview");
    let sort = { k: "client_id", dir: 1 }, risk = "", q = "";
    const draw = () => {
      let rows = o.accounts.filter((a) => (!risk || a.risk === risk) && (!q || a.client_id.toLowerCase().includes(q)));
      rows.sort((a, b) => (a[sort.k] > b[sort.k] ? 1 : a[sort.k] < b[sort.k] ? -1 : 0) * sort.dir);
      const th = (k, t, n = true) => `<th class="sortable ${n ? "n" : ""}" data-k="${k}">${t}${sort.k === k ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</th>`;
      $("#acctbl").innerHTML = `<table><thead><tr>${th("client_id", "Client", false)}${th("risk", "Profile", false)}${th("final_nav", "NAV")}${th("return", "Return")}${th("sharpe", "Sharpe")}${th("drawdown", "Max DD")}${th("fills", "Fills")}${th("rejections", "Rejected")}${th("warnings", "Warnings")}</tr></thead><tbody>
        ${rows.map((a) => `<tr class="click ${a.client_id === sel ? "sel" : ""}" data-id="${a.client_id}"><td class="mono">${a.client_id}</td><td><span class="tag"><i class="dot" style="background:${COLORS[a.risk]}"></i>${nice(a.risk)}</span></td><td class="n">${inrC(a.final_nav)}</td><td class="n ${cls(a["return"])}">${spct(a["return"])}</td><td class="n">${num(a.sharpe, 2)}</td><td class="n neg">${pct(a.drawdown)}</td><td class="n">${a.fills}</td><td class="n">${a.rejections}</td><td class="n">${a.warnings}</td></tr>`).join("") || `<tr><td colspan="9" class="empty">No accounts match</td></tr>`}</tbody></table>`;
      $$("#acctbl th.sortable").forEach((t) => t.onclick = () => { sort = { k: t.dataset.k, dir: sort.k === t.dataset.k ? -sort.dir : 1 }; draw(); });
      $$("#acctbl tr.click").forEach((t) => t.onclick = () => { location.hash = `#accounts/${t.dataset.id}`; });
    };
    view.innerHTML = `<div class="card"><div class="filters"><label>Search<input id="aq" placeholder="CLIENT_0…"></label><label>Profile<select id="ar"><option value="">All</option><option>conservative</option><option>balanced</option><option>growth</option></select></label><span class="muted">${o.accounts.length} accounts — click a row for the full portfolio view</span></div><div class="tw" id="acctbl" style="max-height:340px;overflow:auto"></div></div><div id="detail" style="margin-top:16px"></div>`;
    $("#aq").oninput = (e) => { q = e.target.value.toLowerCase(); draw(); };
    $("#ar").onchange = (e) => { risk = e.target.value; draw(); };
    draw();
    if (sel) {
      $("#detail").innerHTML = `<div class="loading"><span class="spin"></span>Loading ${esc(sel)}…</div>`;
      const a = await api(`account/${encodeURIComponent(sel)}`);
      $("#detail").innerHTML = accountDetail(a);
      const d = $("#detail");
      lineChart($("#g1", d), { series: [{ name: sel, color: COLORS[a.profile.risk], values: a.growth }, { name: "Equal-weight index", color: COLORS.benchmark, values: a.benchmark, dash: true }], height: 230 });
      lineChart($("#g2", d), { series: [{ name: "Drawdown", color: "var(--bad)", values: a.drawdown.map((x) => x * 100) }], height: 230, yFmt: (v) => v.toFixed(1) + "%", area: true, zero: true });
      d.scrollIntoView({ behavior: "smooth", block: "start" });
    } else $("#detail").innerHTML = `<div class="card empty">Select an account above to inspect holdings, policy limits, VaR and its decision history.</div>`;
  },

  async lab() {
    loading();
    const o = await api("overview");
    const opts = (arr, f) => arr.map(f).join("");
    const ASSETS = [["GOV01", "Government Bond"], ["GOV02", "Short Treasury"], ["CORP01", "Investment Grade Bond"], ["CORP02", "Corporate Bond Fund"], ["EQ01", "Large Cap ETF"], ["EQ02", "Dividend ETF"], ["EQ03", "Global Equity ETF"], ["EQ04", "Small Cap ETF"], ["GOLD", "Gold ETF"], ["REIT", "Property Fund"], ["CASH_EQ", "Money Market Fund"], ["INTL_BOND", "International Bond"]];
    view.innerHTML = `<div class="card"><h2>Pre-trade compliance lab</h2><div class="sub">Dry-run any order against an account's current book. This calls the <b>real</b> compliance gate; nothing is executed or stored. Use overrides to change the rules live and watch verdicts flip.</div>
      <div class="presets"><span class="muted">Try:</span>
        <button class="ghost" data-p='{"client":"CLIENT_001","asset":"EQ01","side":"buy","notional":50000}'>Equity for a conservative client</button>
        <button class="ghost" data-p='{"client":"CLIENT_002","asset":"EQ04","side":"buy","notional":200000}'>Oversized small-cap buy</button>
        <button class="ghost" data-p='{"client":"CLIENT_002","asset":"GOV01","side":"sell","notional":900000}'>Sell more than held (short)</button>
        <button class="ghost" data-p='{"client":"CLIENT_003","asset":"GOV02","side":"buy","notional":5000}'>Small bond buy</button></div>
      <form id="wf"><div class="formgrid">
        <label>Client<select name="client_id">${opts(o.accounts, (a) => `<option value="${a.client_id}">${a.client_id} · ${a.risk}</option>`)}</select></label>
        <label>Asset<select name="asset_id">${opts(ASSETS, (a) => `<option value="${a[0]}">${a[0]} · ${a[1]}</option>`)}</select></label>
        <label>Side<select name="side"><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
        <label>Notional (₹)<input name="notional" type="number" min="1" step="1000" value="50000"></label></div>
        <details class="adv" open style="margin-bottom:12px"><summary>Live rule overrides (optional)</summary><div class="formgrid" style="margin-top:6px">
          <label>Max equity weight<input name="max_equity_weight" type="number" step="0.01" min="0" max="1" placeholder="client policy"></label>
          <label>Min cash weight<input name="min_cash_weight" type="number" step="0.01" min="0" max="1" placeholder="client policy"></label>
          <label>Max single asset<input name="max_single_asset_weight" type="number" step="0.01" min="0" max="1" placeholder="client policy"></label>
          <label>Max order notional<input name="max_order_notional_weight" type="number" step="0.01" min="0" max="1" placeholder="client policy"></label>
          <label>Restrict asset<select name="restrict_asset"><option value="">none</option>${opts(ASSETS, (a) => `<option>${a[0]}</option>`)}</select></label></div></details>
        <button class="primary" type="submit">Evaluate order</button></form><div id="wfout" style="margin-top:18px"></div></div>`;
    const form = $("#wf");
    const run = async (ev) => {
      ev && ev.preventDefault();
      const f = new FormData(form), body = { client_id: f.get("client_id"), asset_id: f.get("asset_id"), side: f.get("side"), notional: Number(f.get("notional")), overrides: {} };
      for (const k of ["max_equity_weight", "min_cash_weight", "max_single_asset_weight", "max_order_notional_weight"]) if (f.get(k) !== "") body.overrides[k] = Number(f.get(k));
      if (f.get("restrict_asset")) body.restrict_asset = f.get("restrict_asset");
      $("#wfout").innerHTML = `<span class="spin"></span>Checking…`;
      try {
        const r = await api("whatif", {}, { method: "POST", body });
        const rows = [["Cash weight", r.before.cash_weight, r.after.cash_weight, r.limits.min_cash_weight, "min"], ["Equity weight", r.before.equity_weight, r.after.equity_weight, r.limits.max_equity_weight, "max"]];
        $("#wfout").innerHTML = `<div class="verdict ${r.approved ? "ok" : "no"}"><span class="big">${r.approved ? "✔ APPROVED" : "✖ REJECTED"}</span><span>${r.order.side} ${inr(r.order.notional)} of ${esc(r.order.asset_id)} @ ${num(r.order.price, 2)} · fee ${inr(r.order.fee)}</span></div>
          <div class="grid g-eq"><div><h3>${r.approved ? "All rules passed" : "Rules that blocked it"}</h3>
          ${r.reasons.length ? `<ul class="reasons">${r.reasons.map((x, i) => `<li><span class="chip bad">${esc(r.codes[i])}</span>${esc(x)}</li>`).join("")}</ul>` : `<div class="muted" style="padding:10px 0">Asset eligibility, liquidity, order size, cash, shorting, single-asset, issuer, equity and minimum-cash limits all hold on the projected post-trade portfolio.</div>`}</div>
          <div><h3>Projected effect</h3><div class="tw"><table><thead><tr><th>Metric</th><th class="n">Before</th><th class="n">After</th><th class="n">Limit</th></tr></thead><tbody>
            ${rows.map(([n, b, a, l, k]) => { const bad = k === "max" ? a > l + 1e-9 : a < l - 1e-9; return `<tr><td>${n}</td><td class="n">${pct(b)}</td><td class="n ${bad ? "neg" : ""}">${pct(a)}</td><td class="n muted">${k === "max" ? "≤" : "≥"} ${pct(l, 1)}</td></tr>`; }).join("")}
            <tr><td>${esc(r.order.asset_id)} weight</td><td class="n muted">—</td><td class="n ${r.after.asset_weight > r.limits.max_single_asset_weight + 1e-9 ? "neg" : ""}">${pct(r.after.asset_weight)}</td><td class="n muted">≤ ${pct(r.limits.max_single_asset_weight, 1)}</td></tr>
            <tr><td>NAV</td><td class="n">${inrC(r.before.nav)}</td><td class="n">${inrC(r.after.nav)}</td><td class="n muted">—</td></tr></tbody></table></div></div></div>`;
      } catch (e) { $("#wfout").innerHTML = `<div class="error">${esc(e.message)}</div>`; }
    };
    form.onsubmit = run;
    $$(".presets button").forEach((b) => b.onclick = () => { const p = JSON.parse(b.dataset.p); form.client_id.value = p.client; form.asset_id.value = p.asset; form.side.value = p.side; form.notional.value = p.notional; run(); });
  },

  async stress() {
    loading("Stress-testing every account and replaying 6 scenarios…");
    const [st, sc] = await Promise.all([api("stress"), api("scenarios")]);
    const ser = sc.scenarios.map((s, i) => ({ name: nice(s.scenario), color: SCEN_COLORS[i], values: s.nav_growth, dash: i === 0 }));
    view.innerHTML = `<div class="grid g-eq">
      <div class="card"><h2>Instant shock on today's books</h2><div class="sub">Average account loss if the shock hit right now, by risk profile. “Flagged” accounts would drift outside a policy limit (passive breach, no trade involved).</div>
        <div class="tw"><table><thead><tr><th>Shock</th><th class="n">Conservative</th><th class="n">Balanced</th><th class="n">Growth</th><th class="n">Worst</th><th class="n">Flagged</th></tr></thead><tbody>
        ${st.scenarios.map((s) => `<tr><td>${esc(s.label)}</td>${["conservative", "balanced", "growth"].map((r) => `<td class="n ${cls(s.by_risk[r])}">${spct(s.by_risk[r])}</td>`).join("")}<td class="n neg" title="${s.worst_account}">${spct(s.worst_loss_pct)}</td><td class="n">${s.accounts_flagged}</td></tr>`).join("")}</tbody></table></div>
        <div class="sub" style="margin-top:12px">Total book impact</div>${hbars(st.scenarios.map((s) => ({ label: s.label, value: Math.abs(s.total_loss) })), "var(--bad)", inrC)}</div>
      <div class="card"><h2>Scenario replays</h2><div class="sub">Full ${state.params.days || 504}-day re-runs; every one is re-audited for breaches.</div>
        <div class="tw"><table><thead><tr><th>Scenario</th><th class="n">Return</th><th class="n">Worst DD</th><th class="n">Fills</th><th class="n">Breaches</th></tr></thead><tbody>
        ${sc.scenarios.map((s) => `<tr><td>${nice(s.scenario)}</td><td class="n ${cls(s.avg_return)}">${spct(s.avg_return)}</td><td class="n neg">${pct(s.worst_drawdown)}</td><td class="n">${s.fills}</td><td class="n"><span class="chip ${s.breaches === 0 && s.ledger_matches ? "good" : "bad"}">${s.breaches}${s.ledger_matches ? "" : " ledger ✖"}</span></td></tr>`).join("")}</tbody></table></div></div></div>
      <div class="card" style="margin-top:16px"><h2>Growth of 100 across scenarios</h2><div class="sub">Average time-weighted path over all accounts.</div>${legend(ser)}<div class="chart" id="sc"></div></div>
      ${st.scenarios.some((s) => s.flag_examples.length) ? `<div class="card" style="margin-top:16px"><h2>Examples of passive limit drift under shock</h2><div class="sub">Market moves, not trades, push these accounts past a limit — the optimizer would be asked to de-risk.</div><div class="tw"><table><tbody>${st.scenarios.flatMap((s) => s.flag_examples.slice(0, 2).map((f) => `<tr><td>${esc(s.label)}</td><td class="mono">${f.client_id}</td><td>${f.flags.map((x) => `<span class="chip warn">${esc(x)}</span>`).join(" ")}</td></tr>`)).join("")}</tbody></table></div></div>` : ""}`;
    lineChart($("#sc"), { series: ser, yFmt: (v) => v.toFixed(1) });
  },

  async audit() {
    loading("Loading audit trail…");
    const o = await api("overview");
    const st = { client: "", type: "", code: "", offset: 0, limit: 25 };
    view.innerHTML = `<div class="grid g-eq" style="margin-bottom:16px"><div class="card"><h2>Tamper-evident ledger</h2><div class="sub">Each event stores SHA-256(previous hash + event). Editing, inserting or deleting any past event breaks every later link.</div>
        <div class="muted">Head: <span class="mono hash" id="head">${esc(o.headline.chain_head)}</span></div>
        <div class="presets" style="margin-top:12px"><button class="primary" id="ver">Verify chain</button><label style="flex-direction:row;align-items:center;gap:8px">Tamper with event # <input id="tix" type="number" min="0" value="5" style="width:84px"></label><button class="ghost" id="tam">Simulate tampering</button></div><div id="verout"></div></div>
      <div class="card"><h2>Decision log</h2><div class="sub">${o.headline.events} events: fills, rejections with reasons, withdrawals and risk warnings.</div><div id="counts"></div></div></div>
      <div class="card"><div class="filters"><label>Client<select id="fc"><option value="">All</option>${o.accounts.map((a) => `<option>${a.client_id}</option>`).join("")}</select></label>
        <label>Type<select id="ft"><option value="">All</option><option>filled</option><option>rejected</option><option>risk_warning</option><option>risk_resolved</option><option>withdrawal</option></select></label>
        <label>Reason code<select id="fr"><option value="">All</option>${["FILLED", "INSUFFICIENT_CASH", "ASSET_CONCENTRATION", "EQUITY_EXPOSURE", "ISSUER_CONCENTRATION", "RESTRICTED_ASSET", "ORDER_NOTIONAL", "MINIMUM_LIQUIDITY", "STALE_OR_INVALID_PRICE", "LEVERAGE_OR_SHORTING", "DUPLICATE_ORDER", "CASH_RESERVE_WARNING"].map((c) => `<option>${c}</option>`).join("")}</select></label></div>
        <div class="tw" id="events"></div><div class="pager"><button class="ghost" id="prev">← Prev</button><button class="ghost" id="next">Next →</button><span class="muted" id="pg"></span></div></div>`;
    const load = async () => {
      const a = await api("audit", { client: st.client, type: st.type, code: st.code, offset: st.offset, limit: st.limit });
      $("#counts").innerHTML = hbars(Object.entries(a.counts).map(([k, v]) => ({ label: nice(k), value: v })));
      const tone = { filled: "good", rejected: "bad", risk_warning: "warn" };
      $("#events").innerHTML = `<table><thead><tr><th class="n">#</th><th class="n">Day</th><th>Client</th><th>Event</th><th>Detail</th><th>Order</th><th>Hash</th></tr></thead><tbody>${a.events.map((e) => `<tr><td class="n mono">${e.index}</td><td class="n">${e.day}</td><td class="mono">${e.client_id}</td><td><span class="chip ${tone[e.type] || "neutral"}">${esc(e.type)}</span></td><td>${esc(e.message)}${e.code && e.code !== "FILLED" ? ` <span class="muted mono">${esc(e.code)}</span>` : ""}</td><td class="mono muted">${esc(e.order_id)}</td><td class="mono hash">${esc(e.hash)}</td></tr>`).join("") || `<tr><td colspan="7" class="empty">No events</td></tr>`}</tbody></table>`;
      $("#pg").textContent = `${a.total ? a.offset + 1 : 0}–${Math.min(a.total, a.offset + a.limit)} of ${a.total}`;
      $("#prev").disabled = a.offset === 0; $("#next").disabled = a.offset + a.limit >= a.total;
    };
    $("#fc").onchange = (e) => { st.client = e.target.value; st.offset = 0; load(); };
    $("#ft").onchange = (e) => { st.type = e.target.value; st.offset = 0; load(); };
    $("#fr").onchange = (e) => { st.code = e.target.value; st.offset = 0; load(); };
    $("#prev").onclick = () => { st.offset = Math.max(0, st.offset - st.limit); load(); };
    $("#next").onclick = () => { st.offset += st.limit; load(); };
    const verify = async (tamper) => {
      const r = await api("audit/verify", tamper != null ? { tamper } : {});
      $("#verout").innerHTML = `<div class="verdict ${r.ok ? "ok" : "no"}" style="margin:12px 0 0"><span class="big">${r.ok ? "✔ Chain intact" : "✖ Tampering detected"}</span><span>${r.ok ? `${r.events} events verified` : `first broken link at event #${r.first_broken_index}${r.tampered_index != null ? " — exactly the edited event" : ""}`}</span></div>`;
    };
    $("#ver").onclick = () => verify(null);
    $("#tam").onclick = () => verify(Number($("#tix").value));
    await load();
  },

  async invariants() {
    view.innerHTML = `<div class="card"><h2>Adversarial invariant fuzzer</h2><div class="sub">Throws randomised hostile orders (oversized, short, stale-priced, wrong-client, zero-qty, restricted, duplicates) at random accounts through the real execution path, then checks every outcome against an independently-written rule oracle.</div>
      <form id="fz" class="filters"><label>Orders<input name="trials" type="number" min="100" max="50000" value="5000"></label><label>Seed<input name="seed" type="number" min="0" value="1"></label><button class="primary" type="submit">Run fuzzer</button></form><div id="fzout" class="muted">Press “Run fuzzer”.</div></div>
      <div class="card" style="margin-top:16px"><h2>System invariants</h2><div class="sub">Where each guarantee is enforced and proven.</div><div class="tw"><table><thead><tr><th>ID</th><th>Invariant</th><th>Enforced by</th><th>Proven by</th></tr></thead><tbody>
      ${[["INV-01", "No unapproved execution", "ExecutionAgent only fills after ComplianceAgent approves", "Fuzzer · post-trade audit"], ["INV-02", "Account isolation", "Per-client Portfolio; orders carry client id", "Unit test · client-mismatch fuzz"], ["INV-03", "No negative cash", "Fee-inclusive projected cash check", "Fuzzer · simulation guard"], ["INV-04", "No unauthorised shorts", "Short-sale gate on projected holdings", "Fuzzer"], ["INV-05", "Asset eligibility", "Permitted classes + restricted list", "Unit tests · oracle"], ["INV-06", "Allocation bounds", "Projected single-asset / equity limits", "Oracle on every fill"], ["INV-07", "Issuer concentration", "Projected issuer exposure", "Oracle on every fill"], ["INV-08", "Minimum cash", "Projected cash weight", "Oracle on every fill"], ["INV-09", "No duplicate fills", "Order-id idempotency set", "Fuzzer replay"], ["INV-10", "Atomic execution", "State mutated only after approval", "Fuzzer state diff"], ["INV-11", "Stale data blocks trading", "Order price must equal snapshot", "Fuzzer · unit test"], ["INV-12", "Auditability", "Every decision logged + hash-chained", "Chain verification"]]
        .map((r) => `<tr><td class="mono">${r[0]}</td><td>${r[1]}</td><td class="muted">${r[2]}</td><td class="muted">${r[3]}</td></tr>`).join("")}</tbody></table></div></div>`;
    const go = async (e) => {
      e && e.preventDefault();
      const f = new FormData($("#fz"));
      $("#fzout").innerHTML = `<span class="spin"></span>Fuzzing…`;
      try {
        const r = await api("fuzz", { trials: f.get("trials"), seed: f.get("seed") });
        $("#fzout").innerHTML = `<div class="verdict ${r.violations ? "no" : "ok"}"><span class="big">${r.violations ? `✖ ${r.violations} violations` : "✔ 0 violations"}</span><span>${r.trials.toLocaleString()} orders · ${r.fills.toLocaleString()} filled · ${r.rejections.toLocaleString()} rejected · ${r.runtime_seconds}s</span></div>
          <div class="grid g-eq"><div class="tw"><table><thead><tr><th>Invariant</th><th class="n">Checked</th><th class="n">Violations</th></tr></thead><tbody>${r.invariants.map((i) => `<tr><td><span class="mono">${i.id}</span> ${esc(i.name)}</td><td class="n">${i.checked.toLocaleString()}</td><td class="n"><span class="chip ${i.violations ? "bad" : "good"}">${i.violations}</span></td></tr>`).join("")}</tbody></table></div>
          <div><h3 style="margin-bottom:6px">Why the gate said no</h3>${hbars(Object.entries(r.rejection_reasons).map(([k, v]) => ({ label: nice(k), value: v })), "var(--bad)")}</div></div>
          ${r.samples.length ? `<pre class="mono">${esc(r.samples.join("\n"))}</pre>` : ""}`;
      } catch (err) { $("#fzout").innerHTML = `<div class="error">${esc(err.message)}</div>`; }
    };
    $("#fz").onsubmit = go;
  },
};

function accountDetail(a) {
  const m = a.metrics, al = a.allocation, v = a.var, p = a.policy;
  const slices = Object.entries(al.classes).filter(([, w]) => w > 0.0005).map(([k, w]) => ({ label: nice(k), value: w, color: CLASS_COLORS[k] || "#999" }));
  return `<div class="card" style="margin-bottom:16px"><div style="display:flex;gap:14px;align-items:center;flex-wrap:wrap"><h2 style="font-size:18px">${esc(a.client_id)}</h2><span class="chip neutral">${nice(a.profile.risk)}</span><span class="muted">${nice(a.profile.objective)} · starting ${inrC(a.profile.capital)} · NAV now ${inrC(a.nav_now)}</span></div></div>
  <div class="kpis">${kpi("Return (TWR)", spct(m["return"]), `${spct(m.annualized_return)} annualised`, m["return"] >= 0 ? "good" : "bad")}${kpi("Sharpe", num(m.sharpe, 2), `vol ${pct(m.volatility)}`)}${kpi("Max drawdown", pct(m.max_drawdown), `CVaR95 ${pct(m.cvar_95_loss)} / day`)}${kpi("Turnover", num(m.turnover, 2) + "×", `${a.order_count} fills · fees ${inr(a.fees)}`)}</div>
  <div class="grid g-eq"><div class="card"><h2>Growth vs market</h2>${legend([{ name: a.client_id, color: COLORS[a.profile.risk] }, { name: "Equal-weight index", color: COLORS.benchmark, dash: 1 }])}<div class="chart" id="g1"></div></div>
  <div class="card"><h2>Drawdown</h2><div class="sub">Peak-to-trough, daily marked-to-market NAV</div><div class="chart" id="g2"></div></div></div>
  <div class="grid g-eq" style="margin-top:16px"><div class="card"><h2>Allocation</h2><div class="sub">${al.effective_positions.toFixed(1)} effective positions (HHI ${al.hhi.toFixed(2)})</div>
    <div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">${donut(slices)}<div>${slices.map((s) => `<div class="tag" style="margin:3px 0"><i class="dot" style="background:${s.color}"></i>${s.label} <b class="num">${pct(s.value, 1)}</b></div>`).join("")}</div></div>
    <div class="tw" style="margin-top:12px"><table><thead><tr><th>Asset</th><th class="n">Weight</th><th class="n">Value</th><th class="n">Unrealised</th></tr></thead><tbody>${al.holdings.map((h) => `<tr><td>${esc(h.name)} <span class="muted mono">${h.asset_id}</span></td><td class="n">${pct(h.weight, 1)}</td><td class="n">${inrC(h.value)}</td><td class="n ${cls(h.unrealized)}">${inrC(h.unrealized)}</td></tr>`).join("")}<tr><td>Cash</td><td class="n">${pct(al.cash_weight, 1)}</td><td class="n">${inrC(al.cash)}</td><td class="n muted">—</td></tr></tbody></table></div></div>
  <div class="card"><h2>Policy limits</h2><div class="sub">Current usage against this client's Investment Policy Statement</div>
    ${a.limits.map((l) => { const over = l.kind === "max" ? l.used > l.limit + 1e-9 : l.used < l.limit - 1e-9; const scale = Math.max(l.limit * 1.4, l.used * 1.05, 0.01); return `<div class="limit"><div class="row"><span>${l.name}</span><span class="num">${pct(l.used, 1)} <span class="muted">${l.kind === "max" ? "≤" : "≥"} ${pct(l.limit, 1)}</span> ${over ? '<span class="chip warn" title="Market drift moved the weight past the limit; no trade caused it.">passive drift</span>' : '<span class="chip good">ok</span>'}</span></div><div class="track"><div class="fill" style="width:${Math.min(100, (l.used / scale) * 100)}%;background:${over ? "var(--warn)" : "var(--good)"}"></div><div class="mark" style="left:${(l.limit / scale) * 100}%"></div></div></div>`; }).join("")}
    <h2 style="margin-top:18px">Value at risk (1-day)</h2><div class="tw"><table><thead><tr><th></th><th class="n">95%</th><th class="n">99%</th></tr></thead><tbody>
      <tr><td>Historical VaR</td><td class="n">${pct(v.hist_var_95, 3)}</td><td class="n">${pct(v.hist_var_99, 3)}</td></tr><tr><td>Historical CVaR</td><td class="n">${pct(v.hist_cvar_95, 3)}</td><td class="n">${pct(v.hist_cvar_99, 3)}</td></tr><tr><td>Parametric (normal) VaR</td><td class="n">${pct(v.param_var_95, 3)}</td><td class="n">${pct(v.param_var_99, 3)}</td></tr></tbody></table></div>
    <div class="sub" style="margin-top:6px">Worst day ${pct(-v.worst_day, 2)} · best day ${spct(v.best_day)}. Parametric &lt; historical ⇒ fat tails.</div></div></div>
  <div class="grid g-eq" style="margin-top:16px"><div class="card"><h2>Recent executed orders</h2><div class="tw" style="max-height:300px;overflow:auto"><table><thead><tr><th class="n">Day</th><th>Side</th><th>Asset</th><th class="n">Notional</th></tr></thead><tbody>${a.orders.slice().reverse().map((o) => `<tr><td class="n">${o.day}</td><td><span class="chip ${o.side === "BUY" ? "good" : "warn"}">${o.side}</span></td><td class="mono">${o.asset_id}</td><td class="n">${inrC(o.notional)}</td></tr>`).join("") || `<tr><td colspan="4" class="empty">No fills</td></tr>`}</tbody></table></div></div>
  <div class="card"><h2>Rejections, warnings &amp; withdrawals</h2><div class="tw" style="max-height:300px;overflow:auto"><table><tbody>${a.events.slice().reverse().map((e) => `<tr><td class="n">d${e.day}</td><td><span class="chip ${e.type === "rejected" ? "bad" : e.type === "risk_warning" ? "warn" : "neutral"}">${esc(e.type)}</span></td><td>${esc(e.message)}</td></tr>`).join("") || `<tr><td class="empty">None</td></tr>`}</tbody></table></div></div></div>
  <div class="card" style="margin-top:16px"><h2>Investment Policy Statement</h2><div class="tw"><table><tbody>${Object.entries(p).map(([k, val]) => `<tr><td class="muted">${esc(k)}</td><td class="mono">${esc(Array.isArray(val) ? val.join(", ") || "—" : val)}</td></tr>`).join("")}</tbody></table></div></div>`;
}

/* ---------- router ---------- */
let routeToken = 0;
async function route() {
  const [tab, arg] = (location.hash.replace(/^#/, "") || "overview").split("/");
  const name = VIEWS[tab] ? tab : "overview";
  $$("#tabs a").forEach((a) => a.classList.toggle("on", a.dataset.tab === name));
  const token = ++routeToken;
  try { await VIEWS[name](arg ? decodeURIComponent(arg) : undefined); } catch (e) { if (token === routeToken) fail(e); }
}
window.addEventListener("hashchange", route);
$("#controls").addEventListener("submit", async (e) => {
  e.preventDefault();
  readParams(); state.cache.clear();
  const b = $("#run"); b.disabled = true; b.textContent = "Running…";
  try { await route(); } finally { b.disabled = false; b.textContent = "Run simulation"; }
});

/* theme */
(() => {
  const root = document.documentElement;
  try { const t = localStorage.getItem("theme"); if (t) root.dataset.theme = t; } catch (_) {}
  $("#theme").onclick = () => {
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (_) {}
  };
})();

readParams();
route();
