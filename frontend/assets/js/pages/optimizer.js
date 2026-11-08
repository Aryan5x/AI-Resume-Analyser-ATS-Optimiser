import { api } from "../api.js";
import { $, $$, esc, fmtDate, handleError, icon, initApp, isPro, loadingBlock, modal, qs, resumeOptions, setBusy, toast, upgradeModal, navigate } from "../ui.js";

await initApp("Resume optimizer");
$("#wsIcon").innerHTML = icon("wand");
const resumes = await resumeOptions($("#resume"), qs("resume"));
let resume = null;
// accepted edits: { "<entryKind>-<i>-<j>": newText }
let accepted = {};

$$(".tab").forEach(t => t.onclick = () => {
  $$(".tab").forEach(x => x.classList.toggle("active", x === t));
  $("#tab-bullets").classList.toggle("hide", t.dataset.tab !== "bullets");
  $("#tab-full").classList.toggle("hide", t.dataset.tab !== "full");
  if (t.dataset.tab === "full" && !isPro()) upgradeModal({ message: "AI resume tailoring rewrites your summary, every bullet and your skills order for a target job, with before/after review." });
});

async function quota() {
  try {
    const s = await api.get("/api/subscriptions/current");
    const q = s.entitlements.ai_rewrites_per_month;
    $("#quota").textContent = q.value == null ? "Unlimited rewrites" : `${q.used_this_month}/${q.value} free rewrites used`;
  } catch { /* ignore */ }
}

async function loadResume() {
  if (!$("#resume").value) return;
  accepted = {};
  resume = await api.get(`/api/resumes/${$("#resume").value}`);
  const hist = await api.get("/api/analysis/history");
  const mine = hist.items.filter(h => h.resume_id === resume.id);
  $("#analysis").innerHTML = `<option value="">No job (general improvement)</option>` +
    mine.map(h => `<option value="${h.id}" ${String(h.id) === qs("analysis") ? "selected" : ""}>${esc(h.job_title || "Untitled")} · ${Math.round(h.ats_score)} · ${fmtDate(h.created_at)}</option>`).join("");
  const groups = [["experience", "Experience"], ["projects", "Projects"]];
  $("#bullets").innerHTML = groups.map(([k, label]) => resume.parsed[k].length ? `<div><div class="small muted mb-s" style="font-weight:500">${label}</div>
    ${resume.parsed[k].map((e, i) => `<div class="mb-s"><b class="small">${esc(e.title)}</b>${e.bullets.map((b, j) => `
      <div class="card flat" style="padding:10px 12px;margin-top:6px;cursor:pointer" data-key="${k}-${i}-${j}" data-text="${esc(b)}"><span class="small">${esc(b)}</span></div>`).join("")}</div>`).join("")}</div>` : "").join("")
    || '<p class="muted small">No bullets were detected. Paste one below.</p>';
  $$("[data-key]").forEach(el => el.onclick = () => rewrite(el.dataset.text, el.dataset.key, el));
  if (!$("#tRole").value) $("#tRole").value = resume.parsed.domain?.label || "";
}

async function rewrite(text, key, el) {
  $$("[data-key]").forEach(x => x.style.borderColor = "");
  if (el) el.style.borderColor = "var(--primary)";
  $("#workspace").innerHTML = `<div class="card">${loadingBlock("Generating safe alternatives…")}</div>`;
  try {
    const res = await api.post("/api/optimizer/rewrite", { bullet: text, resume_id: resume.id, analysis_id: $("#analysis").value ? +$("#analysis").value : null });
    quota();
    renderAlternatives(res, key);
  } catch (e) { handleError(e); $("#workspace").innerHTML = ""; }
}

