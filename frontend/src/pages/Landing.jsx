import { motion, useTransform } from "motion/react";
import { Fragment } from "react";
import { TLink } from "../components/Curtains.jsx";
import Icon from "../components/Icon.jsx";
import ParticleOrb, { OrbSheet } from "../components/ParticleOrb.jsx";
import ScrollWordReveal from "../components/ScrollWordReveal.jsx";
import { Brand, CountUp, EASE_OUT, ThemeToggle } from "../components/UI.jsx";
import { usePaper, useTitle } from "../lib/hooks.js";
import { useSession } from "../lib/session.jsx";

const HEADLINE = "See your resume the way the job ad reads it";
const STATEMENT = "Most resumes are turned down for the job they were never written for. ResumeIQ reads the posting, marks what you match and what you miss, and helps you rewrite the rest without inventing a thing.";

const FEATURES = [
  ["file", "Resume parsing", "PDF and DOCX files become contact details, education, dated experience, projects and skills. Scanned files are flagged as needing OCR."],
  ["cpu", "Skills in context", "A 430-skill taxonomy with context rules: \"Go\" the language vs \"go\" the verb, PostgreSQL implying SQL, merged PDF words split apart."],
  ["target", "Semantic matching", "TF-IDF, Word2Vec and Sentence-Transformers compared on labelled resume-job pairs. The best one powers your score."],
  ["chart", "Explainable ATS score", "A weighted score with a reason for every component, and a penalty for keyword stuffing."],
  ["wand", "Rewrites that stay true", "Stronger bullets, checked so they never add a number, metric or technology that isn't already in your resume."],
  ["briefcase", "Application tracker", "A drag-and-drop pipeline for each application, interview and note, with the resume version you sent."],
];
const STEPS = [
  ["Upload", "Add your resume as PDF or DOCX and check what we extracted."],
  ["Paste a job", "We pull out required and preferred skills, years and education."],
  ["Read the score", "See the estimate, your gaps and the fixes that matter most."],
  ["Improve and apply", "Rewrite bullets, save tailored versions and track applications."],
];

// highlighter swipe, staggered after the sheet lands
function Hl({ children, i }) {
  return (
    <motion.mark className="hl" initial={{ backgroundSize: "0% 100%" }} animate={{ backgroundSize: "100% 100%" }}
      transition={{ delay: 0.9 + i * 0.12, duration: 0.45, ease: EASE_OUT }}>{children}</motion.mark>
  );
}

function HeroSheet() {
  return (
    <motion.div className="sheet-wrap" aria-label="Example: a resume marked up against a Backend Engineer job"
      initial={{ opacity: 0, y: 24, rotate: 1 }} animate={{ opacity: 1, y: 0, rotate: 0 }} transition={{ delay: 0.25, duration: 0.7, ease: EASE_OUT }}>
      <div className="sheet">
        <p className="name">Aarav Mehta</p>
        <p className="contact">Pune · aarav.mehta@example.com · github.com/aaravm</p>
        <h5>Experience</h5>
        <div className="role">Backend Intern, Fieldline Logistics <span>Jun – Dec 2025</span></div>
        <ul>
          <li>
            <span className="strike-anim">Worked on<motion.i initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ delay: 1.7, duration: 0.35, ease: EASE_OUT }} /></span>{" "}
            <motion.span className="ins" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 2, duration: 0.3 }}>Built</motion.span>{" "}
            <Hl i={0}>REST APIs</Hl> in <Hl i={1}>Python</Hl> and <Hl i={2}>FastAPI</Hl> for the shipment tracker
          </li>
          <li>Moved order history from SQLite to <Hl i={3}>PostgreSQL</Hl>, cutting report time from 40s to 6s</li>
          <li>Packaged three services with <Hl i={4}>Docker</Hl> for the staging environment</li>
        </ul>
        <div className="extra">
          <h5>Projects</h5>
          <div className="role">Campus Room Finder <span>2024</span></div>
          <ul><li>Booking app for 1,200 students; Flask, React, <Hl i={5}>Git</Hl> and GitHub Actions</li></ul>
        </div>
        <h5>Skills</h5>
        <p style={{ margin: 0 }}><Hl i={6}>Python</Hl>, <Hl i={7}>FastAPI</Hl>, Flask, <Hl i={8}>PostgreSQL</Hl>, <Hl i={9}>Docker</Hl>, <Hl i={10}>Git</Hl>, React, Linux</p>
      </div>
      <motion.div className="margin-note" initial={{ opacity: 0, scale: 0.9, rotate: -4, y: 10 }} animate={{ opacity: 1, scale: 1, rotate: 1.5, y: 0 }}
        transition={{ delay: 1.2, type: "spring", bounce: 0.35, duration: 0.7 }}>
        <div className="score"><CountUp value={82} /></div>
        <div className="of">estimated ATS · Backend Engineer</div>
        <div className="lines">
          <div>Required skills <b>8 / 10</b></div>
          <div>Missing <b style={{ color: "var(--danger-ink)" }}>Kubernetes, Redis</b></div>
        </div>
      </motion.div>
      <p className="sheet-caption">Illustrative example</p>
    </motion.div>
  );
}

function OrbAside({ progress }) {
  const form = useTransform(progress, [0.02, 0.5], [0, 1], { clamp: true });
  return (
    <div className="orb-aside">
      <ParticleOrb size={380} form={form}><OrbSheet /></ParticleOrb>
      <p className="orb-caption">Illustration · each dot is a skill the posting asks for, yellow ones are already on your resume. Drag to spin it.</p>
    </div>
  );
}

