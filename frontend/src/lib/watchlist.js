import { useCallback, useEffect, useState } from "react";
import { bestPrice } from "./format";

const STORAGE_KEY = "rsd.watchlist.v1";
const MAX_SAVED = 50;

/** @typedef {{ model: string, brand?: string, image?: string, savedPrice: number|null, savedAt: string }} SavedShoe */

/** @returns {SavedShoe[]} */
export function loadWatchlist(storage = window.localStorage) {
  try {
    const parsed = JSON.parse(storage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((s) => s && typeof s.model === "string") : [];
  } catch {
    return [];
  }
}

/** Pure toggle: returns a new list with the shoe added (front) or removed. */
export function toggleSaved(list, shoe, now = new Date()) {
  if (list.some((s) => s.model === shoe.model)) return list.filter((s) => s.model !== shoe.model);
  const price = bestPrice(shoe);
  const entry = {
    model: shoe.model,
    brand: shoe.brand,
    image: shoe.image,
    savedPrice: Number.isFinite(price) ? price : null,
    savedAt: now.toISOString(),
  };
  return [entry, ...list].slice(0, MAX_SAVED);
}

/** Price change since saving (negative = cheaper), or null. */
export function changeSinceSaved(saved, shoe) {
  const now = bestPrice(shoe);
  if (!saved?.savedPrice || !Number.isFinite(now)) return null;
  return Math.round((now - saved.savedPrice) * 100) / 100;
}

/** localStorage-backed watchlist, synced across tabs. No account needed. */
export function useWatchlist() {
  const [saved, setSaved] = useState(() => loadWatchlist());

  useEffect(() => {
    const onStorage = (e) => { if (e.key === STORAGE_KEY) setSaved(loadWatchlist()); };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const toggle = useCallback((shoe) => {
    setSaved((prev) => {
      const next = toggleSaved(prev, shoe);
      try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        /* storage full or disabled: keep in memory */
      }
      return next;
    });
  }, []);

  const isSaved = useCallback((model) => saved.some((s) => s.model === model), [saved]);
  return { saved, toggle, isSaved };
}
