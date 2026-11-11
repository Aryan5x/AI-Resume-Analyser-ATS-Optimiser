// Faint rows of resume words behind the app. Each row drifts slowly and slides further as the page scrolls,
// at its own speed and direction. One loop moves every row; each row holds its text twice so the wrap is seamless.
import { useReducedMotion, useScroll } from "motion/react";
import { useEffect, useRef } from "react";

const ROWS = [
  { words: ["Experience", "Impact", "Python", "Leadership", "Shipped", "Measured"], speed: 0.24 },
  { words: ["Skills", "Projects", "Education", "Certified", "Mentored", "Scaled"], speed: -0.36 },
  { words: ["Keywords", "Matched", "Interview", "Offer", "Hired", "Promoted"], speed: 0.17 },
  { words: ["Built", "Led", "Designed", "Reduced", "Launched", "Grew"], speed: -0.28 },
];
const DRIFT = 9; // px per second when the page is still

export default function ScrollLines() {
  const reduced = useReducedMotion();
  const { scrollY } = useScroll();
  const tracks = useRef([]);

  useEffect(() => {
    if (reduced) return;
    const widths = ROWS.map(() => 0);
    const ro = new ResizeObserver(() => tracks.current.forEach((el, i) => { if (el) widths[i] = el.firstChild.offsetWidth; }));
    tracks.current.forEach(el => el && ro.observe(el.firstChild));
    const start = performance.now();
    let raf;
    const tick = now => {
      raf = requestAnimationFrame(tick);
      const secs = (now - start) / 1000, y = scrollY.get();
      ROWS.forEach((row, i) => {
        const w = widths[i], el = tracks.current[i];
        if (!w || !el) return;
        const pos = secs * DRIFT * Math.sign(row.speed) + y * row.speed;
        el.style.transform = `translate3d(${-(((pos % w) + w) % w)}px,0,0)`;
      });
    };
    raf = requestAnimationFrame(tick);
    return () => { cancelAnimationFrame(raf); ro.disconnect(); };
  }, [reduced, scrollY]);

  return (
    <div className="scroll-lines" aria-hidden="true">
      {ROWS.map((row, i) => {
        const text = [...row.words, ...row.words].join(" · ");
        return (
          <div key={i} className="sl-row">
            <div className="sl-track" ref={el => { tracks.current[i] = el; }}><span>{text} ·</span><span>{text} ·</span></div>
          </div>
        );
      })}
    </div>
  );
}
