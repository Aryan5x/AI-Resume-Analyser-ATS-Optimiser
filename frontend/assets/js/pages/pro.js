import { api } from "../api.js";
import { barChart, radar } from "../charts.js";
import { $, $$, emptyState, esc, fmtDate, handleError, icon, initApp, isPro, loadingBlock, modal, qs, resumeOptions, setBusy, toast, upgradeModal } from "../ui.js";

const user = await initApp("Pro dashboard");
if (qs("welcome")) toast("Pro is active. Pick a target company and role to begin", "success", 7000);
if (!isPro()) {
  $("#proGate").innerHTML = `<div class="alert info mb">${icon("lock")}<div><b>The career assistant is part of Pro.</b> You can explore the form; generating reports requires an active Pro subscription.
    <a href="/pricing.html">See plans</a></div></div>`;
}
await resumeOptions($("#resume"));
$("#company").value = user.target_company || "";
$("#role").value = user.target_role || "";
$("#level").value = user.experience_level || "";
let tab = "projects", meta = null;

try {
  meta = await api.get("/api/pro/meta");
  $("#companies").innerHTML = meta.companies.map(c => `<option value="${esc(c)}">`).join("");
  $("#roles").innerHTML = meta.roles.map(r => `<option value="${esc(r)}">`).join("");
} catch { /* meta is optional */ }
const careers = () => { const url = meta?.careers_pages?.[$("#company").value.trim()]; $("#careers").innerHTML = url ? `Official careers page: <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)}</a>` : ""; };
$("#company").oninput = careers; careers();

const HINT = { projects: "Ranks projects by the job-relevant skills you're missing, avoiding ones too similar to your existing work.",
  company: "Actual requirements from your job description + market signals from real postings + tailored resume edits.",
  gap: "Coverage by skill category, missing skills, project/experience/education gaps and an action plan.",
  roadmap: "High / medium / optional steps you can tick off as you complete them.", saved: "" };
$$(".tab").forEach(t => t.onclick = () => {
  tab = t.dataset.tab; $$(".tab").forEach(x => x.classList.toggle("active", x === t));
  $("#run").classList.toggle("hide", tab === "saved"); $("#runHint").textContent = HINT[tab];
  if (tab === "saved") loadSaved(); else $("#out").innerHTML = "";
});
$("#runHint").textContent = HINT.projects;

const ENDPOINT = { projects: "project-recommendations", company: "company-optimization", gap: "career-gap-analysis", roadmap: "skill-roadmap" };
$("#run").onclick = async () => {
  if (!isPro()) return upgradeModal({ message: "Personalised career reports are a Pro feature." });
  if (!$("#resume").value) return toast("Upload a resume first.", "error");
  if ($("#role").value.trim().length < 2) return toast("Enter a target role.", "error");
  const btn = $("#run");
  setBusy(btn, true, "Analysing your profile…");
  $("#out").innerHTML = `<div class="card">${loadingBlock("Comparing your resume with real job requirements…")}</div>`;
  try {
    const res = await api.post(`/api/pro/${ENDPOINT[tab]}`, { resume_id: +$("#resume").value, target_role: $("#role").value.trim(),
      target_company: $("#company").value.trim() || null, experience_level: $("#level").value || null, job_description: $("#jd").value.trim() || null });
    ({ projects: renderProjects, company: renderCompany, gap: renderGap, roadmap: renderRoadmap })[tab](res);
  } catch (e) { handleError(e); $("#out").innerHTML = ""; }
  setBusy(btn, false);
};

