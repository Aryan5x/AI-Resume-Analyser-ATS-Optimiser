import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { useGo } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Alert, Button, EASE_OUT, EmptyState, Loading, PageHead, Rise, Segmented } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { useSession } from "../lib/session.jsx";
import { handleError, openModal, toast, upgradeModal } from "../lib/ui-store.jsx";

const card = { initial: { opacity: 0, y: 10 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, height: 0, marginBottom: 0, transition: { duration: 0.22 } }, transition: { duration: 0.35, ease: EASE_OUT } };

export default function Optimizer() {
  const q = useQuery();
  const go = useGo();
  const { isPro } = useSession();
  const [tab, setTab] = useState("bullets");
  const [resumes, setResumes] = useState(null);
  const [rid, setRid] = useState(q.get("resume") || "");
  const [resume, setResume] = useState(null);
  const [analyses, setAnalyses] = useState([]);
  const [analysisId, setAnalysisId] = useState(q.get("analysis") || "");
  const [quota, setQuota] = useState("");
  const [accepted, setAccepted] = useState({}); // "<kind>-<i>-<j>" -> new text
  const [selected, setSelected] = useState(null);
  const [ws, setWs] = useState(null); // { loading } | result
  const [custom, setCustom] = useState("");
  const [full, setFull] = useState({ role: "", company: "", jd: "" });
  const [fullRes, setFullRes] = useState(null);
  const [fullBusy, setFullBusy] = useState(false);

  const loadQuota = () => api.get("/api/subscriptions/current").then(s => {
    const qq = s.entitlements.ai_rewrites_per_month;
    setQuota(qq.value == null ? "Unlimited rewrites" : `${qq.used_this_month}/${qq.value} free rewrites used`);
  }).catch(() => {});

  useEffect(() => {
    api.get("/api/resumes").then(list => {
      setResumes(list);
      if (list.length && !list.some(r => String(r.id) === rid)) setRid(String(list[0].id));
    }).catch(handleError);
    loadQuota();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!rid) return;
    setAccepted({}); setWs(null); setSelected(null);
    Promise.all([api.get(`/api/resumes/${rid}`), api.get("/api/analysis/history")]).then(([r, hist]) => {
      setResume(r);
      setAnalyses(hist.items.filter(h => h.resume_id === r.id));
      setFull(x => ({ ...x, role: x.role || r.parsed.domain?.label || "" }));
    }).catch(handleError);
  }, [rid]);

  async function rewrite(text, key) {
    setSelected(key);
    setWs({ loading: true });
    try {
      const res = await api.post("/api/optimizer/rewrite", { bullet: text, resume_id: resume.id, analysis_id: analysisId ? +analysisId : null });
      loadQuota();
      setWs({ ...res, key, alts: res.alternatives.map((a, i) => ({ ...a, id: i, text: a.text, state: "open" })) });
    } catch (e) { handleError(e); setWs(null); }
  }

  const textOf = key => {
    if (accepted[key]) return accepted[key];
    const [kind, i, j] = key.split("-");
    return resume.parsed[kind][+i].bullets[+j];
  };

  function applyAccepted(doc) {
    const sections = { experience: "Experience", projects: "Projects" };
    for (const [key, text] of Object.entries(accepted)) {
      const [kind, i, j] = key.split("-");
      const sec = doc.sections.find(s => s.heading === sections[kind]);
      if (sec?.items?.[+i]?.bullets?.[+j] !== undefined) sec.items[+i].bullets[+j] = text;
    }
    return doc;
  }

  function saveVersionDialog(prefillDoc = null) {
    const name = { current: null }, company = { current: null }, role = { current: null };
    openModal({
      title: "Save optimized version",
      body: <>
        <div className="field"><label>Version name</label><input ref={name} type="text" maxLength={200} placeholder="e.g. Google, ML Engineer" autoFocus /></div>
        <div className="grid g2"><div className="field"><label>Target company</label><input ref={company} type="text" defaultValue={full.company} /></div>
          <div className="field"><label>Target role</label><input ref={role} type="text" defaultValue={full.role} /></div></div>
      </>,
      actions: [{ label: "Cancel", cls: "secondary" }, { label: "Save version", busyText: "Saving…", onClick: async close => {
        const n = name.current.value.trim();
        if (!n) { toast("Give the version a name.", "error"); return false; }
        try {
          const doc = prefillDoc || applyAccepted(await api.get(`/api/optimizer/template/${resume.id}`));
          const v = await api.post("/api/optimizer/save-version", { resume_id: resume.id, name: n, target_company: company.current.value.trim() || null,
            target_role: role.current.value.trim() || null, content: doc, source: prefillDoc ? "ai" : "optimizer", analysis_id: analysisId ? +analysisId : null });
          close(); toast("Version saved", "success");
          go(`/versions?id=${v.id}`);
        } catch (e) { handleError(e); }
        return false;
      } }],
    });
  }

  async function runFull() {
    if (!isPro) return upgradeModal({ message: "AI resume tailoring is a Pro feature." });
    if (!full.role.trim()) return toast("Enter a target role.", "error");
    setFullBusy(true); setFullRes(null);
    try {
      setFullRes(await api.post("/api/pro/resume-optimization", { resume_id: resume.id, target_role: full.role.trim(),
        target_company: full.company.trim() || null, job_description: full.jd.trim() || null }));
    } catch (e) { handleError(e); }
    setFullBusy(false);
  }

  const nAccepted = Object.keys(accepted).length;

  return (
    <>
      <PageHead title="Resume optimizer" sub="Rewrite bullets with AI. Suggestions never invent achievements, metrics or technologies."
        actions={<select style={{ minWidth: 240 }} value={rid} onChange={e => setRid(e.target.value)}>
          {resumes?.length ? resumes.map(r => <option key={r.id} value={r.id}>{r.title} ({fmtDate(r.created_at)})</option>) : <option value="">No resumes yet: upload one first</option>}</select>} />
      <Segmented id="optimizer" value={tab} onChange={t => { setTab(t); if (t === "full" && !isPro) upgradeModal({ message: "AI resume tailoring rewrites your summary, every bullet and your skills order for a target job, with before/after review." }); }}
        options={[{ value: "bullets", label: "Bullet rewriter" }, { value: "full", label: <>AI resume tailoring <span className="badge pro">Pro</span></> }]} />

      <AnimatePresence mode="wait">
        {tab === "bullets" ? (
          <motion.section key="bullets" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>
            <div className="grid g-1-2">
              <div className="card"><div className="card-head"><h3>Your bullets</h3><span className="small muted">{quota}</span></div>
                <div className="field"><label htmlFor="analysis">Tailor to a job (optional)</label>
                  <select id="analysis" value={analysisId} onChange={e => setAnalysisId(e.target.value)}><option value="">No job (general improvement)</option>
                    {analyses.map(h => <option key={h.id} value={h.id}>{h.job_title || "Untitled"} · {Math.round(h.ats_score)} · {fmtDate(h.created_at)}</option>)}</select></div>
                {!resume ? <Loading /> : (
                  <div className="stack">
                    {[["experience", "Experience"], ["projects", "Projects"]].map(([k, label]) => resume.parsed[k].length ? (
                      <div key={k}><div className="small muted mb-s" style={{ fontWeight: 500 }}>{label}</div>
                        {resume.parsed[k].map((e, i) => (
                          <div className="mb-s" key={i}><b className="small" style={{ fontWeight: 500 }}>{e.title}</b>
                            {e.bullets.map((_, j) => {
                              const key = `${k}-${i}-${j}`;
                              return (
                                <motion.button key={key} className={`bullet ${selected === key ? "selected" : ""} ${accepted[key] ? "accepted" : ""}`} onClick={() => rewrite(textOf(key), key)}
                                  whileTap={{ scale: 0.99 }} layout="position">
                                  <span className="small">{textOf(key)}</span>
                                </motion.button>);
                            })}
                          </div>))}
                      </div>) : null)}
                    {!resume.parsed.experience.length && !resume.parsed.projects.length && <p className="muted small">No bullets were detected. Paste one below.</p>}
                  </div>)}
                <div className="field mt"><label htmlFor="custom">…or paste any bullet</label>
                  <textarea id="custom" rows={3} placeholder="e.g. Worked on the backend APIs for the app" value={custom} onChange={e => setCustom(e.target.value)} />
                  <button className="btn secondary sm mt-s" onClick={() => { if (custom.trim().length < 5) return toast("Paste a bullet first.", "error"); rewrite(custom.trim(), null); }}>Rewrite this</button></div>
              </div>

              <div className="stack">
                <AnimatePresence mode="wait">
                  {!ws ? <motion.div key="empty" className="card" exit={{ opacity: 0 }}><EmptyState title="Select a bullet" text="Pick a bullet on the left to see improved alternatives side by side with the original." /></motion.div>
                    : ws.loading ? <motion.div key="loading" className="card" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}><Loading text="Generating safe alternatives…" /></motion.div>
                      : <motion.div key={`ws-${ws.key}-${ws.original}`} className="stack" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE_OUT }}>
                        {ws.notice && <Alert type="warning">{ws.notice}</Alert>}
                        <div className="card"><div className="card-head"><h3>Suggestions</h3>
                          {ws.provider.provider === "rule_based" ? <span className="badge">Rule-based rewriting</span> : <span className="badge pro">{ws.provider.provider} · {ws.provider.model}</span>}</div>
                          <AnimatePresence initial={false}>
                            {ws.alts.filter(a => a.state !== "rejected").map((alt, i) => (
                              <motion.div key={alt.id} className="compare mb" {...card} transition={{ ...card.transition, delay: i * 0.06 }} style={{ opacity: alt.state === "accepted" ? 0.55 : 1 }}>
                                <div className="side before"><div className="tag">Original</div><div className="small">{ws.original}</div></div>
                                <div className="side"><div className="tag">Suggestion {alt.id + 1}</div>
                                  <textarea className="small" rows={3} value={alt.text} onChange={e => setWs(w => ({ ...w, alts: w.alts.map(x => x.id === alt.id ? { ...x, text: e.target.value } : x) }))} />
                                  <div className="small muted mt-s">{alt.rationale}</div>
                                  {alt.keywords_used.length > 0 && <div className="chips mt-s">{alt.keywords_used.map(k => <span key={k} className="chip match">{k}</span>)}</div>}
                                  <div className="row mt-s">
                                    <button className="btn sm success" onClick={() => {
                                      const text = alt.text.trim();
                                      if (ws.key) setAccepted(acc => ({ ...acc, [ws.key]: text })); else navigator.clipboard?.writeText(text);
                                      setWs(w => ({ ...w, alts: w.alts.map(x => x.id === alt.id ? { ...x, state: "accepted" } : x) }));
                                      toast(ws.key ? "Edit accepted. Save a version when you're done." : "Copied to clipboard", "success");
                                    }}><Icon name="check" /> Accept</button>
                                    <button className="btn sm ghost" onClick={() => setWs(w => ({ ...w, alts: w.alts.map(x => x.id === alt.id ? { ...x, state: "rejected" } : x) }))}>Reject</button>
                                  </div></div>
                              </motion.div>))}
                          </AnimatePresence>
                          {!ws.alts.length && <p className="muted">No safe alternative was produced. The bullet may already be strong.</p>}
                        </div>
                        {ws.rejected.length > 0 && <div className="card"><h4>Blocked by the fabrication guard ({ws.rejected.length})</h4>
                          {ws.rejected.map((r, i) => <div key={i} className="evidence weak"><div className="small">{r.text}</div><div className="small" style={{ color: "var(--danger)" }}>{r.issues.join("; ")}</div></div>)}</div>}
                      </motion.div>}
                </AnimatePresence>
                <div className="card"><div className="row between"><span className="small text-2"><b style={{ fontWeight: 500 }}>{nAccepted}</b> accepted edit(s) for this resume</span>
                  <button className="btn sm" disabled={!nAccepted} onClick={() => saveVersionDialog()}>Save as new version</button></div></div>
              </div>
            </div>
          </motion.section>
        ) : (
          <motion.section key="full" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>
            <div className="card">
              <div className="grid g3">
                <div className="field"><label htmlFor="tRole">Target role</label><input id="tRole" type="text" placeholder="e.g. Machine Learning Engineer" value={full.role} onChange={e => setFull(x => ({ ...x, role: e.target.value }))} /></div>
                <div className="field"><label htmlFor="tCompany">Target company (optional)</label><input id="tCompany" type="text" value={full.company} onChange={e => setFull(x => ({ ...x, company: e.target.value }))} /></div>
                <div className="field"><label>&nbsp;</label><Button className="pro block" busy={fullBusy} busyText="Tailoring…" onClick={runFull}>Tailor my resume</Button></div>
              </div>
              <div className="field"><label htmlFor="tJD">Job description (recommended)</label><textarea id="tJD" rows={6} value={full.jd} onChange={e => setFull(x => ({ ...x, jd: e.target.value }))} /></div>
            </div>
            <div className="stack mt">
              {fullBusy && <div className="card"><Loading text="Rewriting summary, bullets and skills, then checking every edit with the fabrication guard…" /></div>}
              {fullRes && <FullResult res={fullRes} onSave={saveVersionDialog} />}
            </div>
          </motion.section>
        )}
      </AnimatePresence>
    </>
  );
}

