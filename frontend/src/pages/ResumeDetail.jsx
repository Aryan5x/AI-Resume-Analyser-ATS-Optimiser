import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Alert, Bar, Button, Loading, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { handleError, toast } from "../lib/ui-store.jsx";

function Entries({ list, kind, onChange }) {
  if (!list.length) return <p className="muted small">None detected.</p>;
  const set = (i, k, v) => onChange(list.map((e, j) => (j === i ? { ...e, [k]: v } : e)));
  return list.map((e, i) => (
    <div className="card flat mb-s" key={i}>
      <div className="grid g2">
        <div className="field"><label>{kind === "projects" ? "Project" : "Title"}</label><input type="text" value={e.title || ""} onChange={ev => set(i, "title", ev.target.value)} /></div>
        <div className="field"><label>{kind === "projects" ? "Tech / subtitle" : "Organization"}</label><input type="text" value={e.organization || ""} onChange={ev => set(i, "organization", ev.target.value)} /></div>
      </div>
      <div className="grid g2">
        <div className="field"><label>Start</label><input type="text" value={e.start || ""} onChange={ev => set(i, "start", ev.target.value)} /></div>
        <div className="field"><label>End</label><input type="text" value={e.end || ""} onChange={ev => set(i, "end", ev.target.value)} /></div>
      </div>
      <div className="field"><label>Bullets (one per line)</label>
        <textarea rows={4} value={e.bulletsText ?? (e.bullets || []).join("\n")} onChange={ev => set(i, "bulletsText", ev.target.value)} /></div>
    </div>
  ));
}

