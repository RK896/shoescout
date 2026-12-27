import { useCallback, useEffect, useState } from "react";

/**
 * Tiny path router. The Cloudflare Worker serves index.html for any unknown
 * path, so real URLs like /shoe/Nike%20Pegasus%2041 are shareable.
 * @typedef {{ name: "home"|"shoe"|"privacy"|"terms"|"galaxy"|"hunter"|"popular", model?: string }} Route
 */

/** @param {string} pathname @returns {Route} */
export function parseRoute(pathname) {
  const path = pathname.replace(/\/+$/, "") || "/";
  const shoe = path.match(/^\/shoe\/(.+)$/);
  if (shoe) {
    try {
      return { name: "shoe", model: decodeURIComponent(shoe[1]) };
    } catch {
      return { name: "home" };
    }
  }
  const named = { "/privacy": "privacy", "/terms": "terms", "/galaxy": "galaxy", "/hunter": "hunter", "/popular": "popular" }[path];
  return { name: named || "home" };
}

export function useRoute() {
  const [route, setRoute] = useState(() => parseRoute(window.location.pathname));

  useEffect(() => {
    const onPop = () => setRoute(parseRoute(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((path, { replace = false } = {}) => {
    if (path === window.location.pathname) return;
    window.history[replace ? "replaceState" : "pushState"]({}, "", path);
    setRoute(parseRoute(window.location.pathname));
  }, []);

  /** Close an overlay route: go back if we came from inside the app, else home. */
  const goHome = useCallback(() => {
    if (window.history.state?.inApp) window.history.back();
    else navigate("/", { replace: true });
  }, [navigate]);

  const open = useCallback((path) => {
    window.history.pushState({ inApp: true }, "", path);
    setRoute(parseRoute(window.location.pathname));
  }, []);

  return { route, navigate, open, goHome };
}