function FullResult({ res, onSave }) {
  const ed = res.edits;
  const [decisions, setDecisions] = useState({});
  const [texts, setTexts] = useState(() => ed.bullets.map(b => b.suggested));
  const summary = useRef(null);
  const mark = (i, v) => setDecisions(d => ({ ...d, [i]: v }));

  const save = () => {
    const d = structuredClone(res.document);
    const s = summary.current.value.trim();
    if (s) { const sec = d.sections.find(x => x.heading === "Summary"); if (sec) sec.text = s; else d.sections.unshift({ heading: "Summary", text: s }); }
    const order = ed.skills.suggested, skillsSec = d.sections.find(x => x.heading === "Technical Skills");
    const rank = v => (order.indexOf(v) < 0 ? 999 : order.indexOf(v));
    if (skillsSec) skillsSec.skills.forEach(c => c.skills.sort((a, b) => rank(a) - rank(b)));
    ed.bullets.forEach((b, i) => {
      if (!decisions[i]) return;
      const [kind, ei, bj] = b.id.split("-");
      const sec = d.sections.find(x => x.heading === (kind === "experience" ? "Experience" : "Projects"));
      if (sec?.items?.[+ei]) sec.items[+ei].bullets[+bj] = texts[i].trim();
    });
    onSave(d);
  };

  return (
    <motion.div className="stack" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE_OUT }}>
      {ed.notice && <Alert type="warning">{ed.notice}</Alert>}
      <Alert type="info">{ed.policy} Provider: <b style={{ fontWeight: 500 }}>{ed.provider.provider}</b>.</Alert>
      <div className="card"><h3>Professional summary</h3>
        <div className="compare"><div className="side before"><div className="tag">Before</div><div className="small">{ed.summary.original || "(no summary)"}</div></div>
          <div className="side"><div className="tag">After</div><textarea ref={summary} rows={4} className="small" defaultValue={ed.summary.suggested} />
            {ed.summary.issues.length > 0 && <div className="small" style={{ color: "var(--danger)" }}>{ed.summary.issues.join("; ")}</div>}</div></div></div>
      <div className="card"><div className="card-head"><h3>Bullets ({ed.bullets.length})</h3><button className="btn sm secondary" onClick={() => ed.bullets.forEach((_, i) => mark(i, true))}>Accept all</button></div>
        {ed.bullets.length ? ed.bullets.map((b, i) => (
          <motion.div key={i} className="compare mb" animate={{ opacity: decisions[i] === false ? 0.5 : 1 }}>
            <div className="side before"><div className="tag">{b.entry}</div><div className="small">{b.text}</div></div>
            <div className="side"><div className="tag">Suggested</div><textarea rows={3} className="small" value={texts[i]} onChange={e => setTexts(t => t.map((x, j) => (j === i ? e.target.value : x)))} />
              <div className="small muted">{b.rationale}</div>
              <div className="row mt-s"><button className="btn sm success" onClick={() => mark(i, true)}>Accept</button><button className="btn sm ghost" onClick={() => mark(i, false)}>Reject</button>
                <span className="small muted">{decisions[i] === true ? "accepted" : decisions[i] === false ? "rejected" : ""}</span></div></div>
          </motion.div>)) : <p className="muted">No bullet changes suggested.</p>}
        {ed.rejected.length > 0 && <><h4>Blocked by the fabrication guard</h4>{ed.rejected.map((r, i) => <div key={i} className="evidence weak small">{r.suggested}<br /><span style={{ color: "var(--danger)" }}>{r.issues.join("; ")}</span></div>)}</>}
      </div>
      <div className="card"><h3>Skills order</h3><div className="compare"><div className="side before"><div className="tag">Before</div><div className="small">{ed.skills.original.join(", ")}</div></div>
        <div className="side"><div className="tag">After (job-relevant first)</div><div className="small">{ed.skills.suggested.join(", ")}</div></div></div></div>
      {ed.recommendations.length > 0 && <div className="card"><h3>Things you could add (only if true)</h3><ul className="small text-2">{ed.recommendations.map((r, i) => <li key={i}>{r}</li>)}</ul></div>}
      <div className="row" style={{ justifyContent: "flex-end" }}><button className="btn lg pro" onClick={save}>Save tailored version</button></div>
    </motion.div>
  );
}
