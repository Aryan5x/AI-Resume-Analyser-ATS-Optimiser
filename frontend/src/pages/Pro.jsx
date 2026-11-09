import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { BarChart, Radar } from "../components/Charts.jsx";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Alert, Bar, Button, EASE_OUT, EmptyState, Loading, PageHead, Rise, Segmented, Tile } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { useSession } from "../lib/session.jsx";
import { handleError, openModal, toast, upgradeModal } from "../lib/ui-store.jsx";

const TABS = [
  { value: "projects", label: "Project recommendations" }, { value: "company", label: "Company optimization" },
  { value: "gap", label: "Career gap analysis" }, { value: "roadmap", label: "Roadmap" }, { value: "saved", label: "Saved and history" },
];
const HINT = {
  projects: "Ranks projects by the job-relevant skills you're missing, avoiding ones too similar to your existing work.",
  company: "Actual requirements from your job description, market signals from real postings, and tailored resume edits.",
  gap: "Coverage by skill category, missing skills, project, experience and education gaps, and an action plan.",
  roadmap: "High, medium and optional steps you can tick off as you complete them.", saved: "",
};
const ENDPOINT = { projects: "project-recommendations", company: "company-optimization", gap: "career-gap-analysis", roadmap: "skill-roadmap" };
const KIND = { project_recommendations: "Projects", career_gap: "Gap analysis", roadmap: "Roadmap", company_optimization: "Company optimization", resume_optimization: "Resume optimization" };
const REPORT_TAB = { project_recommendations: "projects", career_gap: "gap", roadmap: "roadmap", company_optimization: "company" };

function Provenance({ p }) {
  return (
    <div className="card flat">
      <div className="chips">
        {p.job_description && <span className="badge success">Actual requirements: your job description</span>}
        {(p.company_postings_role || p.company) && <span className="badge primary">Market: {p.company || ""} {p.company_postings_role || ""} postings</span>}
        {p.posting_role && <span className="badge primary">Market: {p.posting_role} postings (data_jobs 2023)</span>}
        {p.resume_role && <span className="badge">Inferred: '{p.resume_role}' resumes (Resume Atlas)</span>}
      </div>
      {p.notes?.length > 0 && <p className="small text-2 mt-s">{p.notes.join(" ")}</p>}
      {!p.job_description && <p className="small text-2 mt-s">Tip: paste a real posting above to ground the report in actual requirements.</p>}
      <p className="disclaimer mt-s">{p.disclaimer}</p>
    </div>
  );
}

function ProjectCard({ p, i, onSave }) {
  const [saved, setSaved] = useState(false);
  return (
    <motion.div className="card" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 5) * 0.06, duration: 0.4, ease: EASE_OUT }}>
      <div className="card-head"><div><h3>{i + 1}. {p.title}</h3>
        <div className="row small"><span className={`badge ${p.difficulty === "advanced" ? "danger" : p.difficulty === "intermediate" ? "warning" : "success"}`}>{p.difficulty}</span>
          <span className="muted">~{p.estimated_weeks} week(s)</span>{p.ai_generated && <span className="badge pro">AI-generated idea</span>}
          {p.coverage_after != null && <span className="badge primary">requirement coverage {p.coverage_before}% → {p.coverage_after}%</span>}</div></div>
        {onSave && <button className="btn sm secondary" disabled={saved} onClick={async () => { if (await onSave(p)) setSaved(true); }}>{saved ? <><Icon name="check" /> Saved</> : "Save project"}</button>}</div>
      {p.why_for_you && <Alert type="info" icon="target"><b style={{ fontWeight: 500 }}>Why for you:</b> {p.why_for_you}</Alert>}
      <p className="mt">{p.overview}</p>
      <dl className="kv">
        <dt>Problem</dt><dd>{p.problem}</dd><dt>Why it's valuable</dt><dd>{p.value}</dd>
        <dt>Technologies</dt><dd>{(p.technologies || []).join(", ")}</dd>
        <dt>Skills demonstrated</dt><dd><div className="chips">{(p.skills || []).map(s => <span key={s} className={`chip ${(p.skills_gained || []).includes(s) ? "miss" : "match"}`}>{s}</span>)}</div>
          <div className="hint">Red = skills you'd newly demonstrate · highlighted = builds on what you have</div></dd>
        <dt>Key features</dt><dd><ul className="small" style={{ margin: 0, paddingLeft: 18 }}>{(p.key_features || []).map((f, j) => <li key={j}>{f}</li>)}</ul></dd>
        <dt>Architecture</dt><dd className="small">{p.architecture}</dd><dt>Resume impact</dt><dd className="small">{p.resume_impact}</dd>
        <dt>You'll learn</dt><dd className="small">{(p.learn || []).join(", ")}</dd>
      </dl>
      {p.evidence?.length > 0 && <details className="mt-s"><summary className="small" style={{ cursor: "pointer" }}>Evidence for these skills</summary>
        {p.evidence.map((e, j) => <div key={j} className="evidence small"><b style={{ fontWeight: 500 }}>{e.skill}</b>: {e.source}</div>)}</details>}
    </motion.div>
  );
}

