import { motion } from "motion/react";
import { useEffect, useState } from "react";
import { BarChart, Donut, LineChart } from "../components/Charts.jsx";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import { Bar, Chips, CountUp, EASE_OUT, EmptyState, LockedCard, Rise, Skeleton, Tile } from "../components/UI.jsx";
import { api } from "../lib/api.js";
import { fmtDate, fmtDateTime, plural, scoreClass } from "../lib/format.js";
import { useSession } from "../lib/session.jsx";
import { handleError } from "../lib/ui-store.jsx";

// neutral steps for stages in progress; colour only where it means something
const STAGE_COLORS = { saved: "var(--surface-3)", applied: "var(--muted)", assessment: "var(--text-2)", interview: "var(--primary)", offer: "var(--success)", rejected: "var(--danger)" };

function LatestPanel({ a, name }) {
  const score = Math.round(a.ats.overall);
  const req = a.skills.required;
  const matched = (req.matched.length ? req.matched : a.keywords.found).slice(0, 6);
  const missing = (req.missing.length ? req.missing : a.keywords.missing).slice(0, 5);
  const pos = Math.max(1, Math.min(99, score));
  return (
    <>
      <div>
        <div className="row between"><span className="kicker">Latest analysis · {fmtDate(a.created_at)}</span>
          <span className="kicker">semantic match {Math.round(a.semantic.score ?? 0)}</span></div>
        <h2 className="latest-title">{a.job.title || "Untitled role"}{a.job.company && <span> · {a.job.company}</span>}</h2>
        <div className="latest-score"><span className="big"><CountUp value={score} /></span>
          <div className="meta"><span className={`badge ${scoreClass(score)}`}>{a.ats.rating}</span><span className="small">estimated ATS score</span></div></div>
        <div className="ruler" aria-hidden="true">
          <div className="bands"><i /><i /><i /><i /></div>
          <motion.span className="marker" initial={{ left: "0%" }} animate={{ left: `${pos}%` }} transition={{ delay: 0.2, type: "spring", bounce: 0.25, duration: 1 }} />
          <div className="labels"><span>low</span><span>fair 50</span><span>good 65</span><span>excellent 80</span></div>
        </div>
        <div className="latest-skills">
          <div><div className="small muted">{req.matched.length ? "Matched skills" : "Keywords you have"}</div><Chips items={matched} cls="match" /></div>
          <div><div className="small muted">{req.missing.length ? "Missing skills" : "Keywords to add"}</div><Chips items={missing} cls="miss" /></div>
        </div>
        <div className="row mt">
          <TLink className="btn" to={`/analysis/${a.id}`}>Open report</TLink>
          <TLink className="btn secondary" to={`/optimizer?resume=${a.resume_id}&analysis=${a.id}`}><Icon name="wand" /> Improve bullets</TLink>
        </div>
      </div>
      <div className="latest-side" aria-hidden="true">
        <motion.div className="mini-sheet" initial={{ opacity: 0, y: 16, rotate: -4 }} animate={{ opacity: 1, y: 0, rotate: 2 }} transition={{ delay: 0.15, duration: 0.6, ease: EASE_OUT }}>
          <span className="pen">{score}</span>
          <div className="nm">{name}</div>
          <div className="ln" style={{ width: "62%" }} />
          <div className="h">Experience</div>
          <div className="ln" /><div className="ln" style={{ width: "86%" }} /><div className="ln" style={{ width: "92%" }} /><div className="ln" style={{ width: "64%" }} />
          <div className="h">Skills</div>
          <div className="words">
            {matched.slice(0, 5).map((s, i) => <motion.span key={s} className="on" initial={{ backgroundSize: "0% 100%" }} animate={{ backgroundSize: "100% 100%" }} transition={{ delay: 0.6 + i * 0.1, duration: 0.35 }}>{s}</motion.span>)}
            {missing.slice(0, 2).map((s, i) => <motion.span key={s} className="add" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 1.2 + i * 0.15 }}>+ {s}</motion.span>)}
          </div>
        </motion.div>
      </div>
    </>
  );
}

