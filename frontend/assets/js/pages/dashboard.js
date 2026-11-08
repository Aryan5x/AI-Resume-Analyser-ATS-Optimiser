import { api } from "../api.js";
import { barChart, donut, lineChart } from "../charts.js";
import { $, emptyState, esc, fmtDate, fmtDateTime, handleError, icon, initApp, lockedCard, scoreClass } from "../ui.js";

// neutral steps for the stages in progress; colour only where it means something
const STAGE_COLORS = { saved: "var(--surface-3)", applied: "var(--muted)", assessment: "var(--text-2)", interview: "var(--primary)", offer: "var(--success)", rejected: "var(--danger)" };

const user = await initApp("Dashboard");
$("#greeting").textContent = new Date().toLocaleDateString(undefined, { month: "long", year: "numeric" });
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const chips = (items, cls) => items.length ? `<div class="chips">${items.map(s => `<span class="chip ${cls}">${esc(s)}</span>`).join("")}</div>`
  : '<span class="small muted">None</span>';

// ---------- latest analysis: score, rating scale, matched / missing, and a marked-up mini sheet ----------
function latestPanel(a) {
  const score = Math.round(a.ats.overall);
  const req = a.skills.required;
  const matched = (req.matched.length ? req.matched : a.keywords.found).slice(0, 6);
  const missing = (req.missing.length ? req.missing : a.keywords.missing).slice(0, 5);
  const pos = Math.max(1, Math.min(99, score));
  const name = user.full_name || user.email.split("@")[0];
  return `
    <div>
      <div class="row between"><span class="kicker">Latest analysis · ${fmtDate(a.created_at)}</span>
        <span class="kicker">semantic match ${Math.round(a.semantic.score ?? 0)}</span></div>
      <h2 class="latest-title">${esc(a.job.title || "Untitled role")}${a.job.company ? ` <span>· ${esc(a.job.company)}</span>` : ""}</h2>
      <div class="latest-score"><span class="big">${score}</span>
        <div class="meta"><span class="badge ${scoreClass(score)}">${esc(a.ats.rating)}</span><span class="small">estimated ATS score</span></div></div>
      <div class="ruler" aria-hidden="true"><div class="bands"><i></i><i></i><i></i><i></i></div>
        <span class="marker" style="left:${pos}%"></span>
        <div class="labels"><span>low</span><span>fair 50</span><span>good 65</span><span>excellent 80</span></div></div>
      <div class="latest-skills">
        <div><div class="small muted">${req.matched.length ? "Matched skills" : "Keywords you have"}</div>${chips(matched, "match")}</div>
        <div><div class="small muted">${req.missing.length ? "Missing skills" : "Keywords to add"}</div>${chips(missing, "miss")}</div>
      </div>
      <div class="row mt"><a class="btn" href="/analysis.html?id=${a.id}">Open report</a>
        <a class="btn secondary" href="/optimizer.html?resume=${a.resume_id}&analysis=${a.id}">${icon("wand")} Improve bullets</a></div>
    </div>
    <div class="latest-side" aria-hidden="true">
      <div class="mini-sheet">
        <span class="pen">${score}</span>
        <div class="nm">${esc(name)}</div>
        <div class="ln" style="width:62%"></div>
        <div class="h">Experience</div>
        <div class="ln"></div><div class="ln" style="width:86%"></div><div class="ln" style="width:92%"></div><div class="ln" style="width:64%"></div>
        <div class="h">Skills</div>
        <div class="words">${matched.slice(0, 5).map(s => `<span class="on">${esc(s)}</span>`).join("")}${missing.slice(0, 2).map(s => `<span class="add">+ ${esc(s)}</span>`).join("")}</div>
      </div>
    </div>`;
}

function emptyLatest() {
  return `<div style="grid-column:1/-1">${emptyState("target", "No analyses yet",
    "Compare a resume with a job description to see your score, matched skills and gaps here.",
    '<a class="btn" href="/analyze.html">Start an analysis</a>')}</div>`;
}

// ---------- progress: the five steps from upload to interview ----------
function progressCard(s) {
  const steps = [
    { done: s.resumes > 0, t: "Upload a resume", d: s.resumes ? plural(s.resumes, "resume") + " uploaded" : "PDF or DOCX", href: "/upload.html", cta: "Upload" },
    { done: s.analyses > 0, t: "Compare with a job", d: s.analyses ? `best score ${Math.round(s.best_ats)}` : "paste a job description", href: "/analyze.html", cta: "Analyze" },
    { done: s.versions > 0, t: "Save a tailored version", d: s.versions ? plural(s.versions, "version") : "rewrite bullets for one job", href: "/optimizer.html", cta: "Tailor" },
    { done: s.applications > 0, t: "Track an application", d: s.applications ? plural(s.applications, "application") : "keep every job in one place", href: "/applications.html", cta: "Add" },
    { done: s.interviews_or_offers > 0, t: "Reach an interview", d: s.interviews_or_offers ? `${s.interviews_or_offers} at interview or offer` : "the goal", href: "/applications.html", cta: "Open" },
  ];
  const done = steps.filter(x => x.done).length, next = steps.findIndex(x => !x.done);
  return `<div class="card-head" style="margin-bottom:12px"><h3>Your progress</h3><span class="kicker">${done} of ${steps.length} done</span></div>
    <div class="bar"><span style="width:${100 * done / steps.length}%"></span></div>
    <ol class="checklist">${steps.map((x, i) => `<li class="${x.done ? "done" : i === next ? "next" : ""}"><span class="tick"></span>
      <div><b>${x.t}</b><span class="d">${esc(x.d)}</span></div>
      ${i === next ? `<a href="${x.href}">${x.cta} ${icon("arrow")}</a>` : "<span></span>"}</li>`).join("")}</ol>`;
}

