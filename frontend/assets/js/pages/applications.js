import { api } from "../api.js";
import { $, $$, confirmDialog, emptyState, esc, fmtDate, fmtDateTime, handleError, icon, initApp, loadingBlock, modal, qs, setBusy, toast } from "../ui.js";

await initApp("Applications");
const STAGES = ["saved", "applied", "assessment", "interview", "offer", "rejected"];
const LABEL = s => s[0].toUpperCase() + s.slice(1);
const BADGE = { saved: "", applied: "primary", assessment: "primary", interview: "warning", offer: "success", rejected: "danger" };
let apps = [], view = "board", versions = [];

async function load() {
  $("#board").innerHTML = loadingBlock();
  [apps, versions] = await Promise.all([api.get("/api/applications"), api.get("/api/optimizer/versions")]);
  const count = s => apps.filter(a => a.status === s).length;
  const responded = apps.filter(a => ["assessment", "interview", "offer", "rejected"].includes(a.status)).length;
  const sent = apps.filter(a => a.status !== "saved").length;
  $("#kpis").innerHTML = [["Tracked", apps.length, `${count("saved")} saved for later`], ["Applied", sent, `${count("applied")} awaiting response`],
    ["Interviews", count("interview"), `${count("offer")} offer(s)`], ["Response rate", sent ? Math.round(100 * responded / sent) + "%" : "—", "of submitted applications"]]
    .map(([l, v, s]) => `<div class="card stat"><span class="label">${l}</span><span class="value">${v}</span><span class="sub">${s}</span></div>`).join("");
  render();
}

function render() {
  if (!apps.length) { $("#board").innerHTML = `<div class="card">${emptyState("briefcase", "No applications yet", "Add the jobs you're interested in or have applied to.", '<button class="btn" id="emptyAdd">Add application</button>')}</div>`; $("#emptyAdd").onclick = () => editDialog(); return; }
  if (view === "table") {
    $("#board").innerHTML = `<div class="card"><div class="table-wrap"><table><thead><tr><th>Company</th><th>Role</th><th>Status</th><th>Applied</th><th>Resume version</th><th>Next interview</th></tr></thead><tbody>
      ${apps.map(a => `<tr style="cursor:pointer" data-open="${a.id}"><td><b>${esc(a.company)}</b></td><td>${esc(a.job_title)}</td><td><span class="badge ${BADGE[a.status]}">${LABEL(a.status)}</span></td>
        <td class="small">${fmtDate(a.application_date)}</td><td class="small">${esc(a.resume_version_name || "—")}</td>
        <td class="small">${a.interviews.length ? fmtDateTime(a.interviews[a.interviews.length - 1].scheduled_at) : "—"}</td></tr>`).join("")}</tbody></table></div></div>`;
  } else {
    $("#board").innerHTML = `<div class="kanban">${STAGES.map(s => `<div class="kcol" data-stage="${s}"><h4>${LABEL(s)} <span>${apps.filter(a => a.status === s).length}</span></h4>
      ${apps.filter(a => a.status === s).map(a => `<div class="kcard" draggable="true" data-id="${a.id}" data-open="${a.id}"><b class="small">${esc(a.company)}</b>
        <div class="small text-2">${esc(a.job_title)}</div><div class="small muted mt-s">${a.application_date ? "Applied " + fmtDate(a.application_date) : "Not applied"}${a.interviews.length ? " · " + a.interviews.length + " interview(s)" : ""}</div></div>`).join("")}</div>`).join("")}</div>`;
    $$(".kcard").forEach(c => c.addEventListener("dragstart", e => e.dataTransfer.setData("text/plain", c.dataset.id)));
    $$(".kcol").forEach(col => {
      col.addEventListener("dragover", e => { e.preventDefault(); col.classList.add("drop"); });
      col.addEventListener("dragleave", () => col.classList.remove("drop"));
      col.addEventListener("drop", async e => {
        e.preventDefault(); col.classList.remove("drop");
        const id = +e.dataTransfer.getData("text/plain"), a = apps.find(x => x.id === id);
        if (!a || a.status === col.dataset.stage) return;
        try { await api.put(`/api/applications/${id}`, { status: col.dataset.stage }); toast(`${a.company} moved to ${LABEL(col.dataset.stage)}`, "success"); load(); } catch (err) { handleError(err); }
      });
    });
  }
  $$("[data-open]").forEach(el => el.addEventListener("click", () => openDetail(+el.dataset.open)));
}

function form(a = {}) {
  return `<div class="grid g2"><div class="field"><label>Company *</label><input id="fCompany" type="text" value="${esc(a.company || "")}"></div>
    <div class="field"><label>Job title *</label><input id="fTitle" type="text" value="${esc(a.job_title || "")}"></div>
    <div class="field"><label>Status</label><select id="fStatus">${STAGES.map(s => `<option value="${s}" ${a.status === s ? "selected" : ""}>${LABEL(s)}</option>`).join("")}</select></div>
    <div class="field"><label>Application date</label><input id="fDate" type="date" value="${a.application_date || ""}"></div>
    <div class="field"><label>Location</label><input id="fLoc" type="text" value="${esc(a.location || "")}"></div>
    <div class="field"><label>Job URL</label><input id="fUrl" type="url" value="${esc(a.job_url || "")}"></div></div>
    <div class="field"><label>Resume version used</label><select id="fVersion"><option value="">—</option>${versions.map(v => `<option value="${v.id}" ${a.resume_version_id === v.id ? "selected" : ""}>${esc(v.name)}</option>`).join("")}</select></div>
    <div class="field"><label>Notes</label><textarea id="fNotes" rows="3">${esc(a.notes_summary || "")}</textarea></div>`;
}
const readForm = () => ({ company: $("#fCompany").value.trim(), job_title: $("#fTitle").value.trim(), status: $("#fStatus").value,
  application_date: $("#fDate").value || null, location: $("#fLoc").value.trim() || null, job_url: $("#fUrl").value.trim() || null,
  resume_version_id: $("#fVersion").value ? +$("#fVersion").value : null, notes_summary: $("#fNotes").value.trim() || null });

