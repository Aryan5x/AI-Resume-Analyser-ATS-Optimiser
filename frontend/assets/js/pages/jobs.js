import { api } from "../api.js";
import { $, esc, fmtDate, handleError, icon, initApp, setBusy, toast, navigate } from "../ui.js";

await initApp("Job analyzer");
$(".empty .icon-lg").innerHTML = icon("search");
let lastText = "";

function render(p) {
  const skillChips = (list, cls) => list.length ? `<div class="chips">${list.map(s => `<span class="chip ${cls}" title="weight ${s.weight}, ${s.mentions} mention(s)">${esc(s.name)}</span>`).join("")}</div>` : '<span class="small muted">None detected</span>';
  const byCat = {};
  [...p.required_skills, ...p.preferred_skills].forEach(s => (byCat[s.category_label] ||= []).push(s.name));
  $("#result").innerHTML = `
    <div class="card"><div class="card-head"><div><h2>${esc(p.title || "Untitled role")}</h2><div class="small muted">${p.word_count} words · sections: ${p.sections_found.map(esc).join(", ") || "none (flat text)"}</div></div>
      <button class="btn" id="useIt">${icon("target")} Analyze my resume for this job</button></div>
      <div class="grid g3">
        <div class="stat"><span class="label">Experience</span><span class="value" style="font-size:1.3rem">${p.min_years_experience != null ? p.min_years_experience + (p.max_years_experience ? "–" + p.max_years_experience : "+") + " yrs" : "Not stated"}</span><span class="sub">${esc(p.seniority || "")}</span></div>
        <div class="stat"><span class="label">Education</span><span class="value" style="font-size:1.3rem">${esc((p.education_level || "Not stated").replace("_", " "))}</span><span class="sub">${p.education_fields.map(f => esc(f.replace("_", " "))).join(", ")}${p.education_level && !p.education_required ? " · or equivalent experience" : ""}</span></div>
        <div class="stat"><span class="label">Skills</span><span class="value" style="font-size:1.3rem">${p.required_skills.length} required · ${p.preferred_skills.length} preferred</span></div>
      </div></div>
    <div class="grid g2">
      <div class="card"><h3>Required skills</h3>${skillChips(p.required_skills, "miss")}</div>
      <div class="card"><h3>Preferred skills</h3>${skillChips(p.preferred_skills, "partial")}</div>
    </div>
    <div class="card"><h3>Skills by category</h3>${Object.entries(byCat).map(([c, s]) => `<div class="row mb-s" style="align-items:flex-start"><b class="small" style="min-width:160px">${esc(c)}</b><span class="small text-2">${s.map(esc).join(", ")}</span></div>`).join("") || '<p class="muted small">No skills detected.</p>'}
      ${p.soft_skills.length ? `<div class="mt"><b class="small">Soft skills:</b> <span class="small text-2">${p.soft_skills.map(esc).join(", ")}</span></div>` : ""}
      ${p.certifications.length ? `<div class="mt-s"><b class="small">Certifications:</b> <span class="small text-2">${p.certifications.map(esc).join(", ")}</span></div>` : ""}</div>
    <div class="card"><h3>Important keywords <span class="small muted">(TF-IDF against our job/resume corpus)</span></h3>
      <div class="chips">${p.keywords.map(k => `<span class="chip neutral" title="weight ${k.weight}">${esc(k.term)}</span>`).join("")}</div></div>
    <div class="grid g2">
      <div class="card"><h3>Responsibilities</h3>${p.responsibilities.length ? `<ul class="small text-2">${p.responsibilities.map(r => `<li>${esc(r)}</li>`).join("")}</ul>` : '<p class="muted small">None detected.</p>'}</div>
      <div class="card"><h3>Qualifications</h3>${p.qualifications.length ? `<ul class="small text-2">${p.qualifications.map(r => `<li>${esc(r)}</li>`).join("")}</ul>` : '<p class="muted small">None detected.</p>'}</div>
    </div>`;
  $("#useIt").onclick = () => { sessionStorage.setItem("resumeiq.jd", lastText); navigate("/analyze.html"); };
}

async function loadSaved() {
  const rows = await api.get("/api/jobs");
  $("#saved").innerHTML = rows.length ? rows.map(j => `<div class="row between" style="padding:6px 0"><a href="#" data-j="${j.id}">${esc(j.title || "Untitled")}${j.company ? " · " + esc(j.company) : ""}</a><span class="muted">${fmtDate(j.created_at)}</span></div>`).join("") : '<span class="muted">No saved jobs yet.</span>';
  $("#saved").querySelectorAll("[data-j]").forEach(a => a.onclick = async e => {
    e.preventDefault();
    const j = await api.get(`/api/jobs/${a.dataset.j}`);
    $("#jd").value = j.text; $("#title").value = j.title || ""; $("#company").value = j.company || "";
    lastText = j.text; render(j.parsed);
  });
}

$("#go").onclick = async () => {
  const text = $("#jd").value.trim();
  if (text.length < 40) return toast("Paste a longer job description.", "error");
  const btn = $("#go");
  setBusy(btn, true, "Analyzing…");
  try {
    const res = await api.post(`/api/jobs/analyze?save=${$("#save").checked}`, { text, title: $("#title").value.trim() || null, company: $("#company").value.trim() || null });
    lastText = text; render(res.parsed);
    if (res.id) { toast("Saved to your jobs", "success"); loadSaved(); }
  } catch (e) { handleError(e); }
  setBusy(btn, false);
};
loadSaved().catch(handleError);
