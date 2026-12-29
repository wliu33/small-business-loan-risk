const $ = (s) => document.querySelector(s);
const pct = (v, d = 1) => `${(v * 100).toFixed(d)}%`;
const num = (v) => Math.round(v).toLocaleString("en-US");
const money = (v) => (v >= 1e9 ? `$${(v / 1e9).toFixed(1)} billion` : `$${num(v / 1e6)} million`);
const el = (tag, attrs = {}, text) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  if (text !== undefined) e.textContent = text;
  return e;
};
const small = matchMedia("(max-width: 640px)");

// One tooltip shared by every chart. Works with a mouse, a tap, or the keyboard.
const tip = $("#tip");
function hint(node, text) {
  const show = (x, y) => {
    tip.textContent = text; tip.hidden = false;
    const b = tip.getBoundingClientRect();
    tip.style.left = `${Math.max(8, Math.min(innerWidth - b.width - 8, x - b.width / 2))}px`;
    tip.style.top = `${y - b.height - 14 < 8 ? y + 18 : y - b.height - 14}px`;
  };
  node.addEventListener("pointermove", (e) => show(e.clientX, e.clientY));
  node.addEventListener("pointerleave", () => { tip.hidden = true; });
  node.addEventListener("focus", () => { if (node.matches(":focus-visible")) { const r = node.getBoundingClientRect(); show(r.left + r.width / 2, r.top + 20); } });
  node.addEventListener("blur", () => { tip.hidden = true; });
}
addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });

let data, year = 2007, by = "by_sector";

function drawYears() {
  const rows = data.by_year, W = small.matches ? 420 : 860, H = 300, L = 40, B = 34, T = 26, top = 0.3;
  const step = (W - L) / rows.length, y = (v) => H - B - (v / top) * (H - B - T);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": "Loan defaults by approval year" });
  for (const v of [0, 0.1, 0.2, 0.3]) {
    svg.append(el("line", { x1: L, x2: W, y1: y(v), y2: y(v), stroke: "#dfe4ee" }), el("text", { x: L - 8, y: y(v) + 5, "text-anchor": "end" }, pct(v, 0)));
  }
  rows.forEach((r, i) => {
    const rate = r.bad_loans / r.loans, x = L + i * step, on = r.fiscal_year === year, w = Math.min(28, step - 4);
    const g = el("g", { class: "hit", tabindex: 0, role: "button", "aria-pressed": on, "aria-label": `${r.fiscal_year}: ${pct(rate)} defaulted` });
    g.append(
      el("rect", { x, y: T - 20, width: step, height: H - T + 20, fill: "transparent" }),
      el("path", { class: "focus", d: `M${x + (step - w) / 2} ${H - B}V${y(rate) + 4}q0 -4 4 -4h${w - 8}q4 0 4 4V${H - B}z`, fill: on ? "#2563eb" : "#a9c3f7" }),
    );
    if (on) g.append(el("text", { x: x + step / 2, y: y(rate) - 8, "text-anchor": "middle", class: "strong" }, pct(rate)));
    if (on || r.fiscal_year % (small.matches ? 5 : 3) === 0 && Math.abs(r.fiscal_year - year) > (small.matches ? 2 : 1)) g.append(el("text", { x: x + step / 2, y: H - 10, "text-anchor": "middle", ...(on && { class: "strong" }) }, r.fiscal_year));
    const pick = () => { year = r.fiscal_year; tip.hidden = true; drawYears(); drawSplit(); };
    g.addEventListener("click", pick);
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); $("#years [aria-pressed=true]").focus(); }
    });
    hint(g, `${r.fiscal_year}: ${num(r.bad_loans)} of ${num(r.loans)} loans defaulted (${pct(rate)})`);
    svg.append(g);
  });
  $("#years").replaceChildren(svg);
}

const STATES = { AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut", DE: "Delaware", DC: "Washington, DC", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa", KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota", MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey", NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon", PA: "Pennsylvania", PR: "Puerto Rico", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming", GU: "Guam", VI: "Virgin Islands" };

