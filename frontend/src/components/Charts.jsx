// Dependency-free SVG charts drawn at the container's real width (1 unit = 1px), animated once on mount.
import { motion } from "motion/react";
import { useLayoutEffect, useRef, useState } from "react";
import { scoreColor } from "../lib/format.js";
import { CountUp, EASE_OUT } from "./UI.jsx";

function useWidth(fallback = 560) {
  const ref = useRef(null);
  const [w, setW] = useState(fallback);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

function Tip({ tip }) {
  if (!tip) return null;
  return <div className="chart-tip" style={{ left: tip.x + 12, top: tip.y + 12 }}>{tip.html}</div>;
}

export function ScoreRing({ score, label = "ATS score", size = 168 }) {
  const r = 70, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, score ?? 0));
  return (
    <div className="score-ring" style={{ width: size, height: size }}>
      <svg viewBox="0 0 168 168">
        <circle cx="84" cy="84" r={r} style={{ stroke: "var(--surface-3)" }} strokeWidth="8" fill="none" />
        <motion.circle cx="84" cy="84" r={r} strokeWidth="8" fill="none" strokeLinecap="round" strokeDasharray={c}
          style={{ stroke: scoreColor(score) }} initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - v / 100) }}
          transition={{ duration: 1, ease: EASE_OUT }} />
      </svg>
      <div className="center"><div className="num" style={{ color: scoreColor(score) }}>{score == null ? "—" : <CountUp value={Math.round(score)} />}</div><div className="lbl">{label}</div></div>
    </div>
  );
}