// ------------------------------------------------------------ shared bits
function provenance(p) {
  const src = [];
  if (p.job_description) src.push('<span class="badge success">Actual requirements: your job description</span>');
  if (p.company_postings_role || p.company) src.push(`<span class="badge primary">Market: ${esc(p.company || "")} ${esc(p.company_postings_role || "")} postings</span>`);
  if (p.posting_role) src.push(`<span class="badge primary">Market: ${esc(p.posting_role)} postings (data_jobs 2023)</span>`);
  if (p.resume_role) src.push(`<span class="badge">Inferred: '${esc(p.resume_role)}' resumes (Resume Atlas)</span>`);
  return `<div class="card flat"><div class="chips">${src.join("")}</div>
    ${p.notes?.length ? `<p class="small text-2 mt-s">${p.notes.map(esc).join(" ")}</p>` : ""}
    ${!p.job_description ? '<p class="small text-2 mt-s">Tip: paste a real posting above to ground the report in actual requirements.</p>' : ""}
    <p class="disclaimer mt-s">${esc(p.disclaimer)}</p></div>`;
}
const srcBadge = r => r.actual ? '<span class="badge success">actual</span>' : '<span class="badge">market</span>';

function projectCard(p, i) {
  return `<div class="card"><div class="card-head"><div><h3>${i + 1}. ${esc(p.title)}</h3>
      <div class="row small"><span class="badge ${p.difficulty === "advanced" ? "danger" : p.difficulty === "intermediate" ? "warning" : "success"}">${esc(p.difficulty)}</span>
      <span class="muted">~${p.estimated_weeks} week(s)</span>${p.ai_generated ? '<span class="badge pro">AI-generated idea</span>' : ""}
      ${p.coverage_after != null ? `<span class="badge primary">requirement coverage ${p.coverage_before}% → ${p.coverage_after}%</span>` : ""}</div></div>
      <button class="btn sm secondary" data-save="${i}">Save project</button></div>
    ${p.why_for_you ? `<div class="alert info">${icon("target")}<div><b>Why for you:</b> ${esc(p.why_for_you)}</div></div>` : ""}
    <p class="mt">${esc(p.overview)}</p>
    <dl class="kv"><dt>Problem</dt><dd>${esc(p.problem)}</dd><dt>Why it's valuable</dt><dd>${esc(p.value)}</dd>
      <dt>Technologies</dt><dd>${(p.technologies || []).map(esc).join(", ")}</dd>
      <dt>Skills demonstrated</dt><dd><div class="chips">${(p.skills || []).map(s => `<span class="chip ${(p.skills_gained || []).includes(s) ? "miss" : "match"}">${esc(s)}</span>`).join("")}</div><div class="hint">Red = skills you'd newly demonstrate · green = builds on what you have</div></dd>
      <dt>Key features</dt><dd><ul class="small" style="margin:0;padding-left:18px">${(p.key_features || []).map(f => `<li>${esc(f)}</li>`).join("")}</ul></dd>
      <dt>Architecture</dt><dd class="small">${esc(p.architecture)}</dd><dt>Resume impact</dt><dd class="small">${esc(p.resume_impact)}</dd>
      <dt>You'll learn</dt><dd class="small">${(p.learn || []).map(esc).join(", ")}</dd></dl>
    ${p.evidence?.length ? `<details class="mt-s"><summary class="small" style="cursor:pointer">Evidence for these skills</summary>${p.evidence.map(e => `<div class="evidence small"><b>${esc(e.skill)}</b>: ${esc(e.source)}</div>`).join("")}</details>` : ""}
  </div>`;
}

function bindSave(list) {
  $$("[data-save]").forEach(b => b.onclick = async () => {
    const p = list[+b.dataset.save];
    try { await api.post("/api/pro/saved-projects", { title: p.title, data: p }); b.textContent = "Saved ✓"; b.disabled = true; toast("Project saved", "success"); } catch (e) { handleError(e); }
  });
}

// ------------------------------------------------------------ renderers
function renderProjects(r) {
  const all = [...r.projects, ...(r.ai_projects || [])];
  $("#out").innerHTML = `${provenance(r.provenance)}
    <div class="card mt"><div class="card-head"><h3>Your profile as we read it</h3><span class="badge">${esc(r.profile.level)} · ${r.profile.years} yrs</span></div>
      <div class="small muted mb-s">Skills demonstrated in projects/experience</div><div class="chips">${r.profile.applied.slice(0, 30).map(s => `<span class="chip match">${esc(s)}</span>`).join("")}</div>
      <div class="small muted mb-s mt">Existing projects (we avoid recommending near-duplicates)</div><div class="small">${r.profile.projects.map(p => esc(p.title)).join(" · ") || "—"}</div></div>
    <div class="stack mt">${all.length ? all.map(projectCard).join("") : emptyState("code", "No gaps found", "Your resume already covers this role's requirements well.")}</div>
    ${r.llm ? `<p class="small muted">AI ideas generated with ${esc(r.llm.provider)} (${esc(r.llm.model)}) from your measured skill gaps.</p>` : ""}`;
  bindSave(all);
}