function drawSplit() {
  const key = { by_sector: "sector", by_size: "size", by_state: "state" }[by];
  let rows = data[by].filter((r) => r.fiscal_year === year && r.loans >= 200).map((r) => ({ name: r[key], rate: r.bad_loans / r.loans, ...r }));
  if (by === "by_size") rows.sort((a, b) => a.name.localeCompare(b.name));
  else rows.sort((a, b) => b.rate - a.rate);
  const all = rows.length;
  if (by === "by_state") rows = rows.slice(0, 12);
  const names = { by_sector: "by industry", by_size: "by loan size", by_state: "by state" };
  $("#split-title").textContent = `Loans from ${year}, ${names[by]}`;
  $("#split-sub").textContent = `Share that defaulted within 5 years. ${by === "by_state" ? `Top 12 of the ${all} states with` : "Only groups with"} at least 200 loans that year.`;
  const max = Math.max(...rows.map((r) => r.rate));
  $("#split").replaceChildren(...rows.map((r) => {
    const div = document.createElement("div"), label = document.createElement("span"), track = document.createElement("div"), bar = document.createElement("i"), value = document.createElement("span");
    div.className = "bar"; track.className = "track";
    label.textContent = by === "by_size" ? r.name.slice(3) : by === "by_state" ? STATES[r.name] || r.name : r.name;
    bar.style.width = `calc((100% - 64px) * ${r.rate / max})`; value.textContent = pct(r.rate);
    track.append(bar, value); div.append(label, track);
    hint(div, `${num(r.bad_loans)} of ${num(r.loans)} loans, ${money(r.dollars)} lent`);
    return div;
  }));
}

function drawGroups() {
  const rows = data.groups, W = small.matches ? 420 : 860, H = 300, L = 40, B = 46, T = 20, top = 0.1;
  const step = (W - L) / 10, y = (v) => H - B - (v / top) * (H - B - T), w = Math.min(44, step - 6);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": "Predicted and actual share of loans that defaulted in ten risk groups" });
  for (const v of [0, 0.05, 0.1]) svg.append(el("line", { x1: L, x2: W, y1: y(v), y2: y(v), stroke: "#dfe4ee" }), el("text", { x: L - 8, y: y(v) + 5, "text-anchor": "end" }, pct(v, 0)));
  rows.forEach((r, i) => {
    const x = L + i * step, g = el("g", { class: "hit", tabindex: 0, role: "img", "aria-label": `Group ${r.group}: predicted ${pct(r.predicted)}, actual ${pct(r.actual)}` });
    g.append(
      el("rect", { x, y: T, width: step, height: H - T, fill: "transparent" }),
      el("path", { class: "focus", d: `M${x + (step - w) / 2} ${H - B}V${y(r.actual) + 4}q0 -4 4 -4h${w - 8}q4 0 4 4V${H - B}z`, fill: "#2563eb" }),
      el("circle", { cx: x + step / 2, cy: y(r.predicted), r: 6, fill: "#d9480f", stroke: "#fff", "stroke-width": 2 }),
      el("text", { x: x + step / 2, y: H - B + 19, "text-anchor": "middle" }, r.group),
    );
    hint(g, `Group ${r.group}: ${pct(r.actual)} defaulted, the model predicted ${pct(r.predicted)}`);
    svg.append(g);
  });
  svg.append(el("text", { x: L, y: H - 4 }, "Safest"), el("text", { x: W, y: H - 4, "text-anchor": "end" }, "Riskiest"));
  $("#groups").replaceChildren(svg);
}

// The most useful rows. The full list is in results/odds_ratios.csv.
const ODDS = [
  ["sector|Trucking and transport", "Trucking (vs. professional services)"], ["sector|Wholesale", "Wholesale (vs. professional services)"],
  ["size|$25k or less", "Under $25k (vs. $150k to $350k)"], ["rate_gap", "Each extra 1% of interest"], ["franchise", "Franchise"],
  ["age|Startup", "Startup (vs. over 2 years old)"], ["sector|Retail", "Retail (vs. professional services)"],
  ["sector|Restaurants and hotels", "Restaurants and hotels (vs. professional services)"], ["fixed_rate", "Fixed interest rate"],
  ["collateral", "Has collateral"], ["sector|Health care", "Health care (vs. professional services)"], ["size|Over $1M", "Over $1M (vs. $150k to $350k)"],
];

