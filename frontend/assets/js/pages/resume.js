import { api } from "../api.js";
import { $, esc, fmtDate, handleError, icon, initApp, loadingBlock, qs, setBusy, toast } from "../ui.js";

await initApp("Resume details");
const id = qs("id");
const root = $("#root");
root.innerHTML = loadingBlock("Loading resume…");

let r;
try { r = await api.get(`/api/resumes/${id}`); } catch (e) { handleError(e); root.innerHTML = ""; throw e; }
let skills = r.parsed.skills.map(s => s.name);
const p = r.parsed;

const entryRows = (list, kind) => list.map((e, i) => `
  <div class="card flat mb-s" data-kind="${kind}" data-i="${i}">
    <div class="grid g2"><div class="field"><label>${kind === "projects" ? "Project" : "Title"}</label><input type="text" data-f="title" value="${esc(e.title)}"></div>
    <div class="field"><label>${kind === "projects" ? "Tech / subtitle" : "Organization"}</label><input type="text" data-f="organization" value="${esc(e.organization)}"></div></div>
    <div class="grid g2"><div class="field"><label>Start</label><input type="text" data-f="start" value="${esc(e.start || "")}"></div>
    <div class="field"><label>End</label><input type="text" data-f="end" value="${esc(e.end || "")}"></div></div>
    <div class="field"><label>Bullets (one per line)</label><textarea data-f="bullets" rows="4">${esc((e.bullets || []).join("\n"))}</textarea></div>
  </div>`).join("") || '<p class="muted small">None detected.</p>';