const saveProject = async p => {
  try { await api.post("/api/pro/saved-projects", { title: p.title, data: p }); toast("Project saved", "success"); return true; } catch (e) { handleError(e); return false; }
};

function Projects({ r }) {
  const all = [...r.projects, ...(r.ai_projects || [])];
  return (
    <>
      <Provenance p={r.provenance} />
      <div className="card mt"><div className="card-head"><h3>Your profile as we read it</h3><span className="badge">{r.profile.level} · {r.profile.years} yrs</span></div>
        <div className="small muted mb-s">Skills demonstrated in projects and experience</div>
        <div className="chips">{r.profile.applied.slice(0, 30).map(s => <span key={s} className="chip match">{s}</span>)}</div>
        <div className="small muted mb-s mt">Existing projects (we avoid recommending near-duplicates)</div>
        <div className="small">{r.profile.projects.map(p => p.title).join(" · ") || "—"}</div></div>
      <div className="stack mt">{all.length ? all.map((p, i) => <ProjectCard key={p.title + i} p={p} i={i} onSave={saveProject} />)
        : <div className="card"><EmptyState title="No gaps found" text="Your resume already covers this role's requirements well." /></div>}</div>
      {r.llm && <p className="small muted">AI ideas generated with {r.llm.provider} ({r.llm.model}) from your measured skill gaps.</p>}
    </>
  );
}

function Gap({ r }) {
  const g = r.gap;
  const src = m => m.actual ? <span className="badge success">actual</span> : <span className="badge">market</span>;
  return (
    <>
      <Provenance p={r.provenance} />
      <div className="grid g-1-2 mt">
        <div className="card" style={{ textAlign: "center" }}>
          <Tile tint="blue" label="Requirement coverage" value={<>{g.overall_coverage}<small>%</small></>} sub="weighted by importance" />
          <div className="mt" style={{ display: "flex", justifyContent: "center" }}><Radar axes={g.categories.slice(0, 8).map(c => ({ label: c.category, value: Math.round(c.coverage) }))} size={300} /></div>
        </div>
        <div className="card"><h3>Coverage by skill category</h3>
          <BarChart data={g.categories.map(c => ({ label: c.category, value: Math.round(c.coverage), color: c.coverage >= 70 ? "var(--success)" : c.coverage >= 40 ? "var(--warning)" : "var(--danger)" }))} horizontal max={100} valueSuffix="%" /></div>
      </div>
      <div className="grid g2 mt">
        <div className="card"><h3>Missing skills <span className="badge danger">{g.missing_skills.length}</span></h3>
          <ul className="list-plain">{g.missing_skills.slice(0, 12).map(m => (
            <li key={m.name}><div className="row between"><b className="small" style={{ fontWeight: 500 }}>{m.name}</b><span className="row">{src(m)}<span className="badge">{Math.round(m.importance * 100)}</span></span></div>
              <div className="small muted">{m.sources[0].detail}</div></li>))}</ul></div>
        <div className="stack">
          <div className="card"><h3>Project experience gaps</h3>{g.project_gaps.length ? <><p className="small text-2">Listed in your skills but not shown in any project or job:</p>
            <div className="chips">{g.project_gaps.map(p => <span key={p.name} className="chip partial">{p.name}</span>)}</div></> : <p className="small muted">Every important skill you list is backed by a project or experience bullet.</p>}</div>
          <div className="card"><h3>Experience and education</h3><p className="small">{g.experience_gap ? g.experience_gap.message : "The job description states no years requirement (or none was provided)."}</p>
            <p className="small">{g.education_gap ? g.education_gap.message : "No education requirement provided."}</p></div>
          <div className="card"><h3>Presentation issues</h3>{g.presentation_issues.length ? <ul className="small">{g.presentation_issues.map((c, i) => <li key={i}><b style={{ fontWeight: 500 }}>{c.label}:</b> {c.detail}</li>)}</ul> : <p className="small muted">No structural issues found.</p>}</div>
        </div>
      </div>
      <div className="card mt"><h3>Prioritised action plan</h3><ul className="list-plain">{g.action_plan.map((a, i) => (
        <li key={i}><div className="row"><span className={`prio ${a.priority}`} /><b style={{ fontWeight: 500 }}>{a.action}</b></div><div className="small muted">{a.why}</div></li>))}</ul></div>
    </>
  );
}