try {
  const [a, hist] = await Promise.all([api.get("/api/dashboard/analytics"), api.get("/api/analysis/history")]);
  const s = a.stats;

  $("#bannerText").textContent = s.analyses ? `${plural(s.analyses, "analysis", "analyses")} so far${s.best_ats != null ? ` · best score ${Math.round(s.best_ats)}` : ""}`
    : "Upload a resume and compare it with a job description to get your first ATS estimate";
  $("#progress").innerHTML = progressCard(s);

  const tile = (tint, label, value, sub) => `<div class="tile ${tint}"><span class="label">${label}</span><span class="value">${value ?? "—"}</span><span class="sub">${sub}</span></div>`;
  $("#stats").innerHTML =
    tile("blue", "Latest ATS score", s.latest_ats != null ? Math.round(s.latest_ats) : "—", s.best_ats != null ? `best ${Math.round(s.best_ats)} · average ${Math.round(s.avg_ats)}` : "no analyses yet") +
    tile("yellow", "Analyses", s.analyses, `${plural(s.resumes, "resume")} · ${plural(s.versions, "version")}`) +
    tile("mint", "Applications", s.applications, `${s.interviews_or_offers} at interview or offer`) +
    tile("peach", "Upcoming interviews", s.upcoming_interviews, "from the tracker");

  if (hist.items.length) {
    try { $("#latest").innerHTML = latestPanel(await api.get(`/api/analysis/${hist.items[0].id}`)); }
    catch { $("#latest").innerHTML = emptyLatest(); }
  } else $("#latest").innerHTML = emptyLatest();

  if (a.trend.length) {
    lineChart($("#trend"), [{ name: "ATS score", color: "var(--primary)", area: true, values: a.trend.map(t => t.ats_score) },
      { name: "3-run moving average", color: "var(--muted)", dashed: true, values: a.trend.map(t => t.moving_avg_3) }],
      { labels: a.trend.map(t => fmtDate(t.created_at).replace(/, \d{4}$/, "")), guides: [{ value: 65, label: "good 65" }] });
    $("#trendNote").textContent = a.tier === "pro" ? `last ${plural(a.trend.length, "analysis", "analyses")}` : "last 5 · Pro shows 20";
  } else {
    $("#trend").innerHTML = emptyState("chart", "No trend yet", "Each analysis adds a point here.", '<a class="btn secondary" href="/analyze.html">Start an analysis</a>');
  }

  const total = a.funnel.reduce((x, f) => x + f.total, 0);
  if (total) donut($("#funnel"), a.funnel.map(f => ({ label: f.status[0].toUpperCase() + f.status.slice(1), value: f.total, color: STAGE_COLORS[f.status] })), { centerLabel: "applications" });
  else $("#funnel").innerHTML = emptyState("briefcase", "No applications tracked", "Add the jobs you apply to and follow each one from saved to offer.", '<a class="btn secondary" href="/applications.html">Add application</a>');

  $("#recent").innerHTML = hist.items.length ? `<ul class="list-plain">${hist.items.slice(0, 6).map(h => `
      <li class="row between"><div><a href="/analysis.html?id=${h.id}"><b style="font-weight:500">${esc(h.job_title || "Untitled role")}</b></a>
        <div class="small muted">${h.company ? esc(h.company) + " · " : ""}${fmtDate(h.created_at)}</div></div>
        <span class="badge ${scoreClass(h.ats_score)}">${Math.round(h.ats_score)} · ${esc(h.rating)}</span></li>`).join("")}</ul>
      ${hist.hidden ? `<p class="small muted mt-s">${hist.hidden} older analyses are hidden on the Free plan. <a href="/pricing.html">Upgrade</a> to see full history.</p>` : ""}`
    : emptyState("target", "Nothing here yet", "Your analyses will appear here.");

  $("#upcoming").innerHTML = a.upcoming.length ? `<ul class="list-plain">${a.upcoming.map(u => `
      <li><b style="font-weight:500">${esc(u.company)}</b> · ${esc(u.job_title)}<div class="small muted">${esc(u.round_name)} · ${fmtDateTime(u.scheduled_at)}</div></li>`).join("")}</ul>`
    : emptyState("briefcase", "No interviews scheduled", "Add interview dates in the application tracker and they'll show up here.");

  if (a.tier === "pro") {
    $("#proRow").innerHTML = `<div class="card"><div class="card-head"><h3>Most frequently missing skills</h3><span class="badge pro">Pro</span></div><div id="missing"></div></div>
      <div class="card"><div class="card-head"><h3>Average score by component</h3><span class="badge pro">Pro</span></div><div id="components"></div></div>`;
    barChart($("#missing"), (a.top_missing_skills || []).map(m => ({ label: m.skill, value: m.times_missing })), { horizontal: true, color: "var(--ink-peach)", valueSuffix: "×" });
    barChart($("#components"), (a.component_averages || []).map(c => ({ label: c.label, value: c.average })), { horizontal: true, max: 100 });
  } else {
    $("#proRow").innerHTML = lockedCard("Advanced analytics", "See which skills you miss most often and how each score component trends.") +
      lockedCard("Career assistant", "Project ideas and a roadmap for the company and role you want.");
  }
  $("#source").textContent = { plpgsql_functions: "Statistics computed in PostgreSQL by PL/pgSQL functions (sp_dashboard_stats, sp_application_funnel, sp_score_trend).",
    mysql_stored_procedures: "Statistics computed by MySQL stored procedures (sp_dashboard_stats, sp_application_funnel, sp_score_trend)." }[a.source] || "";
} catch (e) { handleError(e); }
