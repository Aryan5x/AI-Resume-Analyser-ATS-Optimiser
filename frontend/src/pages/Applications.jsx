import { AnimatePresence, LayoutGroup, motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { EmptyState, Loading, PageHead, Segmented, Tile } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { cap, fmtDate, fmtDateTime } from "../lib/format.js";
import { useQuery } from "../lib/hooks.js";
import { confirmDialog, handleError, openModal, toast } from "../lib/ui-store.jsx";

const STAGES = ["saved", "applied", "assessment", "interview", "offer", "rejected"];
const BADGE = { saved: "", applied: "primary", assessment: "primary", interview: "warning", offer: "success", rejected: "danger" };

function AppForm({ a, versions, refs }) {
  return (
    <>
      <div className="grid g2">
        <div className="field"><label>Company *</label><input ref={refs.company} type="text" defaultValue={a.company || ""} autoFocus /></div>
        <div className="field"><label>Job title *</label><input ref={refs.title} type="text" defaultValue={a.job_title || ""} /></div>
        <div className="field"><label>Status</label><select ref={refs.status} defaultValue={a.status || "saved"}>{STAGES.map(s => <option key={s} value={s}>{cap(s)}</option>)}</select></div>
        <div className="field"><label>Application date</label><input ref={refs.date} type="date" defaultValue={a.application_date || ""} /></div>
        <div className="field"><label>Location</label><input ref={refs.loc} type="text" defaultValue={a.location || ""} /></div>
        <div className="field"><label>Job URL</label><input ref={refs.url} type="url" defaultValue={a.job_url || ""} /></div>
      </div>
      <div className="field"><label>Resume version used</label><select ref={refs.version} defaultValue={a.resume_version_id || ""}><option value="">—</option>{versions.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}</select></div>
      <div className="field"><label>Notes</label><textarea ref={refs.notes} rows={3} defaultValue={a.notes_summary || ""} /></div>
    </>
  );
}

function Detail({ id, onChanged, onEdit, close }) {
  const [a, setA] = useState(null);
  const note = useRef(null), when = useRef(null), round = useRef(null), mode = useRef(null);
  const load = () => api.get(`/api/applications/${id}`).then(setA).catch(handleError);
  useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!a) return <Loading />;
  const act = async fn => { try { await fn(); await load(); onChanged(); } catch (e) { handleError(e); } };
  return (
    <>
      <div className="row mb"><span className={`badge ${BADGE[a.status]}`}>{cap(a.status)}</span>
        {a.job_url && <a className="small" href={a.job_url} target="_blank" rel="noopener noreferrer">Job posting ↗</a>}
        {a.analysis_id && <TLink className="small" to={`/analysis/${a.analysis_id}`} onClick={close}>View analysis</TLink>}
        <span className="small muted">Resume: {a.resume_version_name || "—"}</span></div>
      {a.notes_summary && <p className="text-2">{a.notes_summary}</p>}
      <div className="grid g2">
        <div><h4>Interviews</h4>
          {a.interviews.length ? <ul className="list-plain">{a.interviews.map(i => (
            <li key={i.id} className="row between"><div><b className="small" style={{ fontWeight: 500 }}>{i.round_name}</b><div className="small muted">{fmtDateTime(i.scheduled_at)} {i.mode ? `· ${i.mode}` : ""}</div>{i.notes && <div className="small">{i.notes}</div>}</div>
              <button className="btn sm ghost" onClick={() => act(() => api.del(`/api/applications/${a.id}/interviews/${i.id}`))} aria-label="Delete interview"><Icon name="trash" /></button></li>))}</ul>
            : <p className="small muted">None scheduled.</p>}
          <div className="card flat mt-s"><div className="grid g2"><input type="datetime-local" ref={when} /><input type="text" ref={round} placeholder="Round (e.g. Technical 1)" /></div>
            <div className="grid g2 mt-s"><input type="text" ref={mode} placeholder="Mode (video, onsite…)" />
              <button className="btn sm" onClick={() => {
                if (!when.current.value) return toast("Pick a date and time.", "error");
                act(() => api.post(`/api/applications/${a.id}/interviews`, { scheduled_at: new Date(when.current.value).toISOString(), round_name: round.current.value.trim() || "Interview", mode: mode.current.value.trim() || null }));
              }}>Add interview</button></div></div></div>
        <div><h4>Notes</h4>
          <div className="row"><input type="text" ref={note} placeholder="Add a note…" style={{ flex: 1 }} />
            <button className="btn sm" onClick={() => { const t = note.current.value.trim(); if (!t) return; act(async () => { await api.post(`/api/applications/${a.id}/notes`, { content: t }); note.current.value = ""; }); }}>Add</button></div>
          <ul className="list-plain">{a.notes.map(n => (
            <li key={n.id} className="row between"><div><div className="small">{n.content}</div><div className="small muted">{fmtDateTime(n.created_at)}</div></div>
              <button className="btn sm ghost" onClick={() => act(() => api.del(`/api/applications/${a.id}/notes/${n.id}`))} aria-label="Delete note"><Icon name="trash" /></button></li>))}</ul>
          <h4 className="mt">Status history</h4>
          <ul className="small text-2">{a.status_history.length ? a.status_history.map((h, i) => <li key={i}>{h.old ? `${cap(h.old)} → ` : ""}<b style={{ fontWeight: 500 }}>{cap(h.new)}</b> · {fmtDateTime(h.at)}</li>) : <li>No changes yet</li>}</ul>
        </div>
      </div>
      <div className="row mt" style={{ justifyContent: "flex-end" }}>
        <button className="btn danger" onClick={async () => {
          if (!await confirmDialog("Delete application?", "Its notes and interviews will be deleted too.", "Delete", true)) return;
          try { await api.del(`/api/applications/${a.id}`); close(); toast("Deleted", "success"); onChanged(); } catch (e) { handleError(e); }
        }}>Delete</button>
        <button className="btn secondary" onClick={() => { close(); onEdit(a); }}>Edit</button>
      </div>
    </>
  );
}