function ReqTable({ list }) {
  if (!list.length) return <p className="small muted">None.</p>;
  return (
    <div className="table-wrap"><table><thead><tr><th>Skill</th><th>Source</th><th>Importance</th><th>You</th></tr></thead>
      <tbody>{list.map(x => (
        <tr key={x.name}><td><b className="small" style={{ fontWeight: 500 }}>{x.name}</b><div className="small muted">{x.category}</div></td><td className="small">{x.sources[0].detail}</td>
          <td><div style={{ width: 80 }}><Bar value={x.importance * 100} /></div></td>
          <td>{x.present ? <span className="badge success">have</span> : <span className="badge danger">missing</span>}</td></tr>))}</tbody></table></div>
  );
}

function Company({ r, resumeId }) {
  const ed = r.resume_edits;
  return (
    <>
      <Provenance p={r.provenance} />
      <div className="grid g3 mt">
        <Tile tint="blue" label="Coverage" value={<>{r.coverage}<small>%</small></>} sub={`${r.company || "Target company"} · ${r.role}`} />
        <Tile index={1} tint="mint" label="Skills present" value={r.skills_present.length} />
        <Tile index={2} tint="peach" label="Skills missing" value={r.skills_missing.length} />
      </div>
      <div className="card mt"><h3>Actual requirements <span className="small muted">(from the job description you provided)</span></h3>
        {r.actual_requirements.length ? <ReqTable list={r.actual_requirements} /> : <p className="small text-2">No job description was provided, so there are no actual requirements. Paste a current posting from the official careers page for a precise report.</p>}</div>
      <div className="card mt"><h3>Technologies frequently mentioned in relevant postings <span className="small muted">(market signals, inferred)</span></h3><ReqTable list={r.market_signals} /></div>
      <div className="grid g2 mt">
        <div className="card"><h3>Qualification and experience gaps</h3><p className="small">{r.qualification_gaps ? r.qualification_gaps.message : "No education requirement stated."}</p>
          <p className="small">{r.experience_gap ? r.experience_gap.message : "No years requirement stated."}</p>
          {r.project_requirements.length > 0 && <p className="small"><b style={{ fontWeight: 500 }}>Show these in a project:</b> {r.project_requirements.map(p => p.name).join(", ")}</p>}</div>
        <div className="card"><h3>Competencies to demonstrate</h3>
          {r.competencies.from_job_description.length > 0 && <div className="chips mb-s">{r.competencies.from_job_description.map(c => <span key={c} className="chip neutral">{c}</span>)}</div>}
          <ul className="small text-2">{r.competencies.interview_focus.map((t, i) => <li key={i}>{t}</li>)}</ul></div>
      </div>
      <div className="card mt"><div className="card-head"><h3>Tailored resume improvements</h3><TLink className="btn sm" to={`/optimizer?resume=${resumeId}`}>Open in optimizer</TLink></div>
        {ed.notice && <div className="mb"><Alert type="warning">{ed.notice}</Alert></div>}
        {ed.summary.suggested && <div className="compare mb"><div className="side before"><div className="tag">Summary before</div><div className="small">{ed.summary.original || "(none)"}</div></div>
          <div className="side"><div className="tag">Summary after</div><div className="small">{ed.summary.suggested}</div></div></div>}
        {ed.bullets.slice(0, 8).map((b, i) => <div key={i} className="compare mb"><div className="side before"><div className="tag">{b.entry}</div><div className="small">{b.text}</div></div>
          <div className="side"><div className="tag">Suggested</div><div className="small">{b.suggested}</div></div></div>)}
        <p className="small muted">{ed.policy}</p></div>
    </>
  );
}

