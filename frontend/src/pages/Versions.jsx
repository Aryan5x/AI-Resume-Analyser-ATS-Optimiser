import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { EASE_OUT, EmptyState, Loading, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate, scoreClass } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { confirmDialog, handleError, openModal, toast } from "../lib/ui-store.jsx";

function Editor({ v, onSaved, onDeleted }) {
  const [doc, setDoc] = useState(() => structuredClone(v.content));
  const setSec = (si, fn) => setDoc(d => ({ ...d, sections: d.sections.map((s, i) => (i === si ? fn(structuredClone(s)) : s)) }));
  const lines = t => t.split("\n").map(x => x.trim()).filter(Boolean);

  const save = async () => {
    try { await api.put(`/api/optimizer/versions/${v.id}`, { content: doc }); toast("Saved", "success"); onSaved(); } catch (e) { handleError(e); }
  };
  const del = async () => {
    if (!await confirmDialog("Delete version?", "This version will be removed. Your original resume is not affected.", "Delete", true)) return;
    try { await api.del(`/api/optimizer/versions/${v.id}`); toast("Version deleted", "success"); onDeleted(); } catch (e) { handleError(e); }
  };

  return (
    <motion.div className="stack" key={v.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE_OUT }}>
      <div className="card"><div className="card-head"><div><h2>{v.name}</h2><div className="small muted">{[v.target_company, v.target_role].filter(Boolean).join(" · ") || "General"} · created {fmtDate(v.created_at)}</div></div>
        <div className="row">
          {["pdf", "docx"].map(fmt => <button key={fmt} className="btn sm secondary" onClick={() => api.download(`/api/optimizer/versions/${v.id}/download?format=${fmt}`, `${v.name}.${fmt}`).catch(handleError)}><Icon name="download" /> {fmt.toUpperCase()}</button>)}
          <TLink className="btn sm" to={`/analyze?resume=${v.resume_id}&version=${v.id}`}>Analyze</TLink>
          <button className="btn sm ghost" onClick={del} aria-label="Delete version"><Icon name="trash" /></button></div></div>
        {v.analyses.length ? <><div className="small muted mb-s">Analyses of this version</div>
          <div className="chips">{v.analyses.map(a => <TLink key={a.id} className={`chip ${a.ats_score >= 65 ? "match" : a.ats_score >= 50 ? "partial" : "miss"}`} to={`/analysis/${a.id}`}>{a.job_title || "Job"} · {Math.round(a.ats_score)}</TLink>)}</div></>
          : <p className="small muted">Not analyzed yet.</p>}
      </div>
      <div className="card"><div className="card-head"><h3>Edit content</h3><button className="btn sm" onClick={save}>Save changes</button></div>
        <div className="grid g2 mb-s">
          <div className="field"><label>Name</label><input type="text" value={doc.name || ""} onChange={e => setDoc(d => ({ ...d, name: e.target.value }))} /></div>
          <div className="field"><label>Headline</label><input type="text" value={doc.headline || ""} onChange={e => setDoc(d => ({ ...d, headline: e.target.value }))} /></div>
        </div>
        {doc.sections.map((s, si) => (
          <div className="card flat mb-s" key={si}><b style={{ fontWeight: 500 }}>{s.heading}</b>
            {s.text !== undefined && <textarea rows={3} className="mt-s small" value={s.text} onChange={e => setSec(si, x => ({ ...x, text: e.target.value }))} />}
            {(s.items || []).map((it, ii) => (
              <div className="mt-s" key={ii}>
                <input type="text" className="small" value={it.title} onChange={e => setSec(si, x => { x.items[ii].title = e.target.value; return x; })} />
                <textarea rows={Math.max(2, it.bullets.length + 1)} className="small mt-s" defaultValue={it.bullets.join("\n")} onBlur={e => setSec(si, x => { x.items[ii].bullets = lines(e.target.value); return x; })} />
              </div>))}
            {(s.skills || []).map((c, ci) => (
              <div className="mt-s" key={ci}><span className="small muted">{c.category}</span>
                <input type="text" className="small" defaultValue={c.skills.join(", ")} onBlur={e => setSec(si, x => { x.skills[ci].skills = e.target.value.split(",").map(y => y.trim()).filter(Boolean); return x; })} /></div>))}
            {s.bullets && <textarea rows={3} className="small mt-s" defaultValue={s.bullets.join("\n")} onBlur={e => setSec(si, x => ({ ...x, bullets: lines(e.target.value) }))} />}
          </div>))}
      </div>
    </motion.div>
  );
}

