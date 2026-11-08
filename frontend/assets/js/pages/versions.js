import { api } from "../api.js";
import { $, $$, confirmDialog, emptyState, esc, fmtDate, handleError, icon, initApp, loadingBlock, modal, qs, scoreClass, setBusy, toast } from "../ui.js";

await initApp("Resume versions");
$("#dIcon").innerHTML = icon("layers");
let versions = [];

async function loadList(selectId) {
  versions = await api.get("/api/optimizer/versions");
  try {
    const s = await api.get("/api/subscriptions/current");
    const v = s.entitlements.resume_versions.value;
    $("#cap").textContent = v == null ? "Unlimited (Pro)" : `${versions.length} of ${v} on Free`;
  } catch { /* ignore */ }
  $("#list").innerHTML = versions.length ? `<ul class="list-plain">${versions.map(v => `<li class="row between" style="cursor:pointer" data-v="${v.id}">
      <div><b>${esc(v.name)}</b><div class="small muted">${esc([v.target_company, v.target_role].filter(Boolean).join(" · ") || "General")} · ${fmtDate(v.updated_at)}</div></div>
      ${v.last_ats_score != null ? `<span class="badge ${scoreClass(v.last_ats_score)}">${Math.round(v.last_ats_score)}</span>` : `<span class="badge">${esc(v.source)}</span>`}</li>`).join("")}</ul>`
    : emptyState("layers", "No versions yet", "Create one from a resume, or save edits from the Optimizer.");
  $$("[data-v]").forEach(li => li.onclick = () => openVersion(+li.dataset.v));
  if (selectId) openVersion(selectId);
}

function editorHtml(doc) {
  return doc.sections.map((s, si) => `<div class="card flat mb-s" data-sec="${si}"><div class="row between"><b>${esc(s.heading)}</b></div>
    ${s.text !== undefined ? `<textarea rows="3" class="mt-s small" data-text>${esc(s.text)}</textarea>` : ""}
    ${(s.items || []).map((it, ii) => `<div class="mt-s" data-item="${ii}"><input type="text" class="small" data-title value="${esc(it.title)}">
      <textarea rows="${Math.max(2, it.bullets.length + 1)}" class="small mt-s" data-bullets>${esc(it.bullets.join("\n"))}</textarea></div>`).join("")}
    ${(s.skills || []).map((c, ci) => `<div class="mt-s" data-skillcat="${ci}"><span class="small muted">${esc(c.category)}</span><input type="text" class="small" data-skills value="${esc(c.skills.join(", "))}"></div>`).join("")}
    ${s.bullets ? `<textarea rows="3" class="small mt-s" data-secbullets>${esc(s.bullets.join("\n"))}</textarea>` : ""}</div>`).join("");
}

function readEditor(doc) {
  const d = structuredClone(doc);
  $$("[data-sec]").forEach(el => {
    const s = d.sections[+el.dataset.sec];
    const t = el.querySelector("[data-text]"); if (t) s.text = t.value.trim();
    el.querySelectorAll("[data-item]").forEach(ie => {
      const it = s.items[+ie.dataset.item];
      it.title = ie.querySelector("[data-title]").value.trim();
      it.bullets = ie.querySelector("[data-bullets]").value.split("\n").map(x => x.trim()).filter(Boolean);
    });
    el.querySelectorAll("[data-skillcat]").forEach(ce => { s.skills[+ce.dataset.skillcat].skills = ce.querySelector("[data-skills]").value.split(",").map(x => x.trim()).filter(Boolean); });
    const sb = el.querySelector("[data-secbullets]"); if (sb) s.bullets = sb.value.split("\n").map(x => x.trim()).filter(Boolean);
  });
  return d;
}

async function openVersion(id) {
  $$("[data-v]").forEach(li => li.style.background = li.dataset.v == id ? "var(--primary-50)" : "");
  $("#detail").innerHTML = `<div class="card">${loadingBlock()}</div>`;
  try {
    const v = await api.get(`/api/optimizer/versions/${id}`);
    $("#detail").innerHTML = `
      <div class="card"><div class="card-head"><div><h2>${esc(v.name)}</h2><div class="small muted">${esc([v.target_company, v.target_role].filter(Boolean).join(" · ") || "General")} · created ${fmtDate(v.created_at)}</div></div>
        <div class="row"><button class="btn sm secondary" data-dl="pdf">${icon("download")} PDF</button><button class="btn sm secondary" data-dl="docx">${icon("download")} DOCX</button>
        <a class="btn sm" href="/analyze.html?resume=${v.resume_id}&version=${v.id}">Analyze</a><button class="btn sm ghost" id="del">${icon("trash")}</button></div></div>
        ${v.analyses.length ? `<div class="small muted mb-s">Analyses of this version</div><div class="chips">${v.analyses.map(a => `<a class="chip ${a.ats_score >= 65 ? "match" : a.ats_score >= 50 ? "partial" : "miss"}" href="/analysis.html?id=${a.id}">${esc(a.job_title || "Job")} · ${Math.round(a.ats_score)}</a>`).join("")}</div>` : '<p class="small muted">Not analyzed yet.</p>'}
      </div>
      <div class="card"><div class="card-head"><h3>Edit content</h3><button class="btn sm" id="saveEdits">Save changes</button></div>
        <div class="grid g2 mb-s"><div class="field"><label>Name</label><input id="eName" type="text" value="${esc(v.content.name)}"></div>
        <div class="field"><label>Headline</label><input id="eHeadline" type="text" value="${esc(v.content.headline)}"></div></div>
        <div id="editor">${editorHtml(v.content)}</div></div>`;
    $$("[data-dl]").forEach(b => b.onclick = () => api.download(`/api/optimizer/versions/${v.id}/download?format=${b.dataset.dl}`, `${v.name}.${b.dataset.dl}`).catch(handleError));
    $("#del").onclick = async () => {
      if (!await confirmDialog("Delete version?", "This version will be removed. Your original resume is not affected.", "Delete", true)) return;
      await api.del(`/api/optimizer/versions/${v.id}`); toast("Version deleted", "success"); loadList();
      $("#detail").innerHTML = "";
    };
    $("#saveEdits").onclick = async () => {
      const content = readEditor(v.content);
      content.name = $("#eName").value.trim(); content.headline = $("#eHeadline").value.trim();
      try { await api.put(`/api/optimizer/versions/${v.id}`, { content }); toast("Saved", "success"); loadList(); } catch (e) { handleError(e); }
    };
  } catch (e) { handleError(e); }
}

