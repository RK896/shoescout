import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, errorMessage } from "./api";
import { catalogQuery } from "./catalog";

const SEARCH_DEBOUNCE_MS = 300;
const SEARCH_LIMIT = 48;

/**
 * Catalog results for the current filters, or search results when a query is set.
 * Stale responses are dropped (request ids), so fast typing never shows old results.
 */
export function useCatalog(filters, searchTerm) {
  const [state, setState] = useState({
    shoes: [], total: 0, page: 1, totalPages: 1, loading: true, loadingMore: false, error: null, parsed: null,
  });
  const requestId = useRef(0);

  const loadPage = useCallback(async (page, append) => {
    const id = ++requestId.current;
    setState((s) => ({ ...s, loading: !append, loadingMore: append, error: null }));
    try {
      const data = await apiFetch(`/shoes?${catalogQuery(filters, page)}`);
      if (id !== requestId.current) return;
      setState((s) => ({
        ...s,
        shoes: append ? [...s.shoes, ...data.shoes] : data.shoes,
        total: data.total,
        page: data.page,
        totalPages: data.total_pages,
        loading: false,
        loadingMore: false,
        parsed: null,
      }));
    } catch (err) {
      if (id !== requestId.current) return;
      setState((s) => ({ ...s, loading: false, loadingMore: false, error: errorMessage(err) }));
    }
  }, [filters]);

  useEffect(() => {
    const q = searchTerm.trim();
    if (!q) {
      loadPage(1, false);
      return undefined;
    }
    const timer = setTimeout(async () => {
      const id = ++requestId.current;
      setState((s) => ({ ...s, loading: true, error: null }));
      try {
        const data = await apiFetch(`/search?q=${encodeURIComponent(q)}&limit=${SEARCH_LIMIT}`);
        if (id !== requestId.current) return;
        setState((s) => ({
          ...s, shoes: data.shoes, total: data.shoes.length, page: 1, totalPages: 1, loading: false, parsed: data.filters,
        }));
      } catch (err) {
        if (id !== requestId.current) return;
        setState((s) => ({ ...s, shoes: [], loading: false, error: errorMessage(err) }));
      }
    }, SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [searchTerm, loadPage]);

  const loadMore = useCallback(() => {
    if (state.loadingMore || state.page >= state.totalPages || searchTerm.trim()) return;
    loadPage(state.page + 1, true);
  }, [state.loadingMore, state.page, state.totalPages, searchTerm, loadPage]);

  return { ...state, loadMore };
}

/** Fetch once, keep the result; errors are swallowed into null (non-critical page furniture). */
export function useOnce(path) {
  const [data, setData] = useState(null);
  useEffect(() => {
    let cancelled = false;
    apiFetch(path).then((d) => { if (!cancelled) setData(d); }).catch(() => {});
    return () => { cancelled = true; };
  }, [path]);
  return data;
}
