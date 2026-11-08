import { api } from "../api.js";
import { radar, scoreRing } from "../charts.js";
import { $, esc, fmtDateTime, handleError, icon, initApp, loadingBlock, lockedCard, qs, scoreClass, scoreColor } from "../ui.js";

await initApp("Analysis results");
const root = $("#root");
root.innerHTML = loadingBlock("Loading analysis…");
let a;
try { a = await api.get(`/api/analysis/${qs("id")}`); } catch (e) { handleError(e); root.innerHTML = ""; throw e; }

const chips = (items, cls) => items.length ? `<div class="chips">${items.map(s => `<span class="chip ${cls}">${esc(s)}</span>`).join("")}</div>` : '<span class="small muted">None</span>';
const pct = v => v == null ? "—" : `${Math.round(v)}`;
const req = a.skills.required, pref = a.skills.preferred;
const reqTotal = req.matched.length + req.missing.length, prefTotal = pref.matched.length + pref.missing.length;
const barCls = v => v == null ? "" : v >= 75 ? "success" : v >= 50 ? "" : v >= 35 ? "warning" : "danger";

root.innerHTML = `
<div class="page-head"><div><h1>${esc(a.job.title || "Untitled role")}${a.job.company ? ` <span class="muted">· ${esc(a.job.company)}</span>` : ""}</h1>
  <p>Analyzed ${fmtDateTime(a.created_at)} · semantic model: <span class="mono">${esc(a.semantic.method)}</span> · ${a.timing_ms ?? "?"} ms</p></div>
  <div class="row"><a class="btn secondary" href="/optimizer.html?resume=${a.resume_id}&analysis=${a.id}">${icon("wand")} Improve bullets</a>
  <a class="btn secondary" href="/applications.html?new=1&analysis=${a.id}&title=${encodeURIComponent(a.job.title || "")}&company=${encodeURIComponent(a.job.company || "")}">${icon("briefcase")} Track application</a>
  <a class="btn" href="/analyze.html?resume=${a.resume_id}">New analysis</a></div></div>

<div class="grid g-1-2">
  <div class="card score-panel" style="display:flex;flex-direction:column;align-items:center;text-align:center">
    <div id="ring"></div>
    <span class="badge ${scoreClass(a.ats.overall)} mt-s">${esc(a.ats.rating)}</span>
    <p class="small text-2 mt">${a.ats.overall >= 65 ? "Strong alignment with this job. Polish the gaps below before applying." :
      a.ats.overall >= 50 ? "Partial match. Closing the high-priority gaps below will help the most." :
      "Low match for this role as written. Focus on the required skills and keywords below."}</p>
    <div class="disclaimer" style="text-align:left">${esc(a.ats.disclaimer)}</div>
  </div>
  <div class="card"><div class="card-head"><h3>Score breakdown</h3><span class="small muted">weights re-normalised when a component doesn't apply</span></div>
    ${a.ats.breakdown.map(b => `<div class="meter-row" title="${esc(b.explanation)}">
      <div><div style="font-weight:500">${esc(b.label)}</div><div class="small muted">${b.applicable ? `weight ${Math.round(b.effective_weight * 100)}%` : "not applicable"}</div></div>
      <div><div class="bar ${barCls(b.score)}"><span style="width:${b.score ?? 0}%"></span></div><div class="small text-2 mt-s">${esc(b.explanation)}</div></div>
      <div class="val" style="color:${scoreColor(b.score)}">${pct(b.score)}</div></div>`).join("")}
  </div>
</div>

<div class="grid g3 mt">
  <div class="tile mint"><span class="label">Required skills</span><span class="value">${req.matched.length}<small> / ${reqTotal}</small></span><div class="bar"><span style="width:${reqTotal ? 100 * req.matched.length / reqTotal : 0}%"></span></div></div>
  <div class="tile blue"><span class="label">Semantic similarity</span><span class="value">${pct(a.semantic.score)}<small> / 100</small></span><span class="sub">meaning-level match, calibrated</span></div>
  <div class="tile yellow"><span class="label">Keyword coverage</span><span class="value">${a.keywords.found.length}<small> / ${a.keywords.found.length + a.keywords.missing.length}</small></span><span class="sub">important TF-IDF terms from the job ad</span></div>
</div>

<div class="grid g2 mt">
  <div class="card"><div class="card-head"><h3>Required skills</h3><span class="badge ${req.missing.length ? "danger" : "success"}">${req.missing.length} missing</span></div>
    <div class="small muted mb-s">Matched</div>${chips(req.matched, "match")}
    <div class="small muted mb-s mt">Missing</div>${chips(req.missing, "miss")}
    ${req.partial.length ? `<div class="small muted mb-s mt">Implied (full credit) or related (half credit)</div><div class="chips">${req.partial.map(p => p.implied
      ? `<span class="chip match" title="Listing ${esc(p.have[0])} demonstrates ${esc(p.required)}">${esc(p.have[0])} ⇒ ${esc(p.required)}</span>`
      : `<span class="chip partial" title="Related skill, half credit">${esc(p.have.join(", "))} ≈ ${esc(p.required)}</span>`).join("")}</div>` : ""}
  </div>
  <div class="card"><div class="card-head"><h3>Preferred skills</h3><span class="badge">${pref.matched.length} / ${prefTotal}</span></div>
    ${prefTotal ? `<div class="small muted mb-s">Matched</div>${chips(pref.matched, "match")}<div class="small muted mb-s mt">Missing</div>${chips(pref.missing, "miss")}` : '<p class="small muted">The job description lists no separate nice-to-have skills.</p>'}
    ${a.skills.jd_soft_skills.length ? `<div class="small muted mb-s mt">Soft skills mentioned in the job</div>${chips(a.skills.jd_soft_skills, "neutral")}` : ""}
  </div>
</div>

<div class="grid g2 mt">
  <div class="card"><div class="card-head"><h3>Keywords</h3></div>
    <div class="small muted mb-s">Found in your resume</div>${chips(a.keywords.found, "match")}
    <div class="small muted mb-s mt">Missing from your resume</div>${chips(a.keywords.missing, "miss")}
    <p class="hint">Use the employer's wording only where it truthfully describes your experience.</p></div>
  <div class="card"><div class="card-head"><h3>Experience & education</h3></div>
    <dl class="kv">
      <dt>Experience score</dt><dd><b>${pct(a.experience.score)}</b></dd>
      <dt>Years required</dt><dd>${a.experience.required_years != null ? a.experience.required_years + "+" : "not stated"}</dd>
      <dt>Years detected</dt><dd>${a.experience.resume_years} (from dated roles)</dd>
      <dt>Relevance</dt><dd>${a.experience.semantic_relevance != null ? Math.round(a.experience.semantic_relevance * 100) + " / 100 similarity of your experience & projects to the responsibilities" : "—"}</dd>
      <dt>Education</dt><dd>${esc(a.education.message)}</dd>
    </dl></div>
</div>

<div class="card mt"><div class="card-head"><h3>Prioritised suggestions</h3><span class="badge">${a.suggestions.length}</span></div>
  ${a.suggestions.length ? `<ul class="list-plain">${a.suggestions.map(s => `<li><div class="row"><span class="prio ${s.priority}"></span><b>${esc(s.title)}</b><span class="badge">${esc(s.category)}</span></div>
    <div class="small text-2 mt-s">${esc(s.detail)}</div></li>`).join("")}</ul>` : '<p class="muted">No issues found. Nice work.</p>'}
</div>

<div class="grid g2 mt">
  <div class="card"><div class="card-head"><h3>Resume structure</h3><span class="badge ${scoreClass(a.structure.score * 100)}">${Math.round(a.structure.score * 100)}</span></div>
    <ul class="list-plain">${a.structure.checks.map(c => `<li class="row"><span style="color:${c.passed ? "var(--success)" : "var(--danger)"}">${icon(c.passed ? "check" : "x")}</span>
      <div><b>${esc(c.label)}</b><div class="small muted">${esc(c.detail)}</div></div></li>`).join("")}</ul></div>
  <div class="card"><div class="card-head"><h3>Detected domain</h3></div>
    ${a.domain ? `<p><b>${esc(a.domain.label)}</b> <span class="badge primary">${esc(a.domain.group)}</span></p>
      ${a.domain.top.map(t => `<div class="meter-row" style="grid-template-columns:1fr 100px 44px"><span class="small">${esc(t.label)}</span><div class="bar"><span style="width:${Math.round(t.probability * 100)}%"></span></div><span class="val small">${Math.round(t.probability * 100)}%</span></div>`).join("")}
      <p class="hint">${esc(a.domain.model)} classifier · ${esc(a.domain.trained_on)}. Informational only (not part of the score);
      projects from other industries can pull the top guess away from your field.</p>` : "<p class='muted'>Unavailable</p>"}
    <div id="radarBox" class="mt"></div></div>
</div>

<div id="proSection" class="mt"></div>`;

