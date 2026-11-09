import { useEffect } from "react";
import { useLocation } from "react-router";

/** Public pages sit on warm paper; the app uses graphite. */
export function usePaper(on = true) {
  useEffect(() => {
    document.body.classList.toggle("paper", on);
    return () => document.body.classList.remove("paper");
  }, [on]);
}

export function useQuery() {
  return new URLSearchParams(useLocation().search);
}

export function useTitle(title) {
  useEffect(() => { if (title) document.title = title; }, [title]);
}
