// Page transitions with Barba.js (@barba/core, loaded from the CDN as window.barba).
//
// Each HTML page wraps its content in  <main data-barba="container" data-module="/assets/js/pages/x.js">.
// Inside the app the sidebar and top bar stay put and only that container changes: the old one fades
// out, the new page's module is imported (it fills in its content), then the new one fades in.
// The public pages (landing, sign-in) form a second group; moving between the two groups is a normal
// page load because their layouts differ. Without Barba (CDN blocked) every link simply loads normally.

const PUBLIC = new Set(["/", "/index.html", "/auth.html"]);
const EASE = "cubic-bezier(.22, 1, .36, 1)";
const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
let started = false;

const here = () => (document.querySelector(".shell") ? "app" : "public");
const groupOf = path => (PUBLIC.has(path) ? "public" : path === "/pricing.html" ? here() : "app");

function sameGroupPage(url) {
  const u = new URL(url, location.href);
  if (u.origin !== location.origin) return false;
  if (!(u.pathname === "/" || u.pathname.endsWith(".html"))) return false;
  if (u.pathname === "/pricing.html" && here() !== "app") return false;
  return groupOf(u.pathname) === here();
}

function animate(el, frames, duration) {
  if (reduced()) return Promise.resolve();
  const a = el.animate(frames, { duration, easing: EASE, fill: "forwards" });
  // if the tab isn't painting (background, throttled), jump to the end instead of holding the navigation
  const guard = new Promise(r => setTimeout(r, duration + 150)).then(() => { if (a.playState !== "finished") a.finish(); });
  return Promise.race([a.finished, guard]).then(() => a);
}

export function transitionsActive() { return started; }

/** Navigate from code (after a form submit, etc.): animated when possible, a normal load otherwise. */
export function navigate(url) {
  if (started && sameGroupPage(url)) window.barba.go(new URL(url, location.href).href);
  else location.href = url;
}

export function initTransitions() {
  if (started || !window.barba || !document.querySelector('[data-barba="container"]')) return;
  started = true;
  const barba = window.barba;

  barba.init({
    timeout: 10000,
    preventRunning: true,
    prevent: ({ el, href }) => {
      if (!href || el.target === "_blank" || el.hasAttribute("download") || el.id === "logout") return true;
      const raw = el.getAttribute("href") || "";
      if (raw.startsWith("#") || raw.startsWith("mailto:")) return true;
      const u = new URL(href, location.href);
      if (u.pathname === location.pathname && u.search === location.search) return true; // same page or an anchor
      return !sameGroupPage(u.href);
    },
    requestError: (_trigger, _action, url) => { location.href = url; return false; },
    transitions: [{
      name: "page",
      before({ next }) {
        // back/forward into the other layout group: do a real page load instead
        if (groupOf(next.url.path || "/") !== here()) {
          location.assign(next.url.href);
          return new Promise(() => {});
        }
      },
      async leave({ current }) {
        await animate(current.container, [{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-6px)" }], 160);
      },
      async beforeEnter({ current, next }) {
        // the page scripts look elements up by id, so the old page must be gone before the new one runs
        if (current.container.isConnected) current.container.remove();
        next.container.style.animation = "none";
        next.container.style.opacity = "0";
        window.scrollTo(0, 0);
        document.getElementById("sidebar")?.classList.remove("open");
        const mod = next.container.dataset.module;
        if (mod) {
          // a fresh URL makes the browser run the page module again; shared modules (ui.js, api.js) stay cached
          const run = import(`${mod}?v=${Date.now()}`).catch(err => console.error(err));
          // wait for the page to fill in, but never hold the transition for long
          await Promise.race([run, new Promise(r => setTimeout(r, 650))]);
        }
      },
      async enter({ next }) {
        const a = await animate(next.container, [{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], 320);
        next.container.style.opacity = "";
        a?.cancel();
      },
    }],
  });
}