function Progress({ s }) {
  const steps = [
    { done: s.resumes > 0, t: "Upload a resume", d: s.resumes ? plural(s.resumes, "resume") + " uploaded" : "PDF or DOCX", to: "/resumes", cta: "Upload" },
    { done: s.analyses > 0, t: "Compare with a job", d: s.analyses ? `best score ${Math.round(s.best_ats)}` : "paste a job description", to: "/analyze", cta: "Analyze" },
    { done: s.versions > 0, t: "Save a tailored version", d: s.versions ? plural(s.versions, "version") : "rewrite bullets for one job", to: "/optimizer", cta: "Tailor" },
    { done: s.applications > 0, t: "Track an application", d: s.applications ? plural(s.applications, "application") : "keep every job in one place", to: "/applications", cta: "Add" },
    { done: s.interviews_or_offers > 0, t: "Reach an interview", d: s.interviews_or_offers ? `${s.interviews_or_offers} at interview or offer` : "the goal", to: "/applications", cta: "Open" },
  ];
  const done = steps.filter(x => x.done).length, next = steps.findIndex(x => !x.done);
  return (
    <>
      <div className="card-head" style={{ marginBottom: 12 }}><h3>Your progress</h3><span className="kicker">{done} of {steps.length} done</span></div>
      <Bar value={done} max={steps.length} />
      <ol className="checklist">
        {steps.map((x, i) => (
          <motion.li key={x.t} className={x.done ? "done" : i === next ? "next" : ""} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.1 + i * 0.05, duration: 0.3 }}>
            <span className="tick" />
            <div><b>{x.t}</b><span className="d">{x.d}</span></div>
            {i === next ? <TLink to={x.to}>{x.cta} <Icon name="arrow" /></TLink> : <span />}
          </motion.li>
        ))}
      </ol>
    </>
  );
}