$("#newBtn").onclick = async () => {
  const resumes = await api.get("/api/resumes");
  if (!resumes.length) return toast("Upload a resume first.", "error");
  modal({ title: "New version", body: `<div class="field"><label>Based on resume</label><select id="nvResume">${resumes.map(r => `<option value="${r.id}">${esc(r.title)}</option>`).join("")}</select></div>
    <div class="field"><label>Version name</label><input id="nvName" type="text" placeholder="e.g. Microsoft – Software Engineer"></div>
    <div class="grid g2"><div class="field"><label>Company</label><input id="nvCompany" type="text"></div><div class="field"><label>Role</label><input id="nvRole" type="text"></div></div>`,
    actions: [{ label: "Cancel" }, { label: "Create", close: false, onClick: async (close, btn) => {
      if (!$("#nvName").value.trim()) { toast("Name the version.", "error"); return false; }
      setBusy(btn, true, "Creating…");
      try {
        const v = await api.post("/api/optimizer/save-version", { resume_id: +$("#nvResume").value, name: $("#nvName").value.trim(),
          target_company: $("#nvCompany").value.trim() || null, target_role: $("#nvRole").value.trim() || null, source: "manual" });
        close(); toast("Version created", "success"); loadList(v.id);
      } catch (e) { setBusy(btn, false); handleError(e); }
      return false;
    } }] });
};

$("#compareBtn").onclick = () => {
  if (versions.length < 2) return toast("You need at least two versions to compare.", "info");
  const opts = versions.map(v => `<option value="${v.id}">${esc(v.name)}</option>`).join("");
  const m = modal({ title: "Compare versions", wide: true, body: `<div class="grid g2"><div class="field"><label>Version A</label><select id="cA">${opts}</select></div>
    <div class="field"><label>Version B</label><select id="cB">${opts}</select></div></div>
    <div class="field"><label>Job description (optional, scores both against it)</label><textarea id="cJD" rows="4"></textarea></div><div id="cOut"></div>`,
    actions: [{ label: "Close" }, { label: "Compare", close: false, onClick: async (_, btn) => {
      setBusy(btn, true, "Comparing…");
      try {
        const r = await api.post("/api/optimizer/versions/compare", { version_a: +$("#cA").value, version_b: +$("#cB").value, job_description: $("#cJD").value.trim() || null });
        $("#cOut").innerHTML = `<div class="grid g2 mt"><div class="card flat"><b>${esc(r.a.name)}</b><div class="small muted">${r.a.words} words ${r.a.ats_for_job != null ? `· ATS ${r.a.ats_for_job}` : ""}</div>
          <div class="small mt-s">Only here: ${r.skills_only_in_a.map(esc).join(", ") || "—"}</div></div>
          <div class="card flat"><b>${esc(r.b.name)}</b><div class="small muted">${r.b.words} words ${r.b.ats_for_job != null ? `· ATS ${r.b.ats_for_job}` : ""}</div>
          <div class="small mt-s">Only here: ${r.skills_only_in_b.map(esc).join(", ") || "—"}</div></div></div>
          <p class="small muted mt">Text similarity ${Math.round(r.similarity * 100)}%. Lines removed from A / added in B:</p>
          <div class="small" style="max-height:300px;overflow:auto">${r.diff.map(d => `<span class="${d.type === "added" ? "diff-add" : "diff-del"}">${esc(d.line) || "&nbsp;"}</span>`).join("") || "No differences."}</div>`;
      } catch (e) { handleError(e); }
      setBusy(btn, false); return false;
    } }] });
  if (versions[1]) m.el.querySelector("#cB").value = versions[1].id;
};

loadList(qs("id") ? +qs("id") : null).catch(handleError);