const inView = (i = 0) => ({
  initial: { opacity: 0, y: 16 }, whileInView: { opacity: 1, y: 0 }, viewport: { once: true, margin: "-60px" },
  transition: { delay: i * 0.06, duration: 0.5, ease: EASE_OUT },
});

export default function Landing() {
  usePaper();
  useTitle("ResumeIQ · Resume analyzer and ATS score for a specific job");
  const { status } = useSession();
  const signedIn = status === "in";

  return (
    <div className="landing">
      <nav className="public-nav">
        <Brand />
        <div className="links">
          <a className="navlink hide-sm" href="#features">Features</a>
          <a className="navlink hide-sm" href="#how">How it works</a>
          <TLink className="navlink hide-sm" to="/pricing">Pricing</TLink>
          <span style={{ margin: "0 4px" }}><ThemeToggle /></span>
          {!signedIn && <TLink className="navlink" to="/auth">Sign in</TLink>}
          <TLink className="btn" to={signedIn ? "/dashboard" : "/auth?mode=signup"}>{signedIn ? "Open dashboard" : "Get started"}</TLink>
        </div>
      </nav>

      <section className="hero">
        <div>
          <motion.span className="eyebrow" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.5 }}>For students and job seekers</motion.span>
          <h1 aria-label={HEADLINE}>
            {HEADLINE.split(" ").map((w, i) => (
              <Fragment key={i}>
                <span className="word-mask" aria-hidden="true">
                  <motion.span initial={{ y: "105%" }} animate={{ y: 0 }} transition={{ delay: 0.08 + i * 0.05, duration: 0.6, ease: EASE_OUT }}>{w}</motion.span>
                </span>{" "}
              </Fragment>
            ))}
          </h1>
          <motion.p className="lead" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5, duration: 0.5, ease: EASE_OUT }}>
            Upload your resume and paste one job description. ResumeIQ marks the skills you match, the ones you're missing,
            and rewrites weak bullets without inventing a single number.
          </motion.p>
          <motion.div className="row" style={{ gap: 12 }} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.62, duration: 0.5, ease: EASE_OUT }}>
            <TLink className="btn lg" to={signedIn ? "/analyze" : "/auth?mode=signup"}>Check my resume <Icon name="arrow" /></TLink>
            <a className="btn lg secondary" href="#how">How it works</a>
          </motion.div>
        </div>
        <HeroSheet />
      </section>

      <div className="stats-strip">
        {[[785, "k", "job postings behind the market signals"], [430, "+", "skills in the taxonomy"], [43, "", "resume domains classified"], [17, "", "models and methods compared"]].map(([v, s, l], i) => (
          <motion.div className="s" key={l} {...inView(i)}><b><CountUp value={v} suffix={s} /></b><span>{l}</span></motion.div>
        ))}
      </div>

      <ScrollWordReveal id="inside" kicker="How it reads your resume" text={STATEMENT} marks={["match", "miss", "rewrite"]}
        aside={progress => <OrbAside progress={progress} />} />

      <section className="section" id="features">
        <motion.div className="section-title" {...inView()}><h2>Trained models, not keyword counting</h2>
          <p className="text-2">Every score comes from models trained and evaluated in the project's Jupyter notebooks, and each part of it comes with a reason.</p></motion.div>
        <div className="grid g3">
          {FEATURES.map(([ic, t, d], i) => (
            <motion.div className="card feature" key={t} {...inView(i % 3)} whileHover={{ y: -2 }}>
              <div className="ficon"><Icon name={ic} /></div><h3>{t}</h3><p className="text-2">{d}</p>
            </motion.div>
          ))}
        </div>
      </section>

      <section className="section" id="how" style={{ paddingTop: 0 }}>
        <motion.div className="section-title" {...inView()}><h2>From upload to interview in four steps</h2></motion.div>
        <div className="steps-track">
          <motion.span className="steps-line" initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true, margin: "-80px" }} transition={{ duration: 1.1, ease: EASE_OUT }} />
          <div className="grid g4 steps">
            {STEPS.map(([t, d], i) => (
              <motion.div className="card step" key={t} {...inView(i)}><h3>{t}</h3><p className="text-2" style={{ margin: 0 }}>{d}</p></motion.div>
            ))}
          </div>
        </div>
        <p className="small muted mt">In our test on synthetic resume variants, tailored versions averaged 76.6 against 70.5 for the untailored baseline.</p>
      </section>

      <section className="section" style={{ paddingTop: 0 }}>
        <motion.div className="cta-band" {...inView()}>
          <div className="row between" style={{ gap: 24, alignItems: "flex-end" }}>
            <div style={{ maxWidth: 640 }}><span className="kicker">Pro plan</span>
              <h2>Know what to build and learn next</h2>
              <p>Project ideas ranked by the skills your target role needs, edits for a specific company backed by real job-posting data,
                a gap analysis and a roadmap you can tick off.</p></div>
            <TLink className="btn lg" to="/pricing">Compare plans</TLink>
          </div>
        </motion.div>
      </section>

      <footer className="site row between"><span>© 2026 ResumeIQ</span><span className="row" style={{ gap: 16 }}><span className="hide-sm">ATS scores are estimates produced by this app's own models.</span><TLink to="/privacy">Privacy</TLink><TLink to="/terms">Terms</TLink></span></footer>
    </div>
  );
}
