import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { useGo } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Button, EASE_OUT, EmptyState, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { confirmDialog, handleError, toast } from "../lib/ui-store.jsx";

function SkillChips({ list, cls }) {
  if (!list.length) return <span className="small muted">None detected</span>;
  return <div className="chips">{list.map(s => <span key={s.name} className={`chip ${cls}`} title={`weight ${s.weight}, ${s.mentions} mention(s)`}>{s.name}</span>)}</div>;
}

function Result({ p, onUse }) {
  const byCat = {};
  [...p.required_skills, ...p.preferred_skills].forEach(s => (byCat[s.category_label] ||= []).push(s.name));
  const years = p.min_years_experience != null ? `${p.min_years_experience}${p.max_years_experience ? "–" + p.max_years_experience : "+"} yrs` : "Not stated";
  return (
    <motion.div className="stack" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: EASE_OUT }}>
      <div className="card"><div className="card-head"><div><h2>{p.title || "Untitled role"}</h2><div className="small muted">{p.word_count} words · sections: {p.sections_found.join(", ") || "none (flat text)"}</div></div>
        <button className="btn" onClick={onUse}><Icon name="target" /> Analyze my resume for this job</button></div>
        <div className="grid g3">
          <div className="tile peach"><span className="label">Experience</span><span className="value" style={{ fontSize: 22 }}>{years}</span><span className="sub">{p.seniority || ""}</span></div>
          <div className="tile blue"><span className="label">Education</span><span className="value" style={{ fontSize: 22 }}>{(p.education_level || "Not stated").replace("_", " ")}</span>
            <span className="sub">{p.education_fields.map(x => x.replace("_", " ")).join(", ")}{p.education_level && !p.education_required ? " · or equivalent experience" : ""}</span></div>
          <div className="tile mint"><span className="label">Skills</span><span className="value" style={{ fontSize: 22 }}>{p.required_skills.length} required · {p.preferred_skills.length} preferred</span></div>
        </div></div>
      <div className="grid g2">
        <div className="card"><h3>Required skills</h3><SkillChips list={p.required_skills} cls="miss" /></div>
        <div className="card"><h3>Preferred skills</h3><SkillChips list={p.preferred_skills} cls="partial" /></div>
      </div>
      <div className="card"><h3>Skills by category</h3>
        {Object.entries(byCat).length ? Object.entries(byCat).map(([c, s]) => <div key={c} className="row mb-s" style={{ alignItems: "flex-start" }}><b className="small" style={{ minWidth: 160, fontWeight: 500 }}>{c}</b><span className="small text-2">{s.join(", ")}</span></div>)
          : <p className="muted small">No skills detected.</p>}
        {p.soft_skills.length > 0 && <div className="mt"><b className="small" style={{ fontWeight: 500 }}>Soft skills:</b> <span className="small text-2">{p.soft_skills.join(", ")}</span></div>}
        {p.certifications.length > 0 && <div className="mt-s"><b className="small" style={{ fontWeight: 500 }}>Certifications:</b> <span className="small text-2">{p.certifications.join(", ")}</span></div>}</div>
      <div className="card"><h3>Important keywords <span className="small muted">(TF-IDF against our job/resume corpus)</span></h3>
        <div className="chips">{p.keywords.map(k => <span key={k.term} className="chip neutral" title={`weight ${k.weight}`}>{k.term}</span>)}</div></div>
      <div className="grid g2">
        <div className="card"><h3>Responsibilities</h3>{p.responsibilities.length ? <ul className="small text-2">{p.responsibilities.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="muted small">None detected.</p>}</div>
        <div className="card"><h3>Qualifications</h3>{p.qualifications.length ? <ul className="small text-2">{p.qualifications.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="muted small">None detected.</p>}</div>
      </div>
    </motion.div>
  );
}