function Roadmap({ r }) {
  const [items, setItems] = useState(r.items);
  const done = items.filter(i => i.status === "done").length;
  const update = async (id, status) => {
    try {
      const res = await api.patch(`/api/pro/roadmap-items/${id}`, { status });
      setItems(list => list.map(i => (i.id === id ? { ...i, status: res.item.status } : i)));
      toast(`Progress: ${res.progress.done}/${res.progress.total}`, "success", 2000);
    } catch (e) { handleError(e); }
  };
  return (
    <>
      <Provenance p={r.provenance} />
      <div className="card mt"><div className="row between"><div><h3 style={{ margin: 0 }}>Your roadmap</h3><span className="small muted">Current requirement coverage {r.coverage}%</span></div>
        <div style={{ minWidth: 220 }}><div className="row between small"><span>Progress</span><b style={{ fontWeight: 500 }}>{done} / {items.length}</b></div><Bar value={done} max={Math.max(1, items.length)} cls="success" /></div></div></div>
      {[["high", "High priority"], ["medium", "Medium priority"], ["optional", "Optional improvements"]].map(([k, label]) => {
        const group = items.filter(i => i.priority === k);
        if (!group.length) return null;
        return (
          <div className="card mt" key={k}><h3><span className={`prio ${k}`} />{label} <span className="badge">{group.length}</span></h3>
            <ul className="list-plain">{group.map(i => (
              <li key={i.id} className="row" style={{ alignItems: "flex-start", flexWrap: "nowrap" }}>
                <select value={i.status} style={{ width: 130 }} onChange={e => update(i.id, e.target.value)}>{["todo", "in_progress", "done"].map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select>
                <motion.div style={{ flex: 1 }} animate={{ opacity: i.status === "done" ? 0.55 : 1 }}>
                  <b className="small" style={{ fontWeight: 500, textDecoration: i.status === "done" ? "line-through" : "none" }}>{i.title}</b> <span className="badge">{i.category}</span>
                  <div className="small text-2">{i.reason}</div>{i.evidence && <div className="small muted">{i.evidence}</div>}
                </motion.div></li>))}</ul></div>
        );
      })}
    </>
  );
}

function Saved({ onOpenReport }) {
  const [data, setData] = useState(null);
  useEffect(() => {
    Promise.all([api.get("/api/pro/saved-projects"), api.get("/api/pro/reports")]).then(([saved, reports]) => setData({ saved, reports })).catch(e => { handleError(e); setData({ saved: [], reports: [] }); });
  }, []);
  if (!data) return <Loading />;
  return (
    <div className="grid g2">
      <div className="card"><h3>Saved projects</h3>{data.saved.length ? <ul className="list-plain">{data.saved.map(p => (
        <li key={p.id} className="row between"><div><b className="small" style={{ fontWeight: 500 }}>{p.title}</b><div className="small muted">{fmtDate(p.created_at)}</div></div>
          <div className="row"><select defaultValue={p.status} style={{ width: 130 }} onChange={e => api.patch(`/api/pro/saved-projects/${p.id}`, { status: e.target.value }).then(() => toast("Updated", "success", 1500)).catch(handleError)}>
            {["saved", "in_progress", "completed"].map(s => <option key={s} value={s}>{s.replace("_", " ")}</option>)}</select>
            <button className="btn sm ghost" onClick={() => openModal({ title: p.title, wide: true, body: <ProjectCard p={p.data} i={0} /> })}>View</button></div></li>))}</ul>
        : <p className="small muted">No saved projects yet.</p>}</div>
      <div className="card"><h3>Previous reports</h3>{data.reports.length ? <ul className="list-plain">{data.reports.map(r => (
        <li key={r.id} className="row between"><div><b className="small" style={{ fontWeight: 500 }}>{KIND[r.kind] || r.kind}</b><div className="small muted">{r.target_company || ""} {r.target_role || ""} · {fmtDate(r.created_at)}</div></div>
          <button className="btn sm secondary" onClick={() => onOpenReport(r)}>Open</button></li>))}</ul>
        : <p className="small muted">No reports yet.</p>}</div>
    </div>
  );
}

export default function Pro() {
  const q = useQuery();
  const { user, isPro } = useSession();
  const [resumes, setResumes] = useState([]);
  const [meta, setMeta] = useState(null);
  const [f, setF] = useState({ resume: "", company: user?.target_company || "", role: user?.target_role || "", level: user?.experience_level || "", jd: "" });
  const [tab, setTab] = useState("projects");
  const [result, setResult] = useState(null); // { tab, data }
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (q.get("welcome")) toast("Pro is active. Pick a target company and role to begin", "success", 7000);
    api.get("/api/resumes").then(list => { setResumes(list); if (list.length) setF(x => ({ ...x, resume: x.resume || String(list[0].id) })); }).catch(handleError);
    api.get("/api/pro/meta").then(setMeta).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const set = k => e => setF(x => ({ ...x, [k]: e.target.value }));
  const careers = meta?.careers_pages?.[f.company.trim()];

  async function run() {
    if (!isPro) return upgradeModal({ message: "Personalised career reports are a Pro feature." });
    if (!f.resume) return toast("Upload a resume first.", "error");
    if (f.role.trim().length < 2) return toast("Enter a target role.", "error");
    setBusy(true); setResult(null);
    try {
      const data = await api.post(`/api/pro/${ENDPOINT[tab]}`, { resume_id: +f.resume, target_role: f.role.trim(),
        target_company: f.company.trim() || null, experience_level: f.level || null, job_description: f.jd.trim() || null });
      setResult({ tab, data });
    } catch (e) { handleError(e); }
    setBusy(false);
  }

  async function openReport(r) {
    const t = REPORT_TAB[r.kind];
    if (!t) return toast("This report type opens in the optimizer.", "info");
    try { const rep = await api.get(`/api/pro/reports/${r.id}`); setTab(t); setResult({ tab: t, data: rep }); } catch (e) { handleError(e); }
  }

  const view = result && result.tab === tab ? result.data : null;

  return (
    <>
      <PageHead title="Build my profile for my dream company" sub="Personalised to your resume, your target role and real job requirements." actions={<span className="badge pro">Pro</span>} />
      {!isPro && <Rise className="mb"><Alert type="info" icon="lock"><b style={{ fontWeight: 500 }}>The career assistant is part of Pro.</b> You can explore the form; generating reports needs an active Pro subscription. <TLink to="/pricing">See plans</TLink></Alert></Rise>}
      <Rise className="card" i={1}>
        <div className="grid g4">
          <div className="field"><label htmlFor="resume">Resume</label><select id="resume" value={f.resume} onChange={set("resume")}>{resumes.length ? resumes.map(r => <option key={r.id} value={r.id}>{r.title}</option>) : <option value="">No resumes yet</option>}</select></div>
          <div className="field"><label htmlFor="company">Target company</label><input id="company" type="text" list="companies" placeholder="e.g. Google" value={f.company} onChange={set("company")} />
            <datalist id="companies">{meta?.companies.map(c => <option key={c} value={c} />)}</datalist></div>
          <div className="field"><label htmlFor="role">Target role</label><input id="role" type="text" list="roles" placeholder="e.g. Machine Learning Engineer" value={f.role} onChange={set("role")} />
            <datalist id="roles">{meta?.roles.map(r => <option key={r} value={r} />)}</datalist></div>
          <div className="field"><label htmlFor="level">Experience level</label><select id="level" value={f.level} onChange={set("level")}><option value="">Auto-detect</option><option value="student">Student</option><option value="entry">Entry</option><option value="mid">Mid</option><option value="senior">Senior</option></select></div>
        </div>
        <details><summary className="small" style={{ cursor: "pointer", fontWeight: 500 }}>Add a job description from the official careers page (recommended: these become the actual requirements)</summary>
          <textarea rows={6} className="mt-s" placeholder="Paste a current posting for this role…" value={f.jd} onChange={set("jd")} />
          {careers && <div className="small muted">Official careers page: <a href={careers} target="_blank" rel="noopener noreferrer">{careers}</a></div>}</details>
      </Rise>
      <div className="mt"><Segmented id="pro" value={tab} onChange={setTab} options={TABS} /></div>
      {tab !== "saved" && <div className="row mb"><Button className="pro" busy={busy} busyText="Analysing your profile…" onClick={run}>Generate</Button><span className="small muted">{HINT[tab]}</span></div>}
      <AnimatePresence mode="wait">
        <motion.div key={tab + (view ? "-r" : "")} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }}>
          {tab === "saved" ? <Saved onOpenReport={openReport} />
            : busy ? <div className="card"><Loading text="Comparing your resume with real job requirements…" /></div>
              : view ? ({ projects: <Projects r={view} />, company: <Company r={view} resumeId={f.resume} />, gap: <Gap r={view} />, roadmap: <Roadmap r={view} /> })[tab] : null}
        </motion.div>
      </AnimatePresence>
    </>
  );
}