export default function Versions() {
  const q = useQuery();
  const [versions, setVersions] = useState(null);
  const [cap, setCap] = useState("");
  const [openId, setOpenId] = useState(q.get("id") ? +q.get("id") : null);
  const [detail, setDetail] = useState(null);

  const load = async () => {
    try {
      const vs = await api.get("/api/optimizer/versions");
      setVersions(vs);
      api.get("/api/subscriptions/current").then(s => { const v = s.entitlements.resume_versions.value; setCap(v == null ? "Unlimited (Pro)" : `${vs.length} of ${v} on Free`); }).catch(() => {});
    } catch (e) { handleError(e); setVersions([]); }
  };
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!openId) { setDetail(null); return; }
    setDetail("loading");
    api.get(`/api/optimizer/versions/${openId}`).then(setDetail).catch(e => { handleError(e); setDetail(null); });
  }, [openId]);

  async function newVersion() {
    const resumes = await api.get("/api/resumes").catch(handleError);
    if (!resumes?.length) return toast("Upload a resume first.", "error");
    const r = { current: null }, n = { current: null }, c = { current: null }, ro = { current: null };
    openModal({
      title: "New version",
      body: <>
        <div className="field"><label>Based on resume</label><select ref={r}>{resumes.map(x => <option key={x.id} value={x.id}>{x.title}</option>)}</select></div>
        <div className="field"><label>Version name</label><input ref={n} type="text" placeholder="e.g. Microsoft, Software Engineer" autoFocus /></div>
        <div className="grid g2"><div className="field"><label>Company</label><input ref={c} type="text" /></div><div className="field"><label>Role</label><input ref={ro} type="text" /></div></div>
      </>,
      actions: [{ label: "Cancel", cls: "secondary" }, { label: "Create", busyText: "Creating…", onClick: async close => {
        if (!n.current.value.trim()) { toast("Name the version.", "error"); return false; }
        try {
          const v = await api.post("/api/optimizer/save-version", { resume_id: +r.current.value, name: n.current.value.trim(),
            target_company: c.current.value.trim() || null, target_role: ro.current.value.trim() || null, source: "manual" });
          close(); toast("Version created", "success"); await load(); setOpenId(v.id);
        } catch (e) { handleError(e); }
        return false;
      } }],
    });
  }

  function compare() {
    if (!versions || versions.length < 2) return toast("You need at least two versions to compare.", "info");
    openModal({ title: "Compare versions", wide: true, body: <Compare versions={versions} />, actions: [{ label: "Close", cls: "secondary" }] });
  }

  return (
    <>
      <PageHead title="Resume versions" sub="Tailored copies for different companies and roles. Your original upload is never modified."
        actions={<><button className="btn secondary" onClick={compare}>Compare two versions</button><button className="btn" onClick={newVersion}>New version</button></>} />
      <div className="grid g-1-2">
        <Rise className="card" i={1}><div className="card-head"><h3>All versions</h3><span className="small muted">{cap}</span></div>
          {versions === null ? <Loading /> : versions.length ? (
            <ul className="list-plain">{versions.map(v => (
              <li key={v.id} className={`row between pick ${openId === v.id ? "picked" : ""}`} onClick={() => setOpenId(v.id)}>
                {openId === v.id && <motion.span layoutId="version-pick" className="pick-bg" transition={{ type: "spring", bounce: 0.15, duration: 0.4 }} />}
                <div><b style={{ fontWeight: 500 }}>{v.name}</b><div className="small muted">{[v.target_company, v.target_role].filter(Boolean).join(" · ") || "General"} · {fmtDate(v.updated_at)}</div></div>
                {v.last_ats_score != null ? <span className={`badge ${scoreClass(v.last_ats_score)}`}>{Math.round(v.last_ats_score)}</span> : <span className="badge">{v.source}</span>}
              </li>))}</ul>
          ) : <EmptyState title="No versions yet" text="Create one from a resume, or save edits from the optimizer." />}
        </Rise>
        <div>
          <AnimatePresence mode="wait">
            {detail === "loading" ? <motion.div key="l" className="card" exit={{ opacity: 0 }}><Loading /></motion.div>
              : detail ? <Editor key={detail.id} v={detail} onSaved={load} onDeleted={() => { setOpenId(null); load(); }} />
                : <motion.div key="e" className="card" exit={{ opacity: 0 }}><EmptyState title="Select a version" text="Open a version to edit it, analyze it against a job, or download it as PDF or DOCX." /></motion.div>}
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}

function Compare({ versions }) {
  const a = useRef(null), b = useRef(null), jd = useRef(null);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try { setRes(await api.post("/api/optimizer/versions/compare", { version_a: +a.current.value, version_b: +b.current.value, job_description: jd.current.value.trim() || null })); }
    catch (e) { handleError(e); }
    setBusy(false);
  };
  return (
    <>
      <div className="grid g2">
        <div className="field"><label>Version A</label><select ref={a} defaultValue={versions[0].id}>{versions.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div>
        <div className="field"><label>Version B</label><select ref={b} defaultValue={versions[1].id}>{versions.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div>
      </div>
      <div className="field"><label>Job description (optional, scores both against it)</label><textarea ref={jd} rows={4} /></div>
      <button className="btn" disabled={busy} onClick={run}>{busy ? <><span className="spinner" />Comparing…</> : "Compare"}</button>
      {res && <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
        <div className="grid g2 mt">
          {[["a", res.skills_only_in_a], ["b", res.skills_only_in_b]].map(([k, only]) => (
            <div key={k} className="card flat"><b style={{ fontWeight: 500 }}>{res[k].name}</b><div className="small muted">{res[k].words} words {res[k].ats_for_job != null ? `· ATS ${res[k].ats_for_job}` : ""}</div>
              <div className="small mt-s">Only here: {only.join(", ") || "—"}</div></div>))}
        </div>
        <p className="small muted mt">Text similarity {Math.round(res.similarity * 100)}%. Lines removed from A / added in B:</p>
        <div className="small" style={{ maxHeight: 300, overflow: "auto" }}>{res.diff.length ? res.diff.map((d, i) => <span key={i} className={d.type === "added" ? "diff-add" : "diff-del"}>{d.line || " "}</span>) : "No differences."}</div>
      </motion.div>}
    </>
  );
}