function drawOdds() {
  const rows = ODDS.map(([k, name]) => ({ name, ...data.odds.find((o) => o.feature === k) })).sort((a, b) => b.odds_ratio - a.odds_ratio);
  const tight = small.matches, W = tight ? 420 : 860, row = tight ? 48 : 30, L = tight ? 16 : 350, T = 34, H = T + rows.length * row + 10;
  const x = (v) => L + (Math.log(v / 0.2) / Math.log(2.2 / 0.2)) * (W - L - 20);
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "group", "aria-label": "Odds ratios" });
  for (const [v, t] of [[0.25, "¼ the odds"], [0.5, "½"], [1, "Same"], [2, "2x"]]) svg.append(el("line", { x1: x(v), x2: x(v), y1: T - 8, y2: H, stroke: v === 1 ? "#8a95ab" : "#dfe4ee" }), el("text", { x: x(v), y: 14, "text-anchor": "middle" }, t));
  rows.forEach((r, i) => {
    const cy = T + i * row + (tight ? 34 : 15), g = el("g", { class: "hit", tabindex: 0, role: "img", "aria-label": `${r.name}: ${r.odds_ratio.toFixed(2)} times the odds` });
    g.append(
      el("rect", { x: 0, y: T + i * row, width: W, height: row, fill: "transparent" }),
      el("text", tight ? { x: 0, y: cy - 14 } : { x: L - 20, y: cy + 5, "text-anchor": "end" }, r.name),
      el("line", { x1: x(r.low), x2: x(r.high), y1: cy, y2: cy, stroke: "#2563eb", "stroke-width": 2 }),
      el("circle", { class: "focus", cx: x(r.odds_ratio), cy, r: 6, fill: "#2563eb" }),
    );
    if (tight) g.querySelector("text").style.paintOrder = "stroke", g.querySelector("text").style.stroke = "#fff", g.querySelector("text").style.strokeWidth = "5px";
    hint(g, `${r.odds_ratio.toFixed(2)}x the odds (${r.low.toFixed(2)} to ${r.high.toFixed(2)})`);
    svg.append(g);
  });
  $("#odds").replaceChildren(svg);
}

function drawDecision() {
  const e = +$("#earn").value / 100, d = data.decisions.find((r) => Math.abs(r.earnings - e) < 1e-6);
  $("#earn-out").textContent = pct(e, e * 100 % 1 ? 1 : 0);
  const p = [
    `The model flags ${pct(d.flagged_share, 0)} of loans, but they're only ${pct(d.flagged_dollar_share)} of the money.`,
    `Those include ${pct(d.bad_caught, 0)} of the loans that defaulted.`,
    d.gain > 0
      ? `Turning them all down would've left lenders and the SBA about ${money(d.gain)} better off over 6 years of loans.`
      : "At this point it isn't worth turning any down, because good loans earn enough to cover the bad ones.",
  ];
  $("#decision").replaceChildren(...p.map((t) => Object.assign(document.createElement("p"), { textContent: t })));
}

const FIELDS = [
  ["size", "Loan size", ["$25k or less", "$25k to $50k", "$50k to $150k", "$150k to $350k", "$350k to $1M", "Over $1M"], "$50k to $150k"],
  ["sector", "Industry", null, "Restaurants and hotels"],
  ["age", "Business age", ["Startup", "2 years or less", "Over 2 years", "Change of ownership"], "Startup"],
  ["rate_gap", "Interest rate", [["-1", "1% below typical"], ["0", "Typical"], ["1", "1% above typical"], ["2", "2% above typical"], ["3", "3% above typical"]], "0"],
  ["collateral", "Collateral", [["1", "Yes"], ["0", "No"]], "1"],
  ["franchise", "Franchise", [["1", "Yes"], ["0", "No"]], "0"],
  ["jobs", "Jobs supported", ["1 to 2", "3 to 5", "6 to 10", "11 to 50", "Over 50"], "3 to 5"],
  ["program", "Loan type", ["Express", "Preferred lender", "Standard", "Small loan and community"], "Preferred lender"],
];

