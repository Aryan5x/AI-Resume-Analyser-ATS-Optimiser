import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { useGo } from "../components/Curtains.jsx";
import ParticleOrb, { OrbSheet } from "../components/ParticleOrb.jsx";
import { EASE_OUT, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { words } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { handleError, toast } from "../lib/ui-store.jsx";

// what the backend actually does, in order (shown while the request runs; not a progress bar)
const STEPS = [
  "Parsing the job description into required and preferred skills",
  "Matching your resume against the 430-skill taxonomy",
  "Comparing meaning with the semantic model",
  "Checking keywords, experience and structure",
  "Weighing it all into an explainable score",
];

function Analyzing() {
  const [i, setI] = useState(0);
  useEffect(() => { const t = setInterval(() => setI(x => Math.min(STEPS.length - 1, x + 1)), 1300); return () => clearInterval(t); }, []);
  return (
    <motion.div className="analyzing" key="analyzing" initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.35, ease: EASE_OUT }}>
      <ParticleOrb size={300} mode="analyzing"><OrbSheet /></ParticleOrb>
      <div className="analyzing-steps" aria-live="polite">
        <AnimatePresence mode="wait">
          <motion.p key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.3 }}>{STEPS[i]}</motion.p>
        </AnimatePresence>
        <div className="step-dots">{STEPS.map((_, j) => <span key={j} className={j <= i ? "on" : ""} />)}</div>
        <p className="small muted">The first analysis after a restart also loads the models, so it takes a little longer.</p>
      </div>
    </motion.div>
  );
}

export default function Analyze() {
  const q = useQuery();
  const go = useGo();
  const [resumes, setResumes] = useState(null);
  const [versions, setVersions] = useState([]);
  const [f, setF] = useState({ resume: q.get("resume") || "", version: q.get("version") || "", jobTitle: "", company: "", jd: "" });
  const [quota, setQuota] = useState("");
  const [running, setRunning] = useState(false);

  useEffect(() => {
    api.get("/api/resumes").then(list => {
      setResumes(list);
      if (!list.length) { toast("Upload a resume first.", "info"); setTimeout(() => go("/resumes"), 1200); return; }
      setF(x => ({ ...x, resume: x.resume && list.some(r => String(r.id) === x.resume) ? x.resume : String(list[0].id) }));
    }).catch(handleError);
    const prefill = sessionStorage.getItem("resumeiq.jd");
    if (prefill) { setF(x => ({ ...x, jd: prefill })); sessionStorage.removeItem("resumeiq.jd"); }
    api.get("/api/subscriptions/current").then(sub => {
      const qq = sub.entitlements.analyses_per_month;
      setQuota(qq.value == null ? "Unlimited analyses (Pro)" : `${qq.used_this_month} of ${qq.value} free analyses used this month`);
    }).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!f.resume) return;
    api.get(`/api/optimizer/versions?resume_id=${f.resume}`).then(setVersions).catch(() => setVersions([]));
  }, [f.resume]);

  const set = k => e => setF(x => ({ ...x, [k]: e.target.value }));

  async function submit(e) {
    e.preventDefault();
    const jd = f.jd.trim();
    if (words(jd) < 15) return toast("Paste a fuller job description (at least ~15 words).", "error");
    setRunning(true);
    try {
      const apiPromise = api.post("/api/analysis/analyze", {
        resume_id: +f.resume, version_id: f.version ? +f.version : null, job_description: jd,
        job_title: f.jobTitle.trim() || null, company: f.company.trim() || null });

      // Step 0: 0ms, Step 1: 1300ms, Step 2 (3rd step): arrives at 2600ms.
      // When the 3rd step arrives, add a delay so the user can see the rotating globe before navigating:
      const minDelay = new Promise(resolve => setTimeout(resolve, 4800));

      const [res] = await Promise.all([apiPromise, minDelay]);
      await go(`/analysis/${res.id}`, { label: "Your analysis" });
    } catch (err) { handleError(err); setRunning(false); }
  }

  return (
    <>
      <PageHead title="New analysis" sub="Compare a resume (or a saved version) with a job description." />
      <div className="grid g-2-1">
        <Rise className="card analyze-card" i={1}>
          <AnimatePresence mode="wait" initial={false}>
            {running ? <Analyzing /> : (
              <motion.form key="form" onSubmit={submit} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, scale: 0.98 }} transition={{ duration: 0.25 }}>
                <div className="grid g2">
                  <div className="field"><label htmlFor="resume">Resume</label>
                    <select id="resume" required value={f.resume} onChange={e => setF(x => ({ ...x, resume: e.target.value, version: "" }))}>
                      {resumes?.length ? resumes.map(r => <option key={r.id} value={r.id}>{r.title}</option>) : <option value="">No resumes yet: upload one first</option>}
                    </select></div>
                  <div className="field"><label htmlFor="version">Version (optional)</label>
                    <select id="version" value={f.version} onChange={set("version")}><option value="">Original upload</option>{versions.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div>
                  <div className="field"><label htmlFor="jobTitle">Job title (optional)</label><input id="jobTitle" type="text" maxLength={200} placeholder="Detected automatically if empty" value={f.jobTitle} onChange={set("jobTitle")} /></div>
                  <div className="field"><label htmlFor="company">Company (optional)</label><input id="company" type="text" maxLength={120} value={f.company} onChange={set("company")} /></div>
                </div>
                <div className="field"><label htmlFor="jd">Job description</label>
                  <textarea id="jd" rows={14} placeholder="Paste the full job description, including requirements and responsibilities…" required value={f.jd} onChange={set("jd")} />
                  <div className="hint">{words(f.jd)} words</div></div>
                <div className="row between"><span className="small muted">{quota}</span><button className="btn lg" type="submit">Analyze resume</button></div>
              </motion.form>
            )}
          </AnimatePresence>
        </Rise>
        <div className="stack">
          <Rise className="card" i={2}><h3>What happens</h3>
            <ol className="small text-2" style={{ paddingLeft: 18, margin: 0 }}>
              <li>The job description is parsed into required and preferred skills, years, education and responsibilities.</li>
              <li>Your resume is compared with it using the selected semantic model, skill coverage, keyword TF-IDF, experience and structure checks.</li>
              <li>You get an estimated, explainable ATS score with prioritised suggestions.</li>
            </ol></Rise>
          <Rise className="disclaimer" i={3}>The score is an estimate produced by this application's own models. It is not the score from any employer's proprietary ATS.</Rise>
        </div>
      </div>
    </>
  );
}