function renderGap(r) {
  const g = r.gap;
  $("#out").innerHTML = `${provenance(r.provenance)}
    <div class="grid g-1-2 mt">
      <div class="card" style="text-align:center"><div class="stat"><span class="label">Requirement coverage</span><span class="value" style="font-size:2.6rem">${g.overall_coverage}%</span><span class="sub">weighted by importance</span></div>
        <div id="gapRadar" class="mt" style="display:flex;justify-content:center"></div></div>
      <div class="card"><h3>Coverage by skill category</h3><div id="catBars"></div></div>
    </div>
    <div class="grid g2 mt">
      <div class="card"><h3>Missing skills <span class="badge danger">${g.missing_skills.length}</span></h3>
        <ul class="list-plain">${g.missing_skills.slice(0, 12).map(m => `<li><div class="row between"><b class="small">${esc(m.name)}</b><span class="row">${srcBadge(m)}<span class="badge">${Math.round(m.importance * 100)}</span></span></div>
          <div class="small muted">${esc(m.sources[0].detail)}</div></li>`).join("")}</ul></div>
      <div class="stack">
        <div class="card"><h3>Project experience gaps</h3>${g.project_gaps.length ? `<p class="small text-2">Listed in your skills but not shown in any project or job:</p><div class="chips">${g.project_gaps.map(p => `<span class="chip partial">${esc(p.name)}</span>`).join("")}</div>` : '<p class="small muted">Every important skill you list is backed by a project or experience bullet.</p>'}</div>
        <div class="card"><h3>Experience & education</h3><p class="small">${g.experience_gap ? esc(g.experience_gap.message) : "The job description states no years requirement (or none was provided)."}</p>
          <p class="small">${g.education_gap ? esc(g.education_gap.message) : "No education requirement provided."}</p></div>
        <div class="card"><h3>Presentation issues</h3>${g.presentation_issues.length ? `<ul class="small">${g.presentation_issues.map(c => `<li><b>${esc(c.label)}:</b> ${esc(c.detail)}</li>`).join("")}</ul>` : '<p class="small muted">No structural issues found.</p>'}</div>
      </div>
    </div>
    <div class="card mt"><h3>Prioritised action plan</h3><ul class="list-plain">${g.action_plan.map(a => `<li><div class="row"><span class="prio ${a.priority}"></span><b>${esc(a.action)}</b></div><div class="small muted">${esc(a.why)}</div></li>`).join("")}</ul></div>`;
  const cats = g.categories.slice(0, 8);
  radar($("#gapRadar"), cats.map(c => ({ label: c.category, value: Math.round(c.coverage) })), { size: 300 });
  barChart($("#catBars"), g.categories.map(c => ({ label: c.category, value: Math.round(c.coverage), color: c.coverage >= 70 ? "var(--success)" : c.coverage >= 40 ? "var(--warning)" : "var(--danger)" })), { horizontal: true, max: 100, valueSuffix: "%" });
}