scoreRing($("#ring"), a.ats.overall, "Estimated ATS score");
radar($("#radarBox"), a.ats.breakdown.filter(b => b.applicable).map(b => ({ label: b.label, value: Math.round(b.score) })));

if (a.tier === "pro") {
  const f = a.fit_prediction;
  $("#proSection").innerHTML = `<div class="grid g-1-2">
    <div class="card"><div class="card-head"><h3>ML fit prediction</h3><span class="badge pro">Pro</span></div>
      ${f ? `<p style="font-size:22px;font-weight:500;margin:0">${esc(f.label)}</p>
      ${Object.entries(f.probabilities).map(([k, v]) => `<div class="meter-row" style="grid-template-columns:110px 1fr 44px"><span class="small">${esc(k)}</span><div class="bar ${k === "Good Fit" ? "success" : k === "No Fit" ? "danger" : "warning"}"><span style="width:${Math.round(v * 100)}%"></span></div><span class="val small">${Math.round(v * 100)}%</span></div>`).join("")}
      <p class="hint">${esc(f.model)} · ${esc(f.note)}</p>` : '<p class="muted">Fit model unavailable.</p>'}
      ${a.semantic.raw ? `<hr><div class="small muted mb-s">Raw similarity by method</div><dl class="kv">${Object.entries(a.semantic.raw).map(([k, v]) => `<dt>${esc(k)}</dt><dd class="mono">${v}</dd>`).join("")}</dl>` : ""}
    </div>
    <div class="card"><div class="card-head"><h3>Requirement-by-requirement evidence</h3><span class="badge pro">Pro</span></div>
      <p class="small muted">For each requirement, the resume sentence that matches it best (Sentence-Transformer cosine similarity).</p>
      ${(a.evidence || []).length ? a.evidence.map(e => `<div class="evidence ${e.strength}"><div class="small"><b>Requirement:</b> ${esc(e.requirement)}</div>
        <div class="small text-2 mt-s"><b>Best evidence (${e.strength}, ${Math.round(e.raw * 100)}):</b> ${esc(e.evidence)}</div></div>`).join("") : '<p class="muted small">No requirement sentences detected.</p>'}
    </div></div>`;
} else {
  $("#proSection").innerHTML = `<div class="grid g2">${lockedCard("ML fit prediction", "A classifier trained on labelled resume/job pairs predicts No / Potential / Good Fit.")}
    ${lockedCard("Requirement-by-requirement evidence", "See which line of your resume backs up each requirement, and which requirements have no evidence.")}</div>`;
}
