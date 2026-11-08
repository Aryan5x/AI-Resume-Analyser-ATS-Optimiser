// Dependency-free SVG charts: score ring, bar, line, donut, radar. Each renders into a container element.
import { esc, scoreColor } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
let tip;
function showTip(e, html) {
  if (!tip) { tip = document.createElement("div"); tip.className = "chart-tip"; document.body.appendChild(tip); }
  tip.innerHTML = html; tip.style.display = "block";
  tip.style.left = `${e.clientX + 12}px`; tip.style.top = `${e.clientY + 12}px`;
}
const hideTip = () => { if (tip) tip.style.display = "none"; };
function bindTip(el, html) {
  el.addEventListener("mousemove", e => showTip(e, html));
  el.addEventListener("mouseleave", hideTip);
}
// draw at the container's real width so 1 unit = 1px: text stays 11px and charts keep their height
const fitWidth = (el, fallback) => Math.max(280, Math.round(el.clientWidth || el.parentElement?.clientWidth || fallback));
function svg(w, h) {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", `0 0 ${w} ${h}`);
  s.setAttribute("class", "chart");
  s.setAttribute("role", "img");
  return s;
}
function node(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}

export function scoreRing(el, score, label = "ATS score") {
  const r = 70, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, score ?? 0));
  el.innerHTML = `<div class="score-ring"><svg viewBox="0 0 168 168">
      <circle cx="84" cy="84" r="${r}" style="stroke:var(--surface-3)" stroke-width="8" fill="none"/>
      <circle cx="84" cy="84" r="${r}" stroke-width="8" fill="none" stroke-linecap="round"
        stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - v / 100)}" style="stroke:${scoreColor(score)};transition:stroke-dashoffset .6s cubic-bezier(.22,1,.36,1)"/></svg>
      <div class="center"><div class="num" style="color:${scoreColor(score)}">${score == null ? "—" : Math.round(score)}</div><div class="lbl">${esc(label)}</div></div></div>`;
}

export function barChart(el, data, { height = 220, max = null, color = "var(--primary)", valueSuffix = "", horizontal = false, colors = null } = {}) {
  el.innerHTML = "";
  if (!data.length) { el.innerHTML = '<p class="muted small">No data yet.</p>'; return; }
  const mx = max ?? Math.max(1, ...data.map(d => d.value));
  if (horizontal) {
    const rowH = 28, w = fitWidth(el, 520), labelW = Math.min(170, w * .32), h = data.length * rowH + 4;
    const s = svg(w, h);
    data.forEach((d, i) => {
      const y = i * rowH + 4, bw = Math.max(2, (w - labelW - 50) * (d.value / mx));
      const t = node("text", { x: labelW - 8, y: y + 15, "text-anchor": "end" }, s); t.textContent = d.label.length > 22 ? d.label.slice(0, 21) + "…" : d.label;
      node("rect", { x: labelW, y: y + 7, width: w - labelW - 50, height: 8, rx: 2, style: "fill:var(--surface-2)" }, s);
      const b = node("rect", { x: labelW, y: y + 7, width: bw, height: 8, rx: 2, style: `fill:${colors?.[i] || d.color || color}` }, s);
      bindTip(b, `<b>${esc(d.label)}</b><br>${d.value}${valueSuffix}`);
      const v = node("text", { x: labelW + bw + 6, y: y + 15 }, s); v.textContent = `${d.value}${valueSuffix}`;
    });
    el.appendChild(s); return;
  }
  const w = fitWidth(el, 560), padL = 34, padB = 34, h = height, plotH = h - padB - 10, n = data.length;
  const s = svg(w, h), slot = (w - padL) / n, bw = Math.min(46, slot * .6);
  for (let i = 0; i <= 4; i++) {
    const y = 10 + plotH * (1 - i / 4);
    node("line", { x1: padL, x2: w, y1: y, y2: y, class: "grid-line" }, s);
    const t = node("text", { x: padL - 6, y: y + 4, "text-anchor": "end" }, s); t.textContent = Math.round(mx * i / 4);
  }
  data.forEach((d, i) => {
    const bh = plotH * (d.value / mx), x = padL + slot * i + (slot - bw) / 2, y = 10 + plotH - bh;
    const b = node("rect", { x, y, width: bw, height: Math.max(0, bh), rx: 3, style: `fill:${colors?.[i] || d.color || color}` }, s);
    bindTip(b, `<b>${esc(d.label)}</b><br>${d.value}${valueSuffix}`);
    const t = node("text", { x: x + bw / 2, y: h - 14, "text-anchor": "middle" }, s); t.textContent = d.label.length > 11 ? d.label.slice(0, 10) + "…" : d.label;
  });
  el.appendChild(s);
}

