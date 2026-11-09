import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Alert, EASE_OUT, EmptyState, Loading, PageHead, Rise } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { confirmDialog, handleError, toast } from "../lib/ui-store.jsx";

export default function Resumes() {
  const q = useQuery();
  const [rows, setRows] = useState(null);
  const [title, setTitle] = useState("");
  const [drag, setDrag] = useState(false);
  const [state, setState] = useState(null); // { busy, file } | { ok, r } | { error, code, message }
  const input = useRef(null);

  const load = () => api.get("/api/resumes").then(setRows).catch(e => { handleError(e); setRows([]); });
  useEffect(() => { load(); }, []);

  async function upload(file) {
    if (!file) return;
    const ext = file.name.toLowerCase().split(".").pop();
    if (!["pdf", "docx"].includes(ext)) return toast("Please choose a PDF or DOCX file.", "error");
    if (file.size > 5 * 1024 * 1024) return toast("The file is larger than 5 MB.", "error");
    const fd = new FormData();
    fd.append("file", file);
    if (title.trim()) fd.append("title", title.trim());
    setState({ busy: true, file: file.name });
    try {
      const r = await api.upload("/api/resumes/upload", fd);
      setState({ ok: true, r });
      setTitle("");
      load();
    } catch (e) {
      setState({ error: true, code: e.detail?.code, message: e.message });
    }
  }

  async function del(r) {
    if (!await confirmDialog("Delete resume?", "This deletes the file, its parsed data, versions and analyses. This cannot be undone.", "Delete", true)) return;
    try { await api.del(`/api/resumes/${r.id}`); toast("Resume deleted", "success"); setRows(rs => rs.filter(x => x.id !== r.id)); } catch (e) { handleError(e); }
  }

  return (
    <>
      <PageHead title="Resumes" sub="Upload a PDF or DOCX resume. We extract its structure and skills so you can review and correct them." />
      {q.get("welcome") && <Rise className="mb"><Alert type="info">Start by uploading your resume. Parsing takes a few seconds.</Alert></Rise>}
      <div className="grid g-1-2">
        <Rise className="card" i={1}>
          <h3>Upload a resume</h3>
          <motion.div className={`dropzone mt-s ${drag ? "drag" : ""}`} tabIndex={0} role="button" aria-label="Choose a resume file"
            animate={{ scale: drag ? 1.015 : 1 }} transition={{ type: "spring", bounce: 0.3, duration: 0.35 }}
            onClick={() => input.current.click()} onKeyDown={e => { if (e.key === "Enter" || e.key === " ") input.current.click(); }}
            onDragEnter={e => { e.preventDefault(); setDrag(true); }} onDragOver={e => { e.preventDefault(); setDrag(true); }}
            onDragLeave={e => { e.preventDefault(); setDrag(false); }} onDrop={e => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files[0]); }}>
            <motion.div className="drop-icon" animate={{ y: drag ? -4 : 0 }}><Icon name="upload" /></motion.div>
            <div className="big">{drag ? "Drop it" : "Drop your resume here"}</div>
            <div className="small muted mt-s">or click to browse · PDF or DOCX · up to 5 MB</div>
            <input ref={input} type="file" accept=".pdf,.docx" className="hide" onChange={e => { upload(e.target.files[0]); e.target.value = ""; }} />
          </motion.div>
          <div className="field mt"><label htmlFor="title">Name this resume (optional)</label>
            <input id="title" type="text" maxLength={200} placeholder="e.g. Main resume, ML-focused" value={title} onChange={e => setTitle(e.target.value)} /></div>
          <AnimatePresence mode="wait">
            {state && (
              <motion.div key={state.busy ? "busy" : state.ok ? `ok-${state.r.id}` : "err"} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.3, ease: EASE_OUT }}>
                {state.busy && <Loading text={`Parsing ${state.file}: extracting text, sections, skills and domain…`} />}
                {state.ok && <Alert type="success"><b style={{ fontWeight: 500 }}>{state.r.title}</b> parsed: {state.r.parsed.skills.length} skills,
                  {" "}{state.r.parsed.experience.length} experience entries, {state.r.parsed.projects.length} projects.
                  {state.r.parse_warnings.length > 0 && <div className="small mt-s">{state.r.parse_warnings.map((w, i) => <div key={i}>{w}</div>)}</div>}
                  <div className="row mt-s"><TLink className="btn sm" to={`/resumes/${state.r.id}`}>Review extracted data</TLink><TLink className="btn sm secondary" to={`/analyze?resume=${state.r.id}`}>Analyze against a job</TLink></div></Alert>}
                {state.error && <Alert type={state.code === "ocr_required" ? "warning" : "danger"}><b style={{ fontWeight: 500 }}>{state.code === "ocr_required" ? "OCR required" : "Upload failed"}</b><div>{state.message}</div></Alert>}
              </motion.div>
            )}
          </AnimatePresence>
          <div className="disclaimer mt">Scanned image-only PDFs can't be read without OCR; we'll tell you if that's the case. Files are stored privately in your account and deleted when you delete the resume or your account.</div>
        </Rise>
        <Rise className="card" i={2}><div className="card-head"><h3>Your resumes</h3></div>
          {rows === null ? <Loading /> : !rows.length ? <EmptyState title="No resumes yet" text="Upload your first resume to get started." /> : (
            <div className="table-wrap"><table><thead><tr><th>Resume</th><th>Detected domain</th><th>Uploaded</th><th /></tr></thead>
              <tbody><AnimatePresence initial={false}>{rows.map(r => (
                <motion.tr key={r.id} layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, x: 16 }} transition={{ duration: 0.25 }}>
                  <td><TLink to={`/resumes/${r.id}`}><b style={{ fontWeight: 500 }}>{r.title}</b></TLink>
                    <div className="small muted">{r.original_filename} · {(r.file_size / 1024).toFixed(0)} KB {r.user_corrected && <span className="badge primary">edited</span>}</div></td>
                  <td>{r.detected_category ? <>{r.detected_category} <span className="small muted">{Math.round(100 * r.category_confidence)}%</span></> : "—"}</td>
                  <td className="small">{fmtDate(r.created_at)}</td>
                  <td><div className="row" style={{ justifyContent: "flex-end" }}><TLink className="btn sm secondary" to={`/analyze?resume=${r.id}`}>Analyze</TLink>
                    <button className="btn sm ghost" onClick={() => del(r)} aria-label="Delete"><Icon name="trash" /></button></div></td>
                </motion.tr>))}</AnimatePresence></tbody></table></div>
          )}
        </Rise>
      </div>
    </>
  );
}
