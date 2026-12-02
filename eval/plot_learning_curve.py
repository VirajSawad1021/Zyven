"""Render a learning-curve results file as a self-contained HTML page (no external libraries).

  uv run python eval/plot_learning_curve.py eval/results/learning-curve-<stamp>.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zyven Learning Curve</title>
<style>
.viz-root { color-scheme: light; --surface-1:#fcfcfb; --surface-2:#f3f2ef; --text-primary:#0b0b0b; --text-secondary:#52514e;
  --text-muted:#7b7a75; --grid:#e6e5e1; --series-1:#2a78d6; --series-2:#eb6834; --good:#0ca30c; --critical:#d03b3b; }
@media (prefers-color-scheme: dark) { :root:where(:not([data-theme="light"])) .viz-root { color-scheme: dark;
  --surface-1:#1a1a19; --surface-2:#242422; --text-primary:#ffffff; --text-secondary:#c3c2b7; --text-muted:#8f8e86;
  --grid:#30302d; --series-1:#3987e5; --series-2:#d95926; } }
:root[data-theme="dark"] .viz-root { color-scheme: dark; --surface-1:#1a1a19; --surface-2:#242422; --text-primary:#ffffff;
  --text-secondary:#c3c2b7; --text-muted:#8f8e86; --grid:#30302d; --series-1:#3987e5; --series-2:#d95926; }
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--surface-1); color: var(--text-primary); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  min-height: 100vh; padding: 24px 16px; }
.wrap { max-width: 1040px; margin: 0 auto; }
h1 { font-size: 22px; margin: 0 0 4px; } .sub { color: var(--text-secondary); margin: 0 0 20px; font-size: 14px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 20px; }
.tile { background: var(--surface-2); border-radius: 10px; padding: 14px 16px; }
.tile .cond { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 14px; }
.sw { width: 12px; height: 4px; border-radius: 2px; display: inline-block; }
.tile dl { display: grid; grid-template-columns: 1fr auto; gap: 2px 12px; margin: 8px 0 0; font-size: 14px; }
.tile dt { color: var(--text-secondary); } .tile dd { margin: 0; font-variant-numeric: tabular-nums; font-weight: 600; text-align: right; }
.bar { display: flex; flex-wrap: wrap; align-items: center; gap: 16px; margin: 4px 0 12px; font-size: 13px; color: var(--text-secondary); }
.bar .key { display: flex; align-items: center; gap: 6px; }
.bar button { margin-left: auto; font: inherit; color: var(--text-primary); background: var(--surface-2); border: 0; border-radius: 6px; padding: 6px 12px; cursor: pointer; }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }
.chart h2 { font-size: 14px; font-weight: 600; margin: 0 0 6px; }
.chart svg { width: 100%; height: auto; display: block; overflow: visible; }
.axis text { fill: var(--text-muted); font-size: 11px; } .grid line { stroke: var(--grid); stroke-width: 1; }
.lbl { font-size: 12px; fill: var(--text-secondary); }
.tip { position: fixed; pointer-events: none; background: var(--surface-2); color: var(--text-primary); border-radius: 8px;
  padding: 8px 10px; font-size: 12.5px; box-shadow: 0 2px 10px rgb(0 0 0 / .18); display: none; max-width: 280px; z-index: 5; }
.tip b { display: block; margin-bottom: 4px; } .tip .row { display: flex; gap: 6px; align-items: center; }
table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 16px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--grid); } th { color: var(--text-secondary); font-weight: 600; }
.ok { color: var(--good); } .bad { color: var(--critical); }
.note { color: var(--text-muted); font-size: 12.5px; margin-top: 16px; }
@media (max-width: 520px) { .viz-root { padding: 16px; } .bar button { margin-left: 0; } }
</style></head>
<body><div class="viz-root"><div class="wrap">
<h1>Skills learned once, reused later</h1>
<p class="sub">Self-extending agent on a fixed sequence of __N__ mixed tasks (Nepali dates/phones, IBAN, Luhn). Model: __MODEL__.</p>
<div class="tiles" id="tiles"></div>
<div class="bar"><span class="key"><span class="sw" style="background:var(--series-1)"></span>Memory on: skill library kept</span>
<span class="key"><span class="sw" style="background:var(--series-2)"></span>Memory off: library emptied before each task</span>
<button id="toggle" type="button">Show table</button></div>
<div class="charts"><div class="chart"><h2>Cumulative compiles</h2><svg id="c1" viewBox="0 0 480 260"></svg></div>
<div class="chart"><h2>Cumulative time (minutes)</h2><svg id="c2" viewBox="0 0 480 260"></svg></div></div>
<div id="table" hidden></div>
<p class="note">Each compile = Architect, Compiler and Tester calls plus six sandbox gates. Approvals were automatic in this offline experiment.</p>
</div><div class="tip" id="tip"></div></div>
<script>
const DATA = __DATA__;
const CONDS = [{key: "memory_on", label: "Memory on", color: "var(--series-1)"},
               {key: "memory_off", label: "Memory off", color: "var(--series-2)"}].filter(c => DATA.some(r => r.condition === c.key));
const rows = k => DATA.filter(r => r.condition === k).sort((a, b) => a.step - b.step);
const cum = (rs, f) => { let s = 0; return rs.map(r => (s += f(r))); };
const N = Math.max(...DATA.map(r => r.step));
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

document.getElementById("tiles").innerHTML = CONDS.map(c => {
  const rs = rows(c.key);
  const ok = rs.filter(r => r.correct).length, comp = rs.reduce((s, r) => s + r.compiles, 0);
  const mins = rs.reduce((s, r) => s + r.seconds, 0) / 60, calls = rs.reduce((s, r) => s + r.model_calls, 0);
  return `<div class="tile"><div class="cond"><span class="sw" style="background:${c.color}"></span>${c.label}</div><dl>
    <dt>Correct</dt><dd>${ok}/${rs.length}</dd><dt>Compiles</dt><dd>${comp}</dd>
    <dt>Total time</dt><dd>${mins.toFixed(1)} min</dd><dt>Model calls</dt><dd>${calls}</dd></dl></div>`;
}).join("");

function chart(id, value, fmt) {
  const W = 480, H = 260, m = {l: 40, r: 78, t: 10, b: 30};
  const series = CONDS.map(c => ({...c, rs: rows(c.key), ys: value(rows(c.key))}));
  const yMax = Math.max(1, ...series.flatMap(s => s.ys));
  const raw = yMax / 4, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 5, 10].map(f => f * mag).find(s => s >= raw), top = Math.ceil(yMax / step) * step;
  const x = i => m.l + (i - 1) * (W - m.l - m.r) / Math.max(1, N - 1);
  const y = v => H - m.b - v * (H - m.t - m.b) / top;
  const ticks = Array.from({length: Math.round(top / step) + 1}, (_, i) => i * step);
  let s = `<g class="grid">${ticks.map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>`;
  s += `<g class="axis">${ticks.map(t => `<text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${fmt(t)}</text>`).join("")}`;
  s += Array.from({length: N}, (_, i) => i + 1).filter(i => i === 1 || i % 2 === 0 || i === N)
       .map(i => `<text x="${x(i)}" y="${H - 10}" text-anchor="middle">${i}</text>`).join("") + `</g>`;
  s += `<text class="axis" x="${(m.l + W - m.r) / 2}" y="${H + 8}" text-anchor="middle"><tspan class="lbl">task step</tspan></text>`;
  s += `<line id="${id}-x" y1="${m.t}" y2="${H - m.b}" stroke="var(--text-muted)" stroke-width="1" visibility="hidden"/>`;
  for (const se of series) {
    const pts = se.ys.map((v, i) => `${x(se.rs[i].step)},${y(v)}`).join(" ");
    s += `<polyline points="${pts}" fill="none" stroke="${se.color}" stroke-width="2" stroke-linejoin="round"/>`;
    s += se.ys.map((v, i) => `<circle cx="${x(se.rs[i].step)}" cy="${y(v)}" r="4" fill="${se.color}" stroke="var(--surface-1)" stroke-width="2"/>`).join("");
    const last = se.ys.length - 1;
    s += `<text class="lbl" x="${x(se.rs[last].step) + 8}" y="${y(se.ys[last]) + 4}">${se.label} · ${fmt(se.ys[last])}</text>`;
  }
  for (let i = 1; i <= N; i++) {
    const w = (W - m.l - m.r) / Math.max(1, N - 1);
    s += `<rect data-step="${i}" x="${x(i) - w / 2}" y="${m.t}" width="${w}" height="${H - m.t - m.b}" fill="transparent"/>`;
  }
  const svg = document.getElementById(id); svg.innerHTML = s;
  const tip = document.getElementById("tip"), cross = document.getElementById(id + "-x");
  svg.addEventListener("mousemove", e => {
    const r = e.target.closest("rect[data-step]"); if (!r) return;
    const step = +r.dataset.step; cross.setAttribute("x1", x(step)); cross.setAttribute("x2", x(step)); cross.setAttribute("visibility", "visible");
    const any = series[0].rs.find(q => q.step === step);
    tip.innerHTML = `<b>Step ${step}: ${esc(any ? any.category : "")}</b>` + series.map(se => {
      const i = se.rs.findIndex(q => q.step === step); if (i < 0) return "";
      const q = se.rs[i];
      return `<div class="row"><span class="sw" style="background:${se.color}"></span>${se.label}: ${fmt(se.ys[i])}
        · ${q.compiles ? "compiled" : (q.reused.length ? "reused skill" : "no skill needed")}
        · <span class="${q.correct ? "ok" : "bad"}">${q.correct ? "✓ correct" : "✗ wrong"}</span></div>`;
    }).join("");
    tip.style.display = "block";
    tip.style.left = Math.min(e.clientX + 14, innerWidth - 290) + "px"; tip.style.top = (e.clientY + 14) + "px";
  });
  svg.addEventListener("mouseleave", () => { tip.style.display = "none"; cross.setAttribute("visibility", "hidden"); });
}
chart("c1", rs => cum(rs, r => r.compiles), v => Number.isInteger(v) ? String(v) : v.toFixed(1));
chart("c2", rs => cum(rs, r => r.seconds / 60), v => v === 0 ? "0" : v.toFixed(v < 10 ? 1 : 0));

document.getElementById("table").innerHTML = `<table><thead><tr><th>Step</th><th>Task</th><th>Expected</th>${CONDS.map(c =>
  `<th>${c.label}: answer</th><th>compiled</th><th>s</th>`).join("")}</tr></thead><tbody>${
  Array.from({length: N}, (_, i) => i + 1).map(step => {
    const base = DATA.find(r => r.step === step);
    return `<tr><td>${step}</td><td>${esc(base.category)}</td><td>${esc(base.expected)}</td>${CONDS.map(c => {
      const r = DATA.find(q => q.condition === c.key && q.step === step);
      return r ? `<td class="${r.correct ? "ok" : "bad"}">${esc(r.answer || "—")} ${r.correct ? "✓" : "✗"}</td><td>${r.compiles}</td><td>${r.seconds}</td>` : "<td></td><td></td><td></td>";
    }).join("")}</tr>`;
  }).join("")}</tbody></table>`;
document.getElementById("toggle").addEventListener("click", e => {
  const t = document.getElementById("table"); t.hidden = !t.hidden; e.target.textContent = t.hidden ? "Show table" : "Hide table";
});
</script></body></html>"""


def main() -> None:
    src = Path(sys.argv[1])
    data = json.loads(src.read_text(encoding="utf-8"))
    rows = data["rows"]
    html = (TEMPLATE.replace("__DATA__", json.dumps(rows, ensure_ascii=False))
            .replace("__MODEL__", data.get("model", "").replace("<", "&lt;"))
            .replace("__N__", str(max(r["step"] for r in rows))))
    out = src.with_suffix(".html")
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