function renderAlternatives(res, key) {
  const prov = res.provider.provider === "rule_based" ? `<span class="badge">Rule-based rewriting${res.provider.reason ? "" : ""}</span>` : `<span class="badge pro">${esc(res.provider.provider)} · ${esc(res.provider.model)}</span>`;
  $("#workspace").innerHTML = `
    ${res.notice ? `<div class="alert warning">${icon("alert")}<div>${esc(res.notice)}</div></div>` : ""}
    <div class="card"><div class="card-head"><h3>Suggestions</h3>${prov}</div>
      ${res.alternatives.map((alt, i) => `<div class="compare mb">
        <div class="side before"><div class="tag">Original</div><div class="small">${esc(res.original)}</div></div>
        <div class="side"><div class="tag">Suggestion ${i + 1}</div><textarea class="small" rows="3" data-alt="${i}">${esc(alt.text)}</textarea>
          <div class="small muted mt-s">${esc(alt.rationale)}</div>
          ${alt.keywords_used.length ? `<div class="chips mt-s">${alt.keywords_used.map(k => `<span class="chip match">${esc(k)}</span>`).join("")}</div>` : ""}
          <div class="row mt-s"><button class="btn sm success" data-accept="${i}">${icon("check")} Accept</button><button class="btn sm ghost" data-reject="${i}">Reject</button></div></div></div>`).join("")
      || '<p class="muted">No safe alternative was produced. The bullet may already be strong.</p>'}
    </div>
    ${res.rejected.length ? `<div class="card"><h4>Blocked by the fabrication guard (${res.rejected.length})</h4>
      ${res.rejected.map(r => `<div class="evidence weak"><div class="small">${esc(r.text)}</div><div class="small" style="color:var(--danger)">${r.issues.map(esc).join("; ")}</div></div>`).join("")}</div>` : ""}
    <div class="card"><div class="row between"><span class="small text-2"><b>${Object.keys(accepted).length}</b> accepted edit(s) for this resume</span>
      <button class="btn sm" id="saveVersion" ${Object.keys(accepted).length ? "" : "disabled"}>Save as new version</button></div></div>`;
  $$("[data-accept]").forEach(b => b.onclick = () => {
    const text = $(`[data-alt="${b.dataset.accept}"]`).value.trim();
    if (key) { accepted[key] = text; const el = $(`[data-key="${key}"]`); if (el) { el.querySelector("span").textContent = text; el.style.background = "var(--success-50)"; } }
    else navigator.clipboard?.writeText(text);
    toast(key ? "Edit accepted. Save a version when you're done." : "Copied to clipboard", "success");
    b.closest(".compare").style.opacity = ".55";
    $("#saveVersion").disabled = !Object.keys(accepted).length;
  });
  $$("[data-reject]").forEach(b => b.onclick = () => b.closest(".compare").remove());
  $("#saveVersion").onclick = saveVersionDialog;
}

function applyAccepted(doc) {
  const sections = { experience: "Experience", projects: "Projects" };
  for (const [key, text] of Object.entries(accepted)) {
    const [kind, i, j] = key.split("-");
    const sec = doc.sections.find(s => s.heading === sections[kind]);
    if (sec?.items?.[+i]?.bullets?.[+j] !== undefined) sec.items[+i].bullets[+j] = text;
  }
  return doc;
}

async function saveVersionDialog(prefillDoc = null) {
  const m = modal({ title: "Save optimized version", body: `
    <div class="field"><label>Version name</label><input id="vName" type="text" maxlength="200" placeholder="e.g. Google – ML Engineer"></div>
    <div class="grid g2"><div class="field"><label>Target company</label><input id="vCompany" type="text"></div>
    <div class="field"><label>Target role</label><input id="vRole" type="text"></div></div>`,
    actions: [{ label: "Cancel" }, { label: "Save version", close: false, onClick: async (close, btn) => {
      const name = $("#vName").value.trim();
      if (!name) { toast("Give the version a name.", "error"); return false; }
      setBusy(btn, true, "Saving…");
      try {
        const doc = prefillDoc || applyAccepted(await api.get(`/api/optimizer/template/${resume.id}`));
        const v = await api.post("/api/optimizer/save-version", { resume_id: resume.id, name, target_company: $("#vCompany").value.trim() || null,
          target_role: $("#vRole").value.trim() || null, content: doc, source: prefillDoc ? "ai" : "optimizer",
          analysis_id: $("#analysis").value ? +$("#analysis").value : null });
        close(); toast("Version saved", "success");
        setTimeout(() => navigate(`/versions.html?id=${v.id}`), 600);
      } catch (e) { setBusy(btn, false); handleError(e); }
      return false;
    } }] });
  return m;
}

$("#rewriteCustom").onclick = () => {
  const t = $("#custom").value.trim();
  if (t.length < 5) return toast("Paste a bullet first.", "error");
  rewrite(t, null, null);
};
$("#resume").onchange = loadResume;

// ------------------------------------------------------------ Pro: full tailoring
$("#runFull").onclick = async () => {
  if (!isPro()) return upgradeModal({ message: "AI resume tailoring is a Pro feature." });
  if (!$("#tRole").value.trim()) return toast("Enter a target role.", "error");
  const btn = $("#runFull");
  setBusy(btn, true, "Tailoring…");
  $("#fullResult").innerHTML = `<div class="card">${loadingBlock("Rewriting summary, bullets and skills, then checking every edit with the fabrication guard…")}</div>`;
  try {
    const res = await api.post("/api/pro/resume-optimization", { resume_id: resume.id, target_role: $("#tRole").value.trim(),
      target_company: $("#tCompany").value.trim() || null, job_description: $("#tJD").value.trim() || null });
    renderFull(res);
  } catch (e) { handleError(e); $("#fullResult").innerHTML = ""; }
  setBusy(btn, false);
};