function renderCompany(r) {
  const req = list => list.length ? `<div class="table-wrap"><table><thead><tr><th>Skill</th><th>Source</th><th>Importance</th><th>You</th></tr></thead><tbody>
    ${list.map(x => `<tr><td><b class="small">${esc(x.name)}</b><div class="small muted">${esc(x.category)}</div></td><td class="small">${esc(x.sources[0].detail)}</td>
      <td><div class="bar" style="width:80px"><span style="width:${Math.round(x.importance * 100)}%"></span></div></td>
      <td>${x.present ? '<span class="badge success">have</span>' : '<span class="badge danger">missing</span>'}</td></tr>`).join("")}</tbody></table></div>` : '<p class="small muted">None.</p>';
  const ed = r.resume_edits;
  $("#out").innerHTML = `${provenance(r.provenance)}
    <div class="grid g3 mt">
      <div class="card stat"><span class="label">Coverage</span><span class="value">${r.coverage}%</span><span class="sub">${esc(r.company || "Target company")} · ${esc(r.role)}</span></div>
      <div class="card stat"><span class="label">Skills present</span><span class="value">${r.skills_present.length}</span></div>
      <div class="card stat"><span class="label">Skills missing</span><span class="value">${r.skills_missing.length}</span></div>
    </div>
    <div class="card mt"><h3>Actual requirements <span class="small muted">(from the job description you provided)</span></h3>${r.actual_requirements.length ? req(r.actual_requirements) : '<p class="small text-2">No job description was provided, so there are no actual requirements. Paste a current posting from the official careers page for a precise report.</p>'}</div>
    <div class="card mt"><h3>Technologies frequently mentioned in relevant postings <span class="small muted">(market signals, inferred)</span></h3>${req(r.market_signals)}</div>
    <div class="grid g2 mt">
      <div class="card"><h3>Qualification & experience gaps</h3><p class="small">${r.qualification_gaps ? esc(r.qualification_gaps.message) : "No education requirement stated."}</p><p class="small">${r.experience_gap ? esc(r.experience_gap.message) : "No years requirement stated."}</p>
        ${r.project_requirements.length ? `<p class="small"><b>Show these in a project:</b> ${r.project_requirements.map(p => esc(p.name)).join(", ")}</p>` : ""}</div>
      <div class="card"><h3>Competencies to demonstrate</h3>${r.competencies.from_job_description.length ? `<div class="chips mb-s">${r.competencies.from_job_description.map(c => `<span class="chip neutral">${esc(c)}</span>`).join("")}</div>` : ""}
        <ul class="small text-2">${r.competencies.interview_focus.map(t => `<li>${esc(t)}</li>`).join("")}</ul></div>
    </div>
    <div class="card mt"><div class="card-head"><h3>Tailored resume improvements</h3><a class="btn sm" href="/optimizer.html?resume=${$("#resume").value}">Open in optimizer</a></div>
      ${ed.notice ? `<div class="alert warning mb">${esc(ed.notice)}</div>` : ""}
      ${ed.summary.suggested ? `<div class="compare mb"><div class="side before"><div class="tag">Summary before</div><div class="small">${esc(ed.summary.original || "(none)")}</div></div><div class="side"><div class="tag">Summary after</div><div class="small">${esc(ed.summary.suggested)}</div></div></div>` : ""}
      ${ed.bullets.slice(0, 8).map(b => `<div class="compare mb"><div class="side before"><div class="tag">${esc(b.entry)}</div><div class="small">${esc(b.text)}</div></div><div class="side"><div class="tag">Suggested</div><div class="small">${esc(b.suggested)}</div></div></div>`).join("")}
      <p class="small muted">${esc(ed.policy)}</p></div>`;
}