export default function ResumeDetail() {
  const { id } = useParams();
  const [r, setR] = useState(null);
  const [f, setF] = useState(null);
  const [skills, setSkills] = useState([]);
  const [newSkill, setNewSkill] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get(`/api/resumes/${id}`).then(res => {
      const p = res.parsed;
      setR(res);
      setSkills(p.skills.map(s => s.name));
      setF({ name: p.name || "", headline: p.headline || "", email: p.email || "", phone: p.phone || "", location: p.location || "",
        links: Object.values(p.links || {}).join(", "), summary: p.summary || "", experience: p.experience, projects: p.projects });
    }).catch(handleError);
  }, [id]);

  if (!r || !f) return <Loading text="Loading resume…" />;
  const p = r.parsed;
  const set = k => e => setF(x => ({ ...x, [k]: e.target.value }));
  const add = () => { const v = newSkill.trim(); if (v && !skills.includes(v)) setSkills(s => [...s, v]); setNewSkill(""); };
  const clean = list => list.map(e => ({ ...e, start: (e.start || "").trim() || null, end: (e.end || "").trim() || null, title: (e.title || "").trim(), organization: (e.organization || "").trim(),
    bullets: (e.bulletsText ?? (e.bullets || []).join("\n")).split("\n").map(s => s.trim()).filter(Boolean), bulletsText: undefined }));

  async function save() {
    setBusy(true);
    const links = {};
    f.links.split(",").map(s => s.trim()).filter(Boolean).forEach((l, i) => {
      links[/linkedin/i.test(l) ? "linkedin" : /github/i.test(l) ? "github" : i ? `link${i}` : "portfolio"] = l;
    });
    try {
      await api.put(`/api/resumes/${r.id}`, { name: f.name, headline: f.headline, email: f.email, phone: f.phone, location: f.location, summary: f.summary,
        links, skills, experience: clean(f.experience), projects: clean(f.projects) });
      toast("Corrections saved. Future analyses use your edited skills.", "success");
    } catch (e) { handleError(e); }
    setBusy(false);
  }

  return (
    <>
      <PageHead title={r.title} sub={<>{r.original_filename} · uploaded {fmtDate(r.created_at)} {r.user_corrected && <span className="badge primary">edited by you</span>}</>}
        actions={<><button className="btn secondary" onClick={() => api.download(`/api/resumes/${r.id}/file`, r.original_filename).catch(handleError)}><Icon name="download" /> Original file</button>
          <TLink className="btn" to={`/analyze?resume=${r.id}`}>Analyze against a job</TLink></>} />
      {r.parse_warnings.length > 0 && <div className="mb"><Alert type="warning">{r.parse_warnings.map((w, i) => <div key={i}>{w}</div>)}</Alert></div>}
      <div className="grid g-2-1">
        <div className="stack">
          <Rise className="card" i={1}><div className="card-head"><h3>Contact and summary</h3><span className="small muted">Correct anything we got wrong</span></div>
            <div className="grid g2">
              {[["name", "Name"], ["headline", "Headline"], ["email", "E-mail"], ["phone", "Phone"], ["location", "Location"], ["links", "Links"]].map(([k, l]) => (
                <div className="field" key={k}><label>{l}</label><input type="text" value={f[k]} onChange={set(k)} /></div>))}
            </div>
            <div className="field"><label>Professional summary</label><textarea rows={3} value={f.summary} onChange={set("summary")} /></div>
          </Rise>
          <Rise className="card" i={2}><div className="card-head"><h3>Skills <span className="badge">{skills.length}</span></h3></div>
            <div className="chips"><AnimatePresence initial={false}>
              {skills.length ? skills.map(s => (
                <motion.span layout key={s} className="chip neutral" initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.85 }} transition={{ duration: 0.18 }}>
                  {s}<button onClick={() => setSkills(x => x.filter(y => y !== s))} aria-label={`Remove ${s}`}>×</button></motion.span>
              )) : <span className="muted small">No skills.</span>}
            </AnimatePresence></div>
            <div className="row mt-s"><input type="text" placeholder="Add a skill you have (e.g. Docker)" style={{ maxWidth: 320 }} value={newSkill}
              onChange={e => setNewSkill(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); add(); } }} />
              <button className="btn secondary sm" onClick={add}><Icon name="plus" /> Add</button></div>
            <p className="hint">Only list skills you genuinely have. Recognised names are normalised to our taxonomy (e.g. "reactjs" → React).</p>
          </Rise>
          <Rise className="card" i={3}><div className="card-head"><h3>Experience</h3></div><Entries list={f.experience} kind="experience" onChange={v => setF(x => ({ ...x, experience: v }))} /></Rise>
          <Rise className="card" i={4}><div className="card-head"><h3>Projects</h3></div><Entries list={f.projects} kind="projects" onChange={v => setF(x => ({ ...x, projects: v }))} /></Rise>
          <div className="row" style={{ justifyContent: "flex-end" }}><Button className="lg" busy={busy} busyText="Saving…" onClick={save}>Save corrections</Button></div>
        </div>
        <div className="stack">
          <Rise className="card" i={2}><h3>Detected job domain</h3>
            {p.domain ? <>
              <p className="mb-s"><b style={{ fontWeight: 500 }}>{p.domain.label}</b> <span className="badge primary">{p.domain.group}</span></p>
              {p.domain.top.map(t => <div key={t.label} className="meter-row" style={{ gridTemplateColumns: "1fr 90px 44px" }}><span className="small">{t.label}</span><Bar value={t.probability * 100} /><span className="val small">{Math.round(t.probability * 100)}%</span></div>)}
              <p className="hint">Predicted by the {p.domain.model} classifier trained on {p.domain.trained_on}. Projects in other domains (e.g. an agriculture app) can pull the top guess away from your field; check the top 3. This doesn't affect your ATS score.</p>
            </> : <p className="muted">Classifier unavailable.</p>}</Rise>
          <Rise className="card" i={3}><h3>Education</h3>
            {p.education.length ? <ul className="list-plain">{p.education.map((e, i) => <li key={i}><b style={{ fontWeight: 500 }}>{e.institution || e.degree}</b><div className="small muted">{e.degree || ""} {e.end ? `· ${e.end}` : ""} {e.gpa ? `· ${e.gpa}` : ""}</div></li>)}</ul>
              : <p className="muted small">None detected.</p>}</Rise>
          <Rise className="card" i={4}><h3>Overview</h3><dl className="kv">
            <dt>Sections</dt><dd>{p.sections_found.join(", ") || "none detected"}</dd>
            <dt>Experience</dt><dd>{p.total_experience_months ? `${(p.total_experience_months / 12).toFixed(1)} years (dated roles)` : "No dated roles"}</dd>
            <dt>Highest degree</dt><dd>{(p.highest_degree || "—").replace("_", " ")}</dd>
            <dt>Words</dt><dd>{p.word_count}</dd><dt>Bullets</dt><dd>{p.bullets.length}</dd></dl></Rise>
          {p.achievements.length > 0 && <Rise className="card" i={5}><h3>Achievements</h3><ul>{p.achievements.map((a, i) => <li key={i} className="small">{a}</li>)}</ul></Rise>}
        </div>
      </div>
    </>
  );
}
