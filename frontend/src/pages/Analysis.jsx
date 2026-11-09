import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { Radar, ScoreRing } from "../components/Charts.jsx";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Bar, Chips, Loading, LockedCard, PageHead, Rise, Tile } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDateTime, pct, scoreClass, scoreColor } from "../lib/format.js";
import { handleError } from "../lib/ui-store.jsx";

const barCls = v => v == null ? "" : v >= 75 ? "success" : v >= 50 ? "" : v >= 35 ? "warning" : "danger";

export default function Analysis() {
  const { id } = useParams();
  const [a, setA] = useState(null);
  useEffect(() => { setA(null); api.get(`/api/analysis/${id}`).then(setA).catch(handleError); }, [id]);
  if (!a) return <Loading text="Loading analysis…" />;

  const req = a.skills.required, pref = a.skills.preferred;
  const reqTotal = req.matched.length + req.missing.length, prefTotal = pref.matched.length + pref.missing.length;
  const f = a.fit_prediction;

  return (
    <>
      <PageHead title={<>{a.job.title || "Untitled role"}{a.job.company && <span className="muted"> · {a.job.company}</span>}</>}
        sub={<>Analyzed {fmtDateTime(a.created_at)} · semantic model: <span className="mono">{a.semantic.method}</span> · {a.timing_ms ?? "?"} ms</>}
        actions={<>
          <TLink className="btn secondary" to={`/optimizer?resume=${a.resume_id}&analysis=${a.id}`}><Icon name="wand" /> Improve bullets</TLink>
          <TLink className="btn secondary" to={`/applications?new=1&analysis=${a.id}&title=${encodeURIComponent(a.job.title || "")}&company=${encodeURIComponent(a.job.company || "")}`}><Icon name="briefcase" /> Track application</TLink>
          <TLink className="btn" to={`/analyze?resume=${a.resume_id}`}>New analysis</TLink></>} />

      <div className="grid g-1-2">
        <Rise className="card score-panel" i={1} style={{ display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center" }}>
          <ScoreRing score={a.ats.overall} label="Estimated ATS score" />
          <span className={`badge ${scoreClass(a.ats.overall)} mt-s`}>{a.ats.rating}</span>
          <p className="small text-2 mt">{a.ats.overall >= 65 ? "Strong alignment with this job. Polish the gaps below before applying." :
            a.ats.overall >= 50 ? "Partial match. Closing the high-priority gaps below will help the most." :
              "Low match for this role as written. Focus on the required skills and keywords below."}</p>
          <div className="disclaimer" style={{ textAlign: "left" }}>{a.ats.disclaimer}</div>
        </Rise>
        <Rise className="card" i={2}><div className="card-head"><h3>Score breakdown</h3><span className="small muted">weights re-normalised when a component doesn't apply</span></div>
          {a.ats.breakdown.map((b, i) => (
            <motion.div className="meter-row" key={b.label} title={b.explanation} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.15 + i * 0.05 }}>
              <div><div style={{ fontWeight: 500 }}>{b.label}</div><div className="small muted">{b.applicable ? `weight ${Math.round(b.effective_weight * 100)}%` : "not applicable"}</div></div>
              <div><Bar value={b.score ?? 0} cls={barCls(b.score)} /><div className="small text-2 mt-s">{b.explanation}</div></div>
              <div className="val" style={{ color: scoreColor(b.score) }}>{pct(b.score)}</div>
            </motion.div>))}
        </Rise>
      </div>

      <div className="grid g3 mt">
        <Tile index={0} tint="mint" label="Required skills" value={<>{req.matched.length}<small> / {reqTotal}</small></>}><Bar value={reqTotal ? (100 * req.matched.length) / reqTotal : 0} /></Tile>
        <Tile index={1} tint="blue" label="Semantic similarity" value={<>{pct(a.semantic.score)}<small> / 100</small></>} sub="meaning-level match, calibrated" />
        <Tile index={2} tint="yellow" label="Keyword coverage" value={<>{a.keywords.found.length}<small> / {a.keywords.found.length + a.keywords.missing.length}</small></>} sub="important TF-IDF terms from the job ad" />
      </div>

      <div className="grid g2 mt">
        <Rise className="card" i={3}><div className="card-head"><h3>Required skills</h3><span className={`badge ${req.missing.length ? "danger" : "success"}`}>{req.missing.length} missing</span></div>
          <div className="small muted mb-s">Matched</div><Chips items={req.matched} cls="match" />
          <div className="small muted mb-s mt">Missing</div><Chips items={req.missing} cls="miss" />
          {req.partial.length > 0 && <><div className="small muted mb-s mt">Implied (full credit) or related (half credit)</div>
            <div className="chips">{req.partial.map((p, i) => p.implied
              ? <span key={i} className="chip match" title={`Listing ${p.have[0]} demonstrates ${p.required}`}>{p.have[0]} ⇒ {p.required}</span>
              : <span key={i} className="chip partial" title="Related skill, half credit">{p.have.join(", ")} ≈ {p.required}</span>)}</div></>}
        </Rise>
        <Rise className="card" i={4}><div className="card-head"><h3>Preferred skills</h3><span className="badge">{pref.matched.length} / {prefTotal}</span></div>
          {prefTotal ? <><div className="small muted mb-s">Matched</div><Chips items={pref.matched} cls="match" /><div className="small muted mb-s mt">Missing</div><Chips items={pref.missing} cls="miss" /></>
            : <p className="small muted">The job description lists no separate nice-to-have skills.</p>}
          {a.skills.jd_soft_skills.length > 0 && <><div className="small muted mb-s mt">Soft skills mentioned in the job</div><Chips items={a.skills.jd_soft_skills} cls="neutral" /></>}
        </Rise>
      </div>

      <div className="grid g2 mt">
        <Rise className="card" i={5}><div className="card-head"><h3>Keywords</h3></div>
          <div className="small muted mb-s">Found in your resume</div><Chips items={a.keywords.found} cls="match" />
          <div className="small muted mb-s mt">Missing from your resume</div><Chips items={a.keywords.missing} cls="miss" />
          <p className="hint">Use the employer's wording only where it truthfully describes your experience.</p></Rise>
        <Rise className="card" i={6}><div className="card-head"><h3>Experience and education</h3></div>
          <dl className="kv">
            <dt>Experience score</dt><dd><b style={{ fontWeight: 500 }}>{pct(a.experience.score)}</b></dd>
            <dt>Years required</dt><dd>{a.experience.required_years != null ? `${a.experience.required_years}+` : "not stated"}</dd>
            <dt>Years detected</dt><dd>{a.experience.resume_years} (from dated roles)</dd>
            <dt>Relevance</dt><dd>{a.experience.semantic_relevance != null ? `${Math.round(a.experience.semantic_relevance * 100)} / 100 similarity of your experience and projects to the responsibilities` : "—"}</dd>
            <dt>Education</dt><dd>{a.education.message}</dd>
          </dl></Rise>
      </div>

      <Rise className="card mt" i={7}><div className="card-head"><h3>Prioritised suggestions</h3><span className="badge">{a.suggestions.length}</span></div>
        {a.suggestions.length ? <ul className="list-plain">{a.suggestions.map((s, i) => (
          <motion.li key={i} initial={{ opacity: 0, y: 6 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ delay: Math.min(i, 6) * 0.04 }}>
            <div className="row"><span className={`prio ${s.priority}`} /><b style={{ fontWeight: 500 }}>{s.title}</b><span className="badge">{s.category}</span></div>
            <div className="small text-2 mt-s">{s.detail}</div></motion.li>))}</ul> : <p className="muted">No issues found. Nice work.</p>}
      </Rise>

      <div className="grid g2 mt">
        <Rise className="card" i={8}><div className="card-head"><h3>Resume structure</h3><span className={`badge ${scoreClass(a.structure.score * 100)}`}>{Math.round(a.structure.score * 100)}</span></div>
          <ul className="list-plain">{a.structure.checks.map((c, i) => (
            <li key={i} className="row" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}><span style={{ color: c.passed ? "var(--success)" : "var(--danger)" }}><Icon name={c.passed ? "check" : "x"} /></span>
              <div><b style={{ fontWeight: 500 }}>{c.label}</b><div className="small muted">{c.detail}</div></div></li>))}</ul></Rise>
        <Rise className="card" i={9}><div className="card-head"><h3>Detected domain</h3></div>
          {a.domain ? <>
            <p><b style={{ fontWeight: 500 }}>{a.domain.label}</b> <span className="badge primary">{a.domain.group}</span></p>
            {a.domain.top.map(t => <div key={t.label} className="meter-row" style={{ gridTemplateColumns: "1fr 100px 44px" }}><span className="small">{t.label}</span><Bar value={t.probability * 100} /><span className="val small">{Math.round(t.probability * 100)}%</span></div>)}
            <p className="hint">{a.domain.model} classifier · {a.domain.trained_on}. Informational only (not part of the score); projects from other industries can pull the top guess away from your field.</p>
          </> : <p className="muted">Unavailable</p>}
          <div className="mt" style={{ display: "flex", justifyContent: "center" }}><Radar axes={a.ats.breakdown.filter(b => b.applicable).map(b => ({ label: b.label, value: Math.round(b.score) }))} /></div>
        </Rise>
      </div>

      <div className="mt">
        {a.tier === "pro" ? (
          <div className="grid g-1-2">
            <Rise className="card"><div className="card-head"><h3>ML fit prediction</h3><span className="badge pro">Pro</span></div>
              {f ? <>
                <p style={{ fontSize: 22, fontWeight: 500, margin: 0 }}>{f.label}</p>
                {Object.entries(f.probabilities).map(([k, v]) => <div key={k} className="meter-row" style={{ gridTemplateColumns: "110px 1fr 44px" }}><span className="small">{k}</span>
                  <Bar value={v * 100} cls={k === "Good Fit" ? "success" : k === "No Fit" ? "danger" : "warning"} /><span className="val small">{Math.round(v * 100)}%</span></div>)}
                <p className="hint">{f.model} · {f.note}</p>
              </> : <p className="muted">Fit model unavailable.</p>}
              {a.semantic.raw && <><hr /><div className="small muted mb-s">Raw similarity by method</div><dl className="kv">{Object.entries(a.semantic.raw).flatMap(([k, v]) => [<dt key={`k${k}`}>{k}</dt>, <dd key={`v${k}`} className="mono">{v}</dd>])}</dl></>}
            </Rise>
            <Rise className="card"><div className="card-head"><h3>Requirement-by-requirement evidence</h3><span className="badge pro">Pro</span></div>
              <p className="small muted">For each requirement, the resume sentence that matches it best (Sentence-Transformer cosine similarity).</p>
              {(a.evidence || []).length ? a.evidence.map((e, i) => (
                <div key={i} className={`evidence ${e.strength}`}><div className="small"><b style={{ fontWeight: 500 }}>Requirement:</b> {e.requirement}</div>
                  <div className="small text-2 mt-s"><b style={{ fontWeight: 500 }}>Best evidence ({e.strength}, {Math.round(e.raw * 100)}):</b> {e.evidence}</div></div>))
                : <p className="muted small">No requirement sentences detected.</p>}
            </Rise>
          </div>
        ) : (
          <div className="grid g2">
            <LockedCard title="ML fit prediction" text="A classifier trained on labelled resume/job pairs predicts No / Potential / Good Fit." />
            <LockedCard title="Requirement-by-requirement evidence" text="See which line of your resume backs up each requirement, and which requirements have no evidence." />
          </div>
        )}
      </div>
    </>
  );
}