export function LineChart({ series, labels = [], guides = [], height = 230, max = 100 }) {
  const [ref, w] = useWidth();
  const [tip, setTip] = useState(null);
  const pts = series[0]?.values || [];
  if (!pts.length) return <p className="muted small">Run a few analyses to see your trend.</p>;
  const padL = 34, padB = 30, plotH = height - padB - 12, n = pts.length;
  const x = i => padL + (n === 1 ? (w - padL) / 2 : ((w - padL - 10) * i) / (n - 1));
  const y = v => 12 + plotH * (1 - v / max);
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <svg className="chart" viewBox={`0 0 ${w} ${height}`} role="img">
        {[0, 1, 2, 3, 4].map(i => { const yy = 12 + plotH * (1 - i / 4); return (
          <g key={i}><line x1={padL} x2={w} y1={yy} y2={yy} className="grid-line" /><text x={padL - 6} y={yy + 4} textAnchor="end">{Math.round((max * i) / 4)}</text></g>); })}
        {guides.map(g => (
          <g key={g.label}><line x1={padL} x2={w} y1={y(g.value)} y2={y(g.value)} style={{ stroke: "var(--ink-mint)", strokeOpacity: 0.6 }} strokeDasharray="2 4" />
            <text x={w - 4} y={y(g.value) - 6} textAnchor="end" style={{ fill: "var(--ink-mint)" }}>{g.label}</text></g>
        ))}
        {series.map(se => {
          const d = se.values.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v ?? 0)}`).join(" ");
          return (
            <g key={se.name}>
              {se.area && n > 1 && <motion.path d={`${d} L${x(n - 1)},${y(0)} L${x(0)},${y(0)} Z`} style={{ fill: se.color }}
                initial={{ fillOpacity: 0 }} animate={{ fillOpacity: 0.08 }} transition={{ delay: 0.4, duration: 0.6 }} />}
              <motion.path d={d} fill="none" style={{ stroke: se.color }} strokeWidth={se.dashed ? 1.5 : 2} strokeDasharray={se.dashed ? "4 4" : undefined}
                strokeLinejoin="round" strokeLinecap="round"
                initial={se.dashed ? { opacity: 0 } : { pathLength: 0 }} animate={se.dashed ? { opacity: 1 } : { pathLength: 1 }}
                transition={{ duration: 0.9, ease: EASE_OUT }} />
              {!se.dashed && se.values.map((v, i) => (
                <motion.circle key={i} cx={x(i)} cy={y(v ?? 0)} r="3.5" strokeWidth="2" style={{ fill: "var(--surface)", stroke: se.color }}
                  initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.3 + (0.6 * i) / Math.max(1, n - 1), type: "spring", bounce: 0.4 }}
                  onMouseMove={e => setTip({ x: e.clientX, y: e.clientY, html: <><b>{labels[i]}</b><br />{se.name}: {v}</> })} onMouseLeave={() => setTip(null)} />
              ))}
            </g>
          );
        })}
        {labels.map((l, i) => (n > 8 && i % Math.ceil(n / 8) ? null :
          <text key={i} x={x(i)} y={height - 10} textAnchor={n > 1 && i === 0 ? "start" : n > 1 && i === n - 1 ? "end" : "middle"}>{l}</text>))}
      </svg>
      <div className="legend">{series.map(se => <span key={se.name}><i style={{ background: se.color }} />{se.name}</span>)}</div>
      <Tip tip={tip} />
    </div>
  );
}

export function BarChart({ data, horizontal = false, max = null, color = "var(--primary)", valueSuffix = "", height = 220 }) {
  const [ref, w] = useWidth(520);
  const [tip, setTip] = useState(null);
  if (!data.length) return <p className="muted small">No data yet.</p>;
  const mx = max ?? Math.max(1, ...data.map(d => d.value));
  if (horizontal) {
    const rowH = 28, labelW = Math.min(170, w * 0.32), h = data.length * rowH + 4, track = w - labelW - 50;
    return (
      <div ref={ref} style={{ position: "relative" }}>
        <svg className="chart" viewBox={`0 0 ${w} ${h}`} role="img">
          {data.map((d, i) => {
            const yy = i * rowH + 4, bw = Math.max(2, track * (d.value / mx));
            return (
              <g key={d.label}>
                <text x={labelW - 8} y={yy + 15} textAnchor="end">{d.label.length > 22 ? d.label.slice(0, 21) + "…" : d.label}</text>
                <rect x={labelW} y={yy + 7} width={track} height="8" rx="2" style={{ fill: "var(--surface-2)" }} />
                <motion.rect x={labelW} y={yy + 7} height="8" rx="2" style={{ fill: d.color || color }}
                  initial={{ width: 0 }} animate={{ width: bw }} transition={{ delay: i * 0.04, duration: 0.7, ease: EASE_OUT }}
                  onMouseMove={e => setTip({ x: e.clientX, y: e.clientY, html: <><b>{d.label}</b><br />{d.value}{valueSuffix}</> })} onMouseLeave={() => setTip(null)} />
                <text x={labelW + bw + 6} y={yy + 15}>{d.value}{valueSuffix}</text>
              </g>
            );
          })}
        </svg>
        <Tip tip={tip} />
      </div>
    );
  }
  const padL = 34, padB = 34, plotH = height - padB - 10, n = data.length, slot = (w - padL) / n, bw = Math.min(46, slot * 0.6);
  return (
    <div ref={ref} style={{ position: "relative" }}>
      <svg className="chart" viewBox={`0 0 ${w} ${height}`} role="img">
        {[0, 1, 2, 3, 4].map(i => { const yy = 10 + plotH * (1 - i / 4); return (
          <g key={i}><line x1={padL} x2={w} y1={yy} y2={yy} className="grid-line" /><text x={padL - 6} y={yy + 4} textAnchor="end">{Math.round((mx * i) / 4)}</text></g>); })}
        {data.map((d, i) => {
          const bh = plotH * (d.value / mx), xx = padL + slot * i + (slot - bw) / 2;
          return (
            <g key={d.label}>
              <motion.rect x={xx} width={bw} rx="3" style={{ fill: d.color || color }}
                initial={{ height: 0, y: 10 + plotH }} animate={{ height: Math.max(0, bh), y: 10 + plotH - bh }} transition={{ delay: i * 0.04, duration: 0.6, ease: EASE_OUT }} />
              <text x={xx + bw / 2} y={height - 14} textAnchor="middle">{d.label.length > 11 ? d.label.slice(0, 10) + "…" : d.label}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function Donut({ data, centerLabel = "", size = 180 }) {
  const total = data.reduce((a, d) => a + d.value, 0);
  const r = size / 2 - 16, c = 2 * Math.PI * r;
  let off = 0;
  return (
    <div style={{ display: "flex", gap: 18, alignItems: "center", flexWrap: "wrap" }}>
      <svg className="chart" viewBox={`0 0 ${size} ${size}`} style={{ maxWidth: size }} role="img">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" style={{ stroke: "var(--surface-2)" }} strokeWidth="16" />
        {total > 0 && data.map(d => {
          if (!d.value) return null;
          const len = (c * d.value) / total, start = off;
          off += len;
          return <motion.circle key={d.label} cx={size / 2} cy={size / 2} r={r} fill="none" style={{ stroke: d.color }} strokeWidth="16"
            strokeDasharray={`${len} ${c - len}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
            initial={{ strokeDashoffset: -start + len }} animate={{ strokeDashoffset: -start }} transition={{ duration: 0.8, ease: EASE_OUT }} />;
        })}
        <text x={size / 2} y={size / 2 + 8} textAnchor="middle" style={{ fontSize: 26, fontWeight: 500, fill: "var(--text)", fontFamily: "var(--font)" }}>{total}</text>
        <text x={size / 2} y={size / 2 + 26} textAnchor="middle">{centerLabel}</text>
      </svg>
      <div className="legend" style={{ flexDirection: "column", gap: 6 }}>
        {data.map(d => <span key={d.label}><i style={{ background: d.color }} />{d.label}: <b>{d.value}</b></span>)}
      </div>
    </div>
  );
}