function renderFull(res) {
  const ed = res.edits, doc = res.document;
  const decisions = {};
  $("#fullResult").innerHTML = `
    ${ed.notice ? `<div class="alert warning">${icon("alert")}<div>${esc(ed.notice)}</div></div>` : ""}
    <div class="alert info">${icon("info")}<div>${esc(ed.policy)} Provider: <b>${esc(ed.provider.provider)}</b>.</div></div>
    <div class="card"><h3>Professional summary</h3>
      <div class="compare"><div class="side before"><div class="tag">Before</div><div class="small">${esc(ed.summary.original || "(no summary)")}</div></div>
      <div class="side"><div class="tag">After</div><textarea id="newSummary" rows="4" class="small">${esc(ed.summary.suggested)}</textarea>
      ${ed.summary.issues.length ? `<div class="small" style="color:var(--danger)">${ed.summary.issues.map(esc).join("; ")}</div>` : ""}</div></div></div>
    <div class="card"><div class="card-head"><h3>Bullets (${ed.bullets.length})</h3><div class="row"><button class="btn sm secondary" id="acceptAll">Accept all</button></div></div>
      ${ed.bullets.map((b, i) => `<div class="compare mb" data-row="${i}"><div class="side before"><div class="tag">${esc(b.entry)}</div><div class="small">${esc(b.text)}</div></div>
        <div class="side"><div class="tag">Suggested</div><textarea rows="3" class="small" data-b="${i}">${esc(b.suggested)}</textarea><div class="small muted">${esc(b.rationale)}</div>
        <div class="row mt-s"><button class="btn sm success" data-acc="${i}">Accept</button><button class="btn sm ghost" data-rej="${i}">Reject</button><span class="small muted" data-st="${i}"></span></div></div></div>`).join("") || '<p class="muted">No bullet changes suggested.</p>'}
      ${ed.rejected.length ? `<h4>Blocked by the fabrication guard</h4>${ed.rejected.map(r => `<div class="evidence weak small">${esc(r.suggested)}<br><span style="color:var(--danger)">${r.issues.map(esc).join("; ")}</span></div>`).join("")}` : ""}
    </div>
    <div class="card"><h3>Skills order</h3><div class="compare"><div class="side before"><div class="tag">Before</div><div class="small">${ed.skills.original.map(esc).join(", ")}</div></div>
      <div class="side"><div class="tag">After (job-relevant first)</div><div class="small">${ed.skills.suggested.map(esc).join(", ")}</div></div></div></div>
    ${ed.recommendations.length ? `<div class="card"><h3>Things you could add (only if true)</h3><ul class="small text-2">${ed.recommendations.map(r => `<li>${esc(r)}</li>`).join("")}</ul></div>` : ""}
    <div class="row" style="justify-content:flex-end"><button class="btn lg pro" id="saveTailored">Save tailored version</button></div>`;
  const mark = (i, v) => { decisions[i] = v; $(`[data-st="${i}"]`).textContent = v ? "accepted" : "rejected"; $(`[data-row="${i}"]`).style.opacity = v ? "1" : ".5"; };
  $$("[data-acc]").forEach(b => b.onclick = () => mark(+b.dataset.acc, true));
  $$("[data-rej]").forEach(b => b.onclick = () => mark(+b.dataset.rej, false));
  $("#acceptAll").onclick = () => ed.bullets.forEach((_, i) => mark(i, true));
  $("#saveTailored").onclick = () => {
    const d = structuredClone(doc);
    const summary = $("#newSummary").value.trim();
    if (summary) { const s = d.sections.find(x => x.heading === "Summary"); if (s) s.text = summary; else d.sections.unshift({ heading: "Summary", text: summary }); }
    const order = ed.skills.suggested, skillsSec = d.sections.find(s => s.heading === "Technical Skills");
    if (skillsSec) skillsSec.skills.forEach(c => c.skills.sort((a, b) => (order.indexOf(a) + 999 * (order.indexOf(a) < 0)) - (order.indexOf(b) + 999 * (order.indexOf(b) < 0))));
    ed.bullets.forEach((b, i) => {
      if (!decisions[i]) return;
      const [kind, ei, bj] = b.id.split("-");
      const sec = d.sections.find(s => s.heading === (kind === "experience" ? "Experience" : "Projects"));
      if (sec?.items?.[+ei]) sec.items[+ei].bullets[+bj] = $(`[data-b="${i}"]`).value.trim();
    });
    saveVersionDialog(d);
  };
}

if (resumes.length) { await loadResume(); quota(); }