root.innerHTML = `
  <div class="page-head"><div><h1>${esc(r.title)}</h1><p>${esc(r.original_filename)} · uploaded ${fmtDate(r.created_at)} ${r.user_corrected ? '· <span class="badge primary">edited by you</span>' : ""}</p></div>
    <div class="row"><button class="btn secondary" id="dl">${icon("download")} Original file</button><a class="btn" href="/analyze.html?resume=${r.id}">Analyze against a job</a></div></div>
  ${r.parse_warnings.length ? `<div class="alert warning mb">${icon("alert")}<div>${r.parse_warnings.map(esc).join("<br>")}</div></div>` : ""}
  <div class="grid g-2-1">
    <div class="stack">
      <div class="card"><div class="card-head"><h3>Contact & summary</h3><span class="small muted">Correct anything we got wrong</span></div>
        <div class="grid g2">
          <div class="field"><label>Name</label><input id="name" type="text" value="${esc(p.name || "")}"></div>
          <div class="field"><label>Headline</label><input id="headline" type="text" value="${esc(p.headline || "")}"></div>
          <div class="field"><label>E-mail</label><input id="email" type="text" value="${esc(p.email || "")}"></div>
          <div class="field"><label>Phone</label><input id="phone" type="text" value="${esc(p.phone || "")}"></div>
          <div class="field"><label>Location</label><input id="location" type="text" value="${esc(p.location || "")}"></div>
          <div class="field"><label>Links</label><input id="links" type="text" value="${esc(Object.values(p.links || {}).join(", "))}"></div>
        </div>
        <div class="field"><label>Professional summary</label><textarea id="summary" rows="3">${esc(p.summary || "")}</textarea></div>
      </div>
      <div class="card"><div class="card-head"><h3>Skills <span class="badge">${skills.length}</span></h3></div>
        <div class="chips" id="skillChips"></div>
        <div class="row mt-s"><input type="text" id="newSkill" placeholder="Add a skill you have (e.g. Docker)" style="max-width:320px"><button class="btn secondary sm" id="addSkill">${icon("plus")} Add</button></div>
        <p class="hint">Only list skills you genuinely have. Recognised names are normalised to our taxonomy (e.g. "reactjs" → React).</p>
      </div>
      <div class="card"><div class="card-head"><h3>Experience</h3></div><div id="experience">${entryRows(p.experience, "experience")}</div></div>
      <div class="card"><div class="card-head"><h3>Projects</h3></div><div id="projects">${entryRows(p.projects, "projects")}</div></div>
      <div class="row" style="justify-content:flex-end"><button class="btn lg" id="save">Save corrections</button></div>
    </div>
    <div class="stack">
      <div class="card"><h3>Detected job domain</h3>${p.domain ? `<p class="mb-s"><b>${esc(p.domain.label)}</b> <span class="badge primary">${esc(p.domain.group)}</span></p>
        ${p.domain.top.map(t => `<div class="meter-row" style="grid-template-columns:1fr 90px 44px"><span class="small">${esc(t.label)}</span><div class="bar"><span style="width:${Math.round(t.probability * 100)}%"></span></div><span class="val small">${Math.round(t.probability * 100)}%</span></div>`).join("")}
        <p class="hint">Predicted by the ${esc(p.domain.model)} classifier trained on ${esc(p.domain.trained_on)}. Projects in other domains
        (e.g. an agriculture app) can pull the top guess away from your field; check the top 3. This doesn't affect your ATS score.</p>` : '<p class="muted">Classifier unavailable.</p>'}</div>
      <div class="card"><h3>Education</h3>${p.education.length ? `<ul class="list-plain">${p.education.map(e => `<li><b>${esc(e.institution || e.degree)}</b><div class="small muted">${esc(e.degree || "")} ${e.end ? "· " + esc(e.end) : ""} ${e.gpa ? "· " + esc(e.gpa) : ""}</div></li>`).join("")}</ul>` : '<p class="muted small">None detected.</p>'}</div>
      <div class="card"><h3>Overview</h3><dl class="kv">
        <dt>Sections</dt><dd>${p.sections_found.map(esc).join(", ") || "none detected"}</dd>
        <dt>Experience</dt><dd>${p.total_experience_months ? (p.total_experience_months / 12).toFixed(1) + " years (dated roles)" : "No dated roles"}</dd>
        <dt>Highest degree</dt><dd>${esc((p.highest_degree || "—").replace("_", " "))}</dd>
        <dt>Words</dt><dd>${p.word_count}</dd>
        <dt>Bullets</dt><dd>${p.bullets.length}</dd></dl></div>
      ${p.achievements.length ? `<div class="card"><h3>Achievements</h3><ul>${p.achievements.map(a => `<li class="small">${esc(a)}</li>`).join("")}</ul></div>` : ""}
    </div>
  </div>`;

function drawSkills() {
  $("#skillChips").innerHTML = skills.map((s, i) => `<span class="chip neutral">${esc(s)}<button data-x="${i}" aria-label="Remove ${esc(s)}">×</button></span>`).join("") || '<span class="muted small">No skills.</span>';
  $("#skillChips").querySelectorAll("[data-x]").forEach(b => b.onclick = () => { skills.splice(+b.dataset.x, 1); drawSkills(); });
}
drawSkills();
const add = () => { const v = $("#newSkill").value.trim(); if (v && !skills.includes(v)) skills.push(v); $("#newSkill").value = ""; drawSkills(); };
$("#addSkill").onclick = add;
$("#newSkill").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); add(); } };
$("#dl").onclick = () => api.download(`/api/resumes/${r.id}/file`, r.original_filename).catch(handleError);

function readEntries(kind) {
  return [...document.querySelectorAll(`[data-kind="${kind}"]`)].map((el, i) => {
    const orig = p[kind][i] || {};
    const f = name => el.querySelector(`[data-f="${name}"]`).value.trim();
    return { ...orig, title: f("title"), organization: f("organization"), start: f("start") || null, end: f("end") || null,
      bullets: f("bullets").split("\n").map(s => s.trim()).filter(Boolean) };
  });
}

$("#save").onclick = async () => {
  const btn = $("#save");
  setBusy(btn, true, "Saving…");
  const links = {};
  $("#links").value.split(",").map(s => s.trim()).filter(Boolean).forEach((l, i) => {
    links[/linkedin/i.test(l) ? "linkedin" : /github/i.test(l) ? "github" : i ? `link${i}` : "portfolio"] = l;
  });
  try {
    await api.put(`/api/resumes/${r.id}`, { name: $("#name").value, headline: $("#headline").value, email: $("#email").value,
      phone: $("#phone").value, location: $("#location").value, summary: $("#summary").value, links, skills,
      experience: readEntries("experience"), projects: readEntries("projects") });
    toast("Corrections saved. Future analyses use your edited skills.", "success");
  } catch (e) { handleError(e); }
  setBusy(btn, false);
};