export default function Applications() {
  const q = useQuery();
  const [apps, setApps] = useState(null);
  const [versions, setVersions] = useState([]);
  const [view, setView] = useState("board");
  const [over, setOver] = useState(null);
  const opened = useRef(false);

  const load = async () => {
    try {
      const [a, v] = await Promise.all([api.get("/api/applications"), api.get("/api/optimizer/versions")]);
      setApps(a); setVersions(v);
      return v;
    } catch (e) { handleError(e); setApps([]); return []; }
  };

  function editDialog(a = null, extra = {}, vs = versions) {
    const refs = Object.fromEntries(["company", "title", "status", "date", "loc", "url", "version", "notes"].map(k => [k, { current: null }]));
    openModal({
      title: a ? "Edit application" : "Add application",
      body: <AppForm a={a || extra} versions={vs} refs={refs} />,
      actions: [{ label: "Cancel", cls: "secondary" }, { label: a ? "Save" : "Add", busyText: "Saving…", onClick: async close => {
        const body = { company: refs.company.current.value.trim(), job_title: refs.title.current.value.trim(), status: refs.status.current.value,
          application_date: refs.date.current.value || null, location: refs.loc.current.value.trim() || null, job_url: refs.url.current.value.trim() || null,
          resume_version_id: refs.version.current.value ? +refs.version.current.value : null, notes_summary: refs.notes.current.value.trim() || null };
        if (!body.company || !body.job_title) { toast("Company and job title are required.", "error"); return false; }
        try {
          if (a) await api.put(`/api/applications/${a.id}`, body);
          else await api.post("/api/applications", { ...body, analysis_id: extra.analysis_id || null });
          close(); toast("Saved", "success"); load();
        } catch (e) { handleError(e); }
        return false;
      } }],
    });
  }

  function openDetail(id) {
    const app = apps.find(x => x.id === id);
    const m = openModal({ title: `${app.company} · ${app.job_title}`, wide: true,
      body: <Detail id={id} onChanged={load} onEdit={a => editDialog(a)} close={() => m.close()} /> });
  }

  useEffect(() => {
    load().then(vs => {
      if (q.get("new") && !opened.current) {
        opened.current = true;
        editDialog(null, { company: q.get("company") || "", job_title: q.get("title") || "", analysis_id: q.get("analysis") ? +q.get("analysis") : null, status: "saved" }, vs);
      }
    });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  async function move(id, stage) {
    const a = apps.find(x => x.id === id);
    if (!a || a.status === stage) return;
    setApps(list => list.map(x => (x.id === id ? { ...x, status: stage } : x))); // move now, the card glides there
    try { await api.put(`/api/applications/${id}`, { status: stage }); toast(`${a.company} moved to ${cap(stage)}`, "success"); load(); }
    catch (e) { handleError(e); load(); }
  }

  const count = s => (apps || []).filter(a => a.status === s).length;
  const sent = (apps || []).filter(a => a.status !== "saved").length;
  const responded = (apps || []).filter(a => ["assessment", "interview", "offer", "rejected"].includes(a.status)).length;

  return (
    <>
      <PageHead title="Application tracker" sub="Drag cards between stages. Every status change is logged by a database trigger."
        actions={<><Segmented id="apps-view" className="toggle" value={view} onChange={setView} options={[{ value: "board", label: "Board" }, { value: "table", label: "Table" }]} />
          <button className="btn" onClick={() => editDialog()}>Add application</button></>} />
      {apps && <div className="grid g4 mb">
        <Tile index={0} tint="yellow" label="Tracked" value={apps.length} sub={`${count("saved")} saved for later`} />
        <Tile index={1} tint="blue" label="Applied" value={sent} sub={`${count("applied")} awaiting response`} />
        <Tile index={2} tint="peach" label="Interviews" value={count("interview")} sub={`${count("offer")} offer(s)`} />
        <Tile index={3} tint="mint" label="Response rate" value={sent ? `${Math.round((100 * responded) / sent)}%` : "—"} sub="of submitted applications" />
      </div>}
      {apps === null ? <Loading /> : !apps.length ? (
        <div className="card"><EmptyState title="No applications yet" text="Add the jobs you're interested in or have applied to." action={<button className="btn" onClick={() => editDialog()}>Add application</button>} /></div>
      ) : view === "table" ? (
        <motion.div className="card" initial={{ opacity: 0 }} animate={{ opacity: 1 }}><div className="table-wrap"><table>
          <thead><tr><th>Company</th><th>Role</th><th>Status</th><th>Applied</th><th>Resume version</th><th>Next interview</th></tr></thead>
          <tbody>{apps.map(a => (
            <tr key={a.id} style={{ cursor: "pointer" }} onClick={() => openDetail(a.id)}><td><b style={{ fontWeight: 500 }}>{a.company}</b></td><td>{a.job_title}</td>
              <td><span className={`badge ${BADGE[a.status]}`}>{cap(a.status)}</span></td><td className="small">{fmtDate(a.application_date)}</td>
              <td className="small">{a.resume_version_name || "—"}</td><td className="small">{a.interviews.length ? fmtDateTime(a.interviews[a.interviews.length - 1].scheduled_at) : "—"}</td></tr>))}</tbody>
        </table></div></motion.div>
      ) : (
        <LayoutGroup>
          <div className="kanban">
            {STAGES.map(s => (
              <div key={s} className={`kcol ${over === s ? "drop" : ""}`}
                onDragOver={e => { e.preventDefault(); setOver(s); }} onDragLeave={() => setOver(o => (o === s ? null : o))}
                onDrop={e => { e.preventDefault(); setOver(null); move(+e.dataTransfer.getData("text/plain"), s); }}>
                <h4>{cap(s)} <span>{count(s)}</span></h4>
                <AnimatePresence initial={false}>
                  {apps.filter(a => a.status === s).map(a => (
                    <motion.div key={a.id} layoutId={`app-${a.id}`} className="kcard" draggable onDragStart={e => e.dataTransfer.setData("text/plain", String(a.id))}
                      onClick={() => openDetail(a.id)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                      transition={{ layout: { type: "spring", bounce: 0.2, duration: 0.45 } }}>
                      <b className="small" style={{ fontWeight: 500 }}>{a.company}</b>
                      <div className="small text-2">{a.job_title}</div>
                      <div className="small muted mt-s">{a.application_date ? `Applied ${fmtDate(a.application_date)}` : "Not applied"}{a.interviews.length ? ` · ${a.interviews.length} interview(s)` : ""}</div>
                    </motion.div>))}
                </AnimatePresence>
              </div>))}
          </div>
        </LayoutGroup>
      )}
    </>
  );
}
