// A pinned statement whose words light up as you scroll (adapted from Motion's scroll word reveal example).
// `aside` is rendered next to it and receives the same scroll progress, so a visual can move in step.
import { motion, useReducedMotion, useScroll, useTransform } from "motion/react";
import { Fragment, useRef } from "react";

const START_OPACITY = 0.15;
const SPREAD = 0.8;
const WORD_DURATION = 0.2;

function range(index, count) {
  const start = count <= 1 ? 0 : (index / (count - 1)) * SPREAD;
  return { start, end: Math.min(1, start + WORD_DURATION) };
}

function Word({ children, progress, index, count, reduced, mark }) {
  const r = range(index, count);
  const opacity = useTransform(progress, p => (p <= r.start ? START_OPACITY : p >= r.end ? 1 : START_OPACITY + (1 - START_OPACITY) * ((p - r.start) / (r.end - r.start))));
  // marked words get the highlighter swipe once they are read
  const hl = useTransform(progress, p => `${Math.max(0, Math.min(1, (p - r.end) / 0.08)) * 100}% 100%`);
  return (
    <motion.span aria-hidden="true" className={mark ? "sw-mark" : undefined}
      style={reduced ? undefined : mark ? { opacity, backgroundSize: hl } : { opacity }}>{children}</motion.span>
  );
}

export default function ScrollWordReveal({ kicker, text, marks = [], aside, id = "scroll-reveal" }) {
  const ref = useRef(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const words = text.split(" ");
  const clean = w => w.replace(/[^\w-]/g, "").toLowerCase();

  return (
    <section ref={ref} className="sw-reveal" aria-labelledby={`${id}-heading`}>
      <div className="sw-stage">
        <div className={`sw-layout ${aside ? "with-aside" : ""}`}>
          {aside && <div className="sw-aside">{aside(scrollYProgress)}</div>}
          <div className="sw-text">
            <div className="sw-progress" aria-hidden="true"><motion.span style={{ scaleY: reduced ? 1 : scrollYProgress }} /></div>
            <div>
              <p className="sw-kicker">{kicker}</p>
              <h2 id={`${id}-heading`} className="sw-heading" aria-label={text}>
                {words.map((w, i) => (
                  <Fragment key={`${w}-${i}`}>
                    <Word progress={scrollYProgress} index={i} count={words.length} reduced={!!reduced} mark={marks.includes(clean(w))}>{w}</Word>
                    {i < words.length - 1 ? " " : null}
                  </Fragment>
                ))}
              </h2>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