export function Radar({ axes, size = 340, color = "var(--primary)" }) {
  if (axes.length < 3) return <BarChart data={axes.map(a => ({ label: a.label, value: a.value }))} max={100} valueSuffix="%" horizontal />;
  const cx = size / 2, cy = size / 2, R = size / 2 - 60, n = axes.length;
  const pt = (i, v) => [cx + R * v * Math.sin((2 * Math.PI * i) / n), cy - R * v * Math.cos((2 * Math.PI * i) / n)];
  const poly = f => axes.map((_, i) => pt(i, f).join(",")).join(" ");
  const shape = axes.map((a, i) => pt(i, Math.max(0.02, a.value / 100)).join(",")).join(" ");
  return (
    <svg className="chart" viewBox={`0 0 ${size} ${size}`} style={{ maxWidth: size + 40 }} role="img">
      {[0.25, 0.5, 0.75, 1].map(f => <polygon key={f} points={poly(f)} fill="none" className="grid-line" />)}
      {axes.map((a, i) => {
        const [x, y] = pt(i, 1), [lx, ly] = pt(i, 1.17);
        return (
          <g key={a.label}>
            <line x1={cx} y1={cy} x2={x} y2={y} className="grid-line" />
            <text x={lx} y={ly + 4} textAnchor={lx < cx - 5 ? "end" : lx > cx + 5 ? "start" : "middle"}>{a.label.length > 18 ? a.label.slice(0, 17) + "…" : a.label}</text>
          </g>
        );
      })}
      <motion.polygon points={shape} style={{ fill: color, fillOpacity: 0.12, stroke: color, transformOrigin: `${cx}px ${cy}px` }} strokeWidth="2"
        initial={{ scale: 0.2, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.7, ease: EASE_OUT }} />
      {axes.map((a, i) => { const [x, y] = pt(i, Math.max(0.02, a.value / 100)); return <circle key={a.label} cx={x} cy={y} r="3.5" style={{ fill: color }} />; })}
    </svg>
  );
}