function editDialog(a = null, extra = {}) {
  modal({ title: a ? "Edit application" : "Add application", body: form(a || extra), actions: [{ label: "Cancel" }, { label: a ? "Save" : "Add", close: false, onClick: async (close, btn) => {
    const body = readForm();
    if (!body.company || !body.job_title) { toast("Company and job title are required.", "error"); return false; }
    setBusy(btn, true, "Saving…");
    try {
      if (a) await api.put(`/api/applications/${a.id}`, body);
      else await api.post("/api/applications", { ...body, analysis_id: extra.analysis_id || null });
      close(); toast("Saved", "success"); load();
    } catch (e) { setBusy(btn, false); handleError(e); }
    return false;
  } }] });
}

async function openDetail(id) {
  const a = await api.get(`/api/applications/${id}`);
  const m = modal({ title: `${a.company} · ${a.job_title}`, wide: true, body: `
    <div class="row mb"><span class="badge ${BADGE[a.status]}">${LABEL(a.status)}</span>${a.job_url ? `<a class="small" href="${esc(a.job_url)}" target="_blank" rel="noopener noreferrer">Job posting ↗</a>` : ""}
      ${a.analysis_id ? `<a class="small" href="/analysis.html?id=${a.analysis_id}">View analysis</a>` : ""}<span class="small muted">Resume: ${esc(a.resume_version_name || "—")}</span></div>
    ${a.notes_summary ? `<p class="text-2">${esc(a.notes_summary)}</p>` : ""}
    <div class="grid g2">
      <div><h4>Interviews</h4>${a.interviews.length ? `<ul class="list-plain">${a.interviews.map(i => `<li class="row between"><div><b class="small">${esc(i.round_name)}</b><div class="small muted">${fmtDateTime(i.scheduled_at)} ${i.mode ? "· " + esc(i.mode) : ""}</div>${i.notes ? `<div class="small">${esc(i.notes)}</div>` : ""}</div>
        <button class="btn sm ghost" data-di="${i.id}">${icon("trash")}</button></li>`).join("")}</ul>` : '<p class="small muted">None scheduled.</p>'}
        <div class="card flat mt-s"><div class="grid g2"><input type="datetime-local" id="iWhen"><input type="text" id="iRound" placeholder="Round (e.g. Technical 1)"></div>
          <div class="grid g2 mt-s"><input type="text" id="iMode" placeholder="Mode (video, onsite…)"><button class="btn sm" id="addInt">Add interview</button></div></div></div>
      <div><h4>Notes</h4><div class="row"><input type="text" id="noteText" placeholder="Add a note…"><button class="btn sm" id="addNote">Add</button></div>
        <ul class="list-plain">${a.notes.map(n => `<li class="row between"><div><div class="small">${esc(n.content)}</div><div class="small muted">${fmtDateTime(n.created_at)}</div></div><button class="btn sm ghost" data-dn="${n.id}">${icon("trash")}</button></li>`).join("")}</ul>
        <h4 class="mt">Status history</h4><ul class="small text-2">${a.status_history.map(h => `<li>${h.old ? LABEL(h.old) + " → " : ""}<b>${LABEL(h.new)}</b> · ${fmtDateTime(h.at)}</li>`).join("") || "<li>No changes yet</li>"}</ul></div>
    </div>`,
    actions: [{ label: "Delete", cls: "danger", close: false, onClick: async close => {
      if (!await confirmDialog("Delete application?", "Its notes and interviews will be deleted too.", "Delete", true)) return false;
      await api.del(`/api/applications/${a.id}`); close(); toast("Deleted", "success"); load(); return false;
    } }, { label: "Edit", onClick: () => editDialog(a) }, { label: "Close" }] });
  const refresh = () => { m.close(); load(); openDetail(a.id); };
  $("#addNote", m.el).onclick = async () => { const t = $("#noteText", m.el).value.trim(); if (!t) return; try { await api.post(`/api/applications/${a.id}/notes`, { content: t }); refresh(); } catch (e) { handleError(e); } };
  $("#addInt", m.el).onclick = async () => {
    const when = $("#iWhen", m.el).value;
    if (!when) return toast("Pick a date and time.", "error");
    try { await api.post(`/api/applications/${a.id}/interviews`, { scheduled_at: new Date(when).toISOString(), round_name: $("#iRound", m.el).value.trim() || "Interview", mode: $("#iMode", m.el).value.trim() || null }); refresh(); } catch (e) { handleError(e); }
  };
  $$("[data-dn]", m.el).forEach(b => b.onclick = async () => { await api.del(`/api/applications/${a.id}/notes/${b.dataset.dn}`); refresh(); });
  $$("[data-di]", m.el).forEach(b => b.onclick = async () => { await api.del(`/api/applications/${a.id}/interviews/${b.dataset.di}`); refresh(); });
}

$$(".toggle button").forEach(b => b.onclick = () => { view = b.dataset.view; $$(".toggle button").forEach(x => x.classList.toggle("active", x === b)); render(); });
$("#addBtn").onclick = () => editDialog();
await load().catch(handleError);
if (qs("new")) editDialog(null, { company: qs("company") || "", job_title: qs("title") || "", analysis_id: qs("analysis") ? +qs("analysis") : null, status: "saved" });