function renderRoadmap(r) {
  const items = r.items;
  const draw = () => {
    const done = items.filter(i => i.status === "done").length;
    const group = pr => items.filter(i => i.priority === pr);
    $("#out").innerHTML = `${provenance(r.provenance)}
      <div class="card mt"><div class="row between"><div><h3 style="margin:0">Your roadmap</h3><span class="small muted">Current requirement coverage ${r.coverage}%</span></div>
        <div style="min-width:220px"><div class="row between small"><span>Progress</span><b>${done} / ${items.length}</b></div><div class="bar success"><span style="width:${items.length ? 100 * done / items.length : 0}%"></span></div></div></div></div>
      ${[["high", "High priority"], ["medium", "Medium priority"], ["optional", "Optional improvements"]].map(([k, label]) => group(k).length ? `
        <div class="card mt"><h3><span class="prio ${k}"></span>${label} <span class="badge">${group(k).length}</span></h3><ul class="list-plain">
        ${group(k).map(i => `<li class="row" style="align-items:flex-start"><select data-item="${i.id}" style="width:130px">${["todo", "in_progress", "done"].map(s => `<option value="${s}" ${i.status === s ? "selected" : ""}>${s.replace("_", " ")}</option>`).join("")}</select>
          <div style="flex:1;${i.status === "done" ? "opacity:.55;text-decoration:line-through" : ""}"><b class="small">${esc(i.title)}</b> <span class="badge">${esc(i.category)}</span>
          <div class="small text-2">${esc(i.reason)}</div>${i.evidence ? `<div class="small muted">${esc(i.evidence)}</div>` : ""}</div></li>`).join("")}</ul></div>` : "").join("")}`;
    $$("[data-item]").forEach(s => s.onchange = async () => {
      try { const res = await api.patch(`/api/pro/roadmap-items/${s.dataset.item}`, { status: s.value }); items.find(i => i.id === +s.dataset.item).status = res.item.status; draw(); toast(`Progress: ${res.progress.done}/${res.progress.total}`, "success", 2000); } catch (e) { handleError(e); }
    });
  };
  draw();
}

async function loadSaved() {
  $("#out").innerHTML = loadingBlock();
  try {
    const [saved, reports] = await Promise.all([api.get("/api/pro/saved-projects"), api.get("/api/pro/reports")]);
    const KIND = { project_recommendations: "Projects", career_gap: "Gap analysis", roadmap: "Roadmap", company_optimization: "Company optimization", resume_optimization: "Resume optimization" };
    $("#out").innerHTML = `<div class="grid g2"><div class="card"><h3>Saved projects</h3>${saved.length ? `<ul class="list-plain">${saved.map(p => `<li class="row between"><div><b class="small">${esc(p.title)}</b><div class="small muted">${fmtDate(p.created_at)}</div></div>
        <div class="row"><select data-ps="${p.id}" style="width:130px">${["saved", "in_progress", "completed"].map(s => `<option value="${s}" ${p.status === s ? "selected" : ""}>${s.replace("_", " ")}</option>`).join("")}</select>
        <button class="btn sm ghost" data-view="${p.id}">View</button></div></li>`).join("")}</ul>` : '<p class="small muted">No saved projects yet.</p>'}</div>
      <div class="card"><h3>Previous reports</h3>${reports.length ? `<ul class="list-plain">${reports.map(r => `<li class="row between"><div><b class="small">${KIND[r.kind] || r.kind}</b><div class="small muted">${esc(r.target_company || "")} ${esc(r.target_role || "")} · ${fmtDate(r.created_at)}</div></div>
        <button class="btn sm secondary" data-rep="${r.id}" data-kind="${r.kind}">Open</button></li>`).join("")}</ul>` : '<p class="small muted">No reports yet.</p>'}</div></div>`;
    $$("[data-ps]").forEach(s => s.onchange = () => api.patch(`/api/pro/saved-projects/${s.dataset.ps}`, { status: s.value }).then(() => toast("Updated", "success", 1500)).catch(handleError));
    $$("[data-view]").forEach(b => b.onclick = () => { const p = saved.find(x => x.id === +b.dataset.view); const m = modal({ title: p.title, wide: true, body: projectCard(p.data, 0) }); m.el.querySelector("[data-save]")?.remove(); });
    $$("[data-rep]").forEach(b => b.onclick = async () => {
      const rep = await api.get(`/api/pro/reports/${b.dataset.rep}`);
      const map = { project_recommendations: ["projects", renderProjects], career_gap: ["gap", renderGap], roadmap: ["roadmap", renderRoadmap], company_optimization: ["company", renderCompany] };
      const m = map[rep.kind]; if (!m) return toast("This report type opens in the optimizer.", "info");
      $$(".tab").forEach(x => x.classList.toggle("active", x.dataset.tab === m[0])); tab = m[0]; $("#run").classList.remove("hide"); m[1](rep);
    });
  } catch (e) { handleError(e); }
}