export default function Dashboard() {
  const { user } = useSession();
  const [data, setData] = useState(null);
  const [latest, setLatest] = useState(undefined);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [a, hist] = await Promise.all([api.get("/api/dashboard/analytics"), api.get("/api/analysis/history")]);
        if (!alive) return;
        setData({ a, hist });
        if (hist.items.length) {
          const l = await api.get(`/api/analysis/${hist.items[0].id}`).catch(() => null);
          if (alive) setLatest(l);
        } else setLatest(null);
      } catch (e) { if (alive) handleError(e); }
    })();
    return () => { alive = false; };
  }, []);

  const s = data?.a.stats;
  const name = user?.full_name || user?.email?.split("@")[0] || "";
  const month = new Date().toLocaleDateString(undefined, { month: "long", year: "numeric" });

  return (
    <>
      <Rise className="page-head">
        <div><h1 className="serif-title">{month}</h1>
          <p>{!s ? "Your resumes, analyses and applications" : s.analyses ? `${plural(s.analyses, "analysis", "analyses")} so far${s.best_ats != null ? ` · best score ${Math.round(s.best_ats)}` : ""}` : "Upload a resume and compare it with a job description to get your first ATS estimate"}</p></div>
        <div className="row"><TLink className="btn secondary" to="/resumes">Upload resume</TLink><TLink className="btn" to="/analyze">New analysis</TLink></div>
      </Rise>

      <div className="grid g-2-1">
        <Rise className="card latest" i={1}>
          {latest === undefined ? <Skeleton h={220} style={{ gridColumn: "1/-1" }} />
            : latest ? <LatestPanel a={latest} name={name} />
              : <div style={{ gridColumn: "1/-1" }}><EmptyState title="No analyses yet" text="Compare a resume with a job description to see your score, matched skills and gaps here."
                action={<TLink className="btn" to="/analyze">Start an analysis</TLink>} /></div>}
        </Rise>
        <Rise className="card" i={2}>{s ? <Progress s={s} /> : <Skeleton h={220} />}</Rise>
      </div>

      <div className="grid g4 mt">
        {s ? <>
          <Tile index={0} tint="blue" label="Latest ATS score" value={s.latest_ats != null ? Math.round(s.latest_ats) : null} sub={s.best_ats != null ? `best ${Math.round(s.best_ats)} · average ${Math.round(s.avg_ats)}` : "no analyses yet"} />
          <Tile index={1} tint="yellow" label="Analyses" value={s.analyses} sub={`${plural(s.resumes, "resume")} · ${plural(s.versions, "version")}`} />
          <Tile index={2} tint="mint" label="Applications" value={s.applications} sub={`${s.interviews_or_offers} at interview or offer`} />
          <Tile index={3} tint="peach" label="Upcoming interviews" value={s.upcoming_interviews} sub="from the tracker" />
        </> : [0, 1, 2, 3].map(i => <Skeleton key={i} h={116} />)}
      </div>

      {data && <>
        <div className="grid g-2-1 mt">
          <Rise className="card" i={3}><div className="card-head"><h3>ATS score trend</h3><span className="kicker">{data.a.trend.length ? (data.a.tier === "pro" ? `last ${plural(data.a.trend.length, "analysis", "analyses")}` : "last 5 · Pro shows 20") : ""}</span></div>
            {data.a.trend.length
              ? <LineChart series={[{ name: "ATS score", color: "var(--primary)", area: true, values: data.a.trend.map(t => t.ats_score) },
                  { name: "3-run moving average", color: "var(--muted)", dashed: true, values: data.a.trend.map(t => t.moving_avg_3) }]}
                  labels={data.a.trend.map(t => fmtDate(t.created_at).replace(/, \d{4}$/, ""))} guides={[{ value: 65, label: "good 65" }]} />
              : <EmptyState title="No trend yet" text="Each analysis adds a point here." action={<TLink className="btn secondary" to="/analyze">Start an analysis</TLink>} />}
          </Rise>
          <Rise className="card" i={4}><div className="card-head"><h3>Application pipeline</h3><TLink className="small" to="/applications">Open tracker</TLink></div>
            {data.a.funnel.reduce((x, f) => x + f.total, 0)
              ? <Donut data={data.a.funnel.map(f => ({ label: f.status[0].toUpperCase() + f.status.slice(1), value: f.total, color: STAGE_COLORS[f.status] }))} centerLabel="applications" />
              : <EmptyState title="No applications tracked" text="Add the jobs you apply to and follow each one from saved to offer." action={<TLink className="btn secondary" to="/applications?new=1">Add application</TLink>} />}
          </Rise>
        </div>
        <div className="grid g2 mt">
          <Rise className="card" i={5}><div className="card-head"><h3>Recent analyses</h3><TLink className="small" to="/analyze">New</TLink></div>
            {data.hist.items.length ? <>
              <ul className="list-plain">{data.hist.items.slice(0, 6).map(h => (
                <li key={h.id} className="row between"><div><TLink to={`/analysis/${h.id}`}><b style={{ fontWeight: 500 }}>{h.job_title || "Untitled role"}</b></TLink>
                  <div className="small muted">{h.company ? `${h.company} · ` : ""}{fmtDate(h.created_at)}</div></div>
                  <span className={`badge ${scoreClass(h.ats_score)}`}>{Math.round(h.ats_score)} · {h.rating}</span></li>))}</ul>
              {data.hist.hidden > 0 && <p className="small muted mt-s">{data.hist.hidden} older analyses are hidden on the Free plan. <TLink to="/pricing">Upgrade</TLink> to see full history.</p>}
            </> : <EmptyState title="Nothing here yet" text="Your analyses will appear here." />}
          </Rise>
          <Rise className="card" i={6}><div className="card-head"><h3>Upcoming interviews</h3></div>
            {data.a.upcoming.length
              ? <ul className="list-plain">{data.a.upcoming.map((u, i) => <li key={i}><b style={{ fontWeight: 500 }}>{u.company}</b> · {u.job_title}<div className="small muted">{u.round_name} · {fmtDateTime(u.scheduled_at)}</div></li>)}</ul>
              : <EmptyState title="No interviews scheduled" text="Add interview dates in the application tracker and they'll show up here." />}
          </Rise>
        </div>
        <div className="grid g2 mt">
          {data.a.tier === "pro" ? <>
            <Rise className="card" i={7}><div className="card-head"><h3>Most frequently missing skills</h3><span className="badge pro">Pro</span></div>
              <BarChart data={(data.a.top_missing_skills || []).map(m => ({ label: m.skill, value: m.times_missing }))} horizontal color="var(--ink-peach)" valueSuffix="×" /></Rise>
            <Rise className="card" i={8}><div className="card-head"><h3>Average score by component</h3><span className="badge pro">Pro</span></div>
              <BarChart data={(data.a.component_averages || []).map(c => ({ label: c.label, value: c.average }))} horizontal max={100} /></Rise>
          </> : <>
            <LockedCard title="Advanced analytics" text="See which skills you miss most often and how each score component trends." />
            <LockedCard title="Career assistant" text="Project ideas and a roadmap for the company and role you want." />
          </>}
        </div>
        <p className="small muted mt">{{ plpgsql_functions: "Statistics computed in PostgreSQL by PL/pgSQL functions (sp_dashboard_stats, sp_application_funnel, sp_score_trend).",
          mysql_stored_procedures: "Statistics computed by MySQL stored procedures (sp_dashboard_stats, sp_application_funnel, sp_score_trend)." }[data.a.source] || ""}</p>
      </>}
    </>
  );
}