export function lineChart(el, series, { height = 230, max = 100, labels = [], guides = [] } = {}) {
  el.innerHTML = "";
  const pts = series[0]?.values || [];
  if (!pts.length) { el.innerHTML = '<p class="muted small">Run a few analyses to see your trend.</p>'; return; }
  const w = fitWidth(el, 560), padL = 34, padB = 30, h = height, plotH = h - padB - 12, n = pts.length;
  const s = svg(w, h), x = i => padL + (n === 1 ? (w - padL) / 2 : (w - padL - 10) * i / (n - 1)), y = v => 12 + plotH * (1 - v / max);
  for (let i = 0; i <= 4; i++) {
    const yy = 12 + plotH * (1 - i / 4);
    node("line", { x1: padL, x2: w, y1: yy, y2: yy, class: "grid-line" }, s);
    const t = node("text", { x: padL - 6, y: yy + 4, "text-anchor": "end" }, s); t.textContent = Math.round(max * i / 4);
  }
  // reference lines, e.g. the "good" threshold
  guides.forEach(g => {
    node("line", { x1: padL, x2: w, y1: y(g.value), y2: y(g.value), style: "stroke:var(--ink-mint);stroke-opacity:.6", "stroke-dasharray": "2 4" }, s);
    const t = node("text", { x: w - 4, y: y(g.value) - 6, "text-anchor": "end", style: "fill:var(--ink-mint)" }, s); t.textContent = g.label;
  });
  series.forEach(se => {
    const d = se.values.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v ?? 0)}`).join(" ");
    if (se.area && n > 1) node("path", { d: `${d} L${x(n - 1)},${y(0)} L${x(0)},${y(0)} Z`, style: `fill:${se.color};fill-opacity:.08` }, s);
    node("path", { d, fill: "none", style: `stroke:${se.color}`, "stroke-width": se.dashed ? 1.5 : 2, "stroke-dasharray": se.dashed ? "4 4" : "",
      "stroke-linejoin": "round", "stroke-linecap": "round" }, s);
    if (!se.dashed) se.values.forEach((v, i) => {
      const c = node("circle", { cx: x(i), cy: y(v ?? 0), r: 3.5, style: `fill:var(--surface);stroke:${se.color}`, "stroke-width": 2 }, s);
      bindTip(c, `<b>${esc(labels[i] || "")}</b><br>${se.name}: ${v}`);
    });
  });
  labels.forEach((l, i) => {
    if (n > 8 && i % Math.ceil(n / 8)) return;
    const anchor = n > 1 && i === 0 ? "start" : n > 1 && i === n - 1 ? "end" : "middle"; // keep edge labels inside the chart
    const t = node("text", { x: x(i), y: h - 10, "text-anchor": anchor }, s); t.textContent = l;
  });
  el.appendChild(s);
  el.insertAdjacentHTML("beforeend", `<div class="legend">${series.map(se => `<span><i style="background:${se.color}"></i>${esc(se.name)}</span>`).join("")}</div>`);
}

export function donut(el, data, { size = 180, centerLabel = "" } = {}) {
  el.innerHTML = "";
  const total = data.reduce((a, d) => a + d.value, 0);
  const s = svg(size, size), r = size / 2 - 16, c = 2 * Math.PI * r;
  node("circle", { cx: size / 2, cy: size / 2, r, fill: "none", style: "stroke:var(--surface-2)", "stroke-width": 16 }, s);
  let off = 0;
  if (total) data.forEach(d => {
    if (!d.value) return;
    const len = c * d.value / total;
    const seg = node("circle", { cx: size / 2, cy: size / 2, r, fill: "none", style: `stroke:${d.color}`, "stroke-width": 16,
      "stroke-dasharray": `${len} ${c - len}`, "stroke-dashoffset": -off, transform: `rotate(-90 ${size / 2} ${size / 2})` }, s);
    bindTip(seg, `<b>${esc(d.label)}</b><br>${d.value} (${Math.round(100 * d.value / total)}%)`);
    off += len;
  });
  const t = node("text", { x: size / 2, y: size / 2 + 8, "text-anchor": "middle", style: "font-size:26px;font-weight:500;fill:var(--text);font-family:var(--font)" }, s);
  t.textContent = total;
  const t2 = node("text", { x: size / 2, y: size / 2 + 26, "text-anchor": "middle" }, s); t2.textContent = centerLabel;
  const wrap = document.createElement("div");
  wrap.style.cssText = "display:flex;gap:18px;align-items:center;flex-wrap:wrap";
  s.style.maxWidth = `${size}px`;
  wrap.appendChild(s);
  wrap.insertAdjacentHTML("beforeend", `<div class="legend" style="flex-direction:column;gap:6px">${data.map(d => `<span><i style="background:${d.color}"></i>${esc(d.label)}: <b>${d.value}</b></span>`).join("")}</div>`);
  el.appendChild(wrap);
}

export function radar(el, axes, { size = 340, color = "var(--primary)" } = {}) {
  el.innerHTML = "";
  if (axes.length < 3) { barChart(el, axes.map(a => ({ label: a.label, value: a.value })), { max: 100, valueSuffix: "%", horizontal: true }); return; }
  const s = svg(size, size), cx = size / 2, cy = size / 2, R = size / 2 - 60, n = axes.length;
  const pt = (i, v) => [cx + R * v * Math.sin(2 * Math.PI * i / n), cy - R * v * Math.cos(2 * Math.PI * i / n)];
  [.25, .5, .75, 1].forEach(f => node("polygon", { points: axes.map((_, i) => pt(i, f).join(",")).join(" "), fill: "none", class: "grid-line" }, s));
  axes.forEach((a, i) => {
    const [x, y] = pt(i, 1);
    node("line", { x1: cx, y1: cy, x2: x, y2: y, class: "grid-line" }, s);
    const [lx, ly] = pt(i, 1.17);
    const t = node("text", { x: lx, y: ly + 4, "text-anchor": lx < cx - 5 ? "end" : lx > cx + 5 ? "start" : "middle" }, s);
    t.textContent = a.label.length > 18 ? a.label.slice(0, 17) + "…" : a.label;
  });
  node("polygon", { points: axes.map((a, i) => pt(i, Math.max(.02, a.value / 100)).join(",")).join(" "), style: `fill:${color};fill-opacity:.12;stroke:${color}`, "stroke-width": 2 }, s);
  axes.forEach((a, i) => {
    const [x, y] = pt(i, Math.max(.02, a.value / 100));
    const c = node("circle", { cx: x, cy: y, r: 3.5, style: `fill:${color}` }, s);
    bindTip(c, `<b>${esc(a.label)}</b><br>${a.value}% covered`);
  });
  s.style.maxWidth = `${size + 40}px`;
  el.appendChild(s);
}
