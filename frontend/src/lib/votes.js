import { useCallback, useEffect, useState } from "react";
import { apiFetch, apiPost } from "./api";

const STORAGE_KEY = "rsd.votes.v1";

function load() {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((m) => typeof m === "string") : [];
  } catch {
    return [];
  }
}

function save(list) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    /* storage unavailable: votes still count server-side */
  }
}

/**
 * Votes cast from this browser (UI state) + server calls. The server enforces
 * one vote per visitor; localStorage just remembers which buttons are "on".
 */
export function useVotes() {
  const [voted, setVoted] = useState(load);
  const [counts, setCounts] = useState({});

  useEffect(() => {
    const onStorage = (e) => { if (e.key === STORAGE_KEY) setVoted(load()); };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const toggle = useCallback(async (model) => {
    const isOn = voted.includes(model);
    const next = isOn ? voted.filter((m) => m !== model) : [...voted, model];
    setVoted(next);
    save(next);
    try {
      const data = isOn
        ? await apiFetch(`/votes?model=${encodeURIComponent(model)}`, { method: "DELETE" })
        : await apiPost("/votes", { model });
      setCounts((prev) => ({ ...prev, [model]: data.vote_count }));
    } catch {
      setVoted(voted);
      save(voted);
    }
  }, [voted]);

  const hasVoted = useCallback((model) => voted.includes(model), [voted]);
  const countFor = useCallback((shoe) => counts[shoe.model] ?? shoe.vote_count ?? 0, [counts]);
  return { toggle, hasVoted, countFor };
}