export default function Jobs() {
  const go = useGo();
  const [f, setF] = useState({ title: "", company: "", jd: "", save: false });
  const [saved, setSaved] = useState(null);
  const [parsed, setParsed] = useState(null);
  const [lastText, setLastText] = useState("");
  const [busy, setBusy] = useState(false);
  const loadSaved = () => api.get("/api/jobs").then(setSaved).catch(e => { handleError(e); setSaved([]); });
  useEffect(() => { loadSaved(); }, []);

  async function analyze() {
    const text = f.jd.trim();
    if (text.length < 40) return toast("Paste a longer job description.", "error");
    setBusy(true);
    try {
      const res = await api.post(`/api/jobs/analyze?save=${f.save}`, { text, title: f.title.trim() || null, company: f.company.trim() || null });
      setLastText(text); setParsed(res.parsed);
      if (res.id) { toast("Saved to your jobs", "success"); loadSaved(); }
    } catch (e) { handleError(e); }
    setBusy(false);
  }

  async function open(id) {
    try {
      const j = await api.get(`/api/jobs/${id}`);
      setF(x => ({ ...x, jd: j.text, title: j.title || "", company: j.company || "" }));
      setLastText(j.text); setParsed(j.parsed);
    } catch (e) { handleError(e); }
  }

  async function deleteJob(e, id, title) {
    e.preventDefault();
    e.stopPropagation();
    if (!await confirmDialog("Delete saved job?", `Are you sure you want to delete "${title || "Untitled"}"?`, "Delete", true)) return;
    try {
      await api.del(`/api/jobs/${id}`);
      toast("Job deleted", "success");
      loadSaved();
    } catch (err) { handleError(err); }
  }

  const set = k => e => setF(x => ({ ...x, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  return (
    <>
      <PageHead title="Job description analyzer" sub="See what a job actually asks for before you tailor your resume." />
      <div className="grid g-1-2">
        <Rise className="card" i={1}>
          <div className="field"><label htmlFor="title">Job title (optional)</label><input id="title" type="text" maxLength={200} value={f.title} onChange={set("title")} /></div>
          <div className="field"><label htmlFor="company">Company (optional)</label><input id="company" type="text" maxLength={120} value={f.company} onChange={set("company")} /></div>
          <div className="field"><label htmlFor="jd">Job description</label><textarea id="jd" rows={16} placeholder="Paste a job description…" value={f.jd} onChange={set("jd")} /></div>
          <div className="row"><Button busy={busy} busyText="Analyzing…" onClick={analyze}>Analyze job</Button>
            <label className="row small" style={{ margin: 0, fontWeight: 500 }}><input type="checkbox" checked={f.save} onChange={set("save")} /> Save to my jobs</label></div>
          <hr /><h4>Saved jobs</h4>
          <div className="small">{saved === null ? <span className="muted">Loading…</span> : saved.length ? saved.map(j => (
            <div key={j.id} className="row between" style={{ padding: "6px 0" }}>
              <a href="#" onClick={e => { e.preventDefault(); open(j.id); }} style={{ flex: 1, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", marginRight: 8 }}>
                {j.title || "Untitled"}{j.company ? ` · ${j.company}` : ""}
              </a>
              <div className="row" style={{ gap: 6, flex: "none" }}>
                <span className="muted">{fmtDate(j.created_at)}</span>
                <button
                  className="btn sm ghost"
                  style={{ width: 24, height: 24, padding: 0 }}
                  title="Delete job"
                  aria-label="Delete job"
                  onClick={e => deleteJob(e, j.id, j.title)}
                >
                  <Icon name="trash" />
                </button>
              </div>
            </div>
          )) : <span className="muted">No saved jobs yet.</span>}</div>
        </Rise>
        <div>
          <AnimatePresence mode="wait">
            {parsed ? <Result key={lastText.length + (parsed.title || "")} p={parsed} onUse={() => { sessionStorage.setItem("resumeiq.jd", lastText); go("/analyze"); }} />
              : <motion.div key="empty" className="card" exit={{ opacity: 0 }}><EmptyState title="Paste a job description" text="We'll extract required vs preferred skills, experience, education, responsibilities and the most important keywords." /></motion.div>}
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