function buildForm() {
  const sectors = Object.keys(data.scorecard.weights).filter((k) => k.startsWith("sector_") && !/infrequent|Not listed/.test(k)).map((k) => k.slice(7)).sort();
  for (const [name, title, options, start] of FIELDS) {
    const label = document.createElement("label"), select = document.createElement("select");
    label.textContent = title; select.name = name;
    for (const o of options || sectors) { const [v, t] = Array.isArray(o) ? o : [o, o]; select.append(new Option(t, v, v === start, v === start)); }
    label.append(select); $("#form").append(label);
  }
  $("#form").addEventListener("input", score);
  $("#form").addEventListener("submit", (e) => e.preventDefault());
  score();
}

function score() {
  const { intercept, weights } = data.scorecard, f = Object.fromEntries(new FormData($("#form")));
  // SBA covers half of Express loans, 85% of loans up to $150k, and 75% of bigger ones
  const guarantee = f.program === "Express" ? "About 50%" : ["$25k or less", "$25k to $50k", "$50k to $150k"].includes(f.size) ? "85% or more" : "About 75%";
  let z = intercept + (weights[`guarantee_${guarantee}`] || 0) + (weights.business_type_Corporation || 0);
  for (const k of ["size", "sector", "age", "jobs", "program"]) z += weights[`${k}_${f[k]}`] || 0;
  for (const k of ["rate_gap", "collateral", "franchise"]) z += weights[k] * +f[k];
  const p = 1 / (1 + Math.exp(-z)), average = data.groups.reduce((s, g) => s + g.bad_loans, 0) / data.scored;
  $("#risk").textContent = pct(p);
  const times = p / average;
  $("#risk-text").textContent = `chance of defaulting within 5 years. ${times > 1.15 ? `That's about ${times.toFixed(1)} times the average.` : times < 0.87 ? `That's lower than the ${pct(average)} average.` : `That's about average.`}`;
}

function fillText() {
  const worst = data.by_year.reduce((a, b) => (b.bad_loans / b.loans > a.bad_loans / a.loans ? b : a));
  $("#rows").textContent = `${(data.rows / 1e6).toFixed(2)} million`;
  $("#scored").textContent = num(data.scored);
  $("#year-title").textContent = `More than 1 in 4 loans from ${worst.fiscal_year} defaulted`;
  const range = (k) => { const v = data.backtest.map((r) => r[k]); return [Math.min(...v), Math.max(...v)].map((n) => n.toFixed(2)).join("–"); };
  $("#auc").textContent = range("auc"); $("#auc-leak").textContent = range("auc_with_leaky_term");
  $("#even").textContent = pct(data.term.find((t) => !t.odd).bad_rate); $("#odd").textContent = pct(data.term.find((t) => t.odd).bad_rate, 0);
  $("#asof").textContent = new Date(`${data.as_of}T12:00`).toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" });
  const t = document.createElement("table");
  t.innerHTML = `<thead><tr><th scope="col">Year approved</th><th scope="col">Loans</th><th scope="col">Amount lent</th><th scope="col">Defaulted</th><th scope="col">Share</th><th scope="col">Money lost</th></tr></thead><tbody>${data.by_year.map((r) => `<tr><td>${r.fiscal_year}</td><td>${num(r.loans)}</td><td>${money(r.dollars)}</td><td>${num(r.bad_loans)}</td><td>${pct(r.bad_loans / r.loans)}</td><td>${money(r.bad_dollars)}</td></tr>`).join("")}</tbody>`;
  $("#table").append(t);
}

fetch("data.json").then((r) => r.json()).then((d) => {
  data = d;
  const draw = () => { drawYears(); drawSplit(); drawGroups(); drawOdds(); };
  fillText(); draw(); drawDecision(); buildForm();
  small.addEventListener("change", draw);
  $("#earn").addEventListener("input", drawDecision);
  document.querySelectorAll(".seg button").forEach((b) => b.addEventListener("click", () => {
    by = b.dataset.by;
    document.querySelectorAll(".seg button").forEach((o) => o.setAttribute("aria-pressed", o === b));
    drawSplit();
  }));
}).catch(() => { $("main").append(Object.assign(document.createElement("p"), { textContent: "The data didn't load. Try refreshing the page." })); });
