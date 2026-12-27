import "./App.css";
import "./features.css";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import ChatPanel from "./components/ChatPanel";
import ErrorBoundary from "./components/ErrorBoundary";
import FilterSidebar from "./components/FilterSidebar";
import ShoeCard from "./components/ShoeCard";
import StatsBar from "./components/StatsBar";
import { apiFetch } from "./lib/api";
import { EMPTY_FILTERS, hasActiveFilters } from "./lib/catalog";
import { describeFilters, shoePath, SITE_NAME } from "./lib/format";
import { EMAIL_FEATURES, SLOW_LOAD_MS } from "./lib/features";
import { useRoute } from "./lib/router";
import { useCatalog, useOnce } from "./lib/useCatalog";
import { useVotes } from "./lib/votes";
import { changeSinceSaved, useWatchlist } from "./lib/watchlist";

const ShoePage = lazy(() => import("./components/ShoePage"));
const CompareModal = lazy(() => import("./components/CompareModal"));
const Galaxy = lazy(() => import("./components/Galaxy"));
const DealHunter = lazy(() => import("./components/DealHunter"));
const Popular = lazy(() => import("./components/Popular"));
const LegalPages = lazy(() => import("./components/LegalPages").then((m) => ({ default: m.PrivacyPage })));
const TermsPage = lazy(() => import("./components/LegalPages").then((m) => ({ default: m.TermsPage })));

const MAX_COMPARE = 3;
const POPULAR_SEARCHES = ["Pegasus 41", "wide trail shoe under $120", "carbon racer on sale", "Brooks Ghost", "max cushion daily trainer"];

function EmptyState({ searchTerm, filtersActive, onSearch, onClear }) {
  return (
    <div className="empty-state">
      <div className="empty-state-icon" aria-hidden="true">👟</div>
      <h3>No shoes found</h3>
      <p>{searchTerm ? `Nothing matched "${searchTerm}".` : "No shoes match these filters."}</p>
      <div className="empty-state-suggestions">
        <p>Try one of these:</p>
        <div className="suggestion-chips">
          {POPULAR_SEARCHES.map((term) => (
            <button key={term} className="suggestion-chip" onClick={() => onSearch(term)}>{term}</button>
          ))}
        </div>
      </div>
      {filtersActive && <button className="clear-filters-btn-large" onClick={onClear}>Clear all filters</button>}
    </div>
  );
}

/** True once `active` has stayed true for `ms` (e.g. a Render cold start). */
function useSlow(active, ms) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) { setSlow(false); return undefined; }
    const timer = setTimeout(() => setSlow(true), ms);
    return () => clearTimeout(timer);
  }, [active, ms]);
  return slow;
}

/** Saved shoes, refreshed from the API so prices are current. */
function useSavedShoes(saved, active) {
  const [shoes, setShoes] = useState(null);
  const key = saved.map((s) => s.model).join("|");
  useEffect(() => {
    if (!active) return undefined;
    let cancelled = false;
    setShoes(null);
    Promise.all(saved.map((s) => apiFetch(`/shoe?model=${encodeURIComponent(s.model)}`).catch(() => null)))
      .then((list) => { if (!cancelled) setShoes(list.filter(Boolean)); });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, active]);
  return shoes;
}

function App() {
  const { route, open, goHome, navigate } = useRoute();
  const [searchTerm, setSearchTerm] = useState("");
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [view, setView] = useState("all");
  const [compare, setCompare] = useState([]);
  const [showCompare, setShowCompare] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [chat, setChat] = useState({ open: false, seed: null });
  const [knownShoes, setKnownShoes] = useState({});

  const catalog = useCatalog(filters, searchTerm);
  const brandsData = useOnce("/brands");
  const stats = useOnce("/stats");
  const watchlist = useWatchlist();
  const votes = useVotes();
  const savedShoes = useSavedShoes(watchlist.saved, view === "saved");
  const slowLoad = useSlow(view === "all" && catalog.loading, SLOW_LOAD_MS);

  const brands = brandsData?.brands || [];
  const retailers = stats?.retailers || [];
  const filtersActive = hasActiveFilters(filters);
  const visible = view === "saved" ? savedShoes || [] : catalog.shoes;

  const openShoe = useCallback((shoe) => {
    if (shoe.retailers) setKnownShoes((prev) => ({ ...prev, [shoe.model]: shoe }));
    open(shoePath(shoe.model));
  }, [open]);

  const toggleCompare = useCallback((shoe) => {
    setCompare((prev) => {
      if (prev.some((s) => s.model === shoe.model)) return prev.filter((s) => s.model !== shoe.model);
      return prev.length >= MAX_COMPARE ? prev : [...prev, shoe];
    });
  }, []);

  const clearFilters = useCallback(() => setFilters(EMPTY_FILTERS), []);
  const askAi = useCallback((question) => setChat({ open: true, seed: question }), []);
  const savedByModel = useMemo(() => Object.fromEntries(watchlist.saved.map((s) => [s.model, s])), [watchlist.saved]);

  const setCategory = (category) => setFilters((f) => ({ ...f, category }));

  if (route.name === "privacy" || route.name === "terms") {
    const Page = route.name === "privacy" ? LegalPages : TermsPage;
    return <Suspense fallback={null}><Page onBack={() => navigate("/")} /></Suspense>;
  }

  const renderGrid = () => {
    if (view === "all" && catalog.error) {
      return (
        <div className="status-message status-message--error" role="alert">
          <p>{catalog.error}</p>
          <button className="secondary-btn" onClick={() => setFilters((f) => ({ ...f }))}>Retry</button>
        </div>
      );
    }
    if ((view === "all" && catalog.loading) || (view === "saved" && savedShoes === null)) {
      return (
        <>
          {slowLoad && (
            <p className="waking-note" role="status">Waking up the price server… this can take up to a minute after a quiet spell.</p>
          )}
          <div className="skeleton-grid">{[...Array(6)].map((_, i) => <div key={i} className="skeleton-card" />)}</div>
        </>
      );
    }
    if (view === "saved" && visible.length === 0) {
      return <div className="empty-state"><h3>Nothing saved yet</h3><p>Tap ♡ on any shoe to keep an eye on it. It stays in this browser, no account needed.</p></div>;
    }
    if (visible.length === 0) {
      return <EmptyState searchTerm={searchTerm.trim()} filtersActive={filtersActive} onSearch={setSearchTerm} onClear={clearFilters} />;
    }
    return (
      <>
        <div className="shoe-grid">
          {visible.map((shoe) => (
            <ShoeCard
              key={shoe.model}
              shoe={shoe}
              onOpen={openShoe}
              onCompareToggle={toggleCompare}
              isCompareSelected={compare.some((s) => s.model === shoe.model)}
              canCompare={compare.length < MAX_COMPARE}
              onSaveToggle={watchlist.toggle}
              isSaved={Boolean(savedByModel[shoe.model])}
              priceChange={savedByModel[shoe.model] ? changeSinceSaved(savedByModel[shoe.model], shoe) : null}
              votes={votes}
            />
          ))}
        </div>
        {view === "all" && !searchTerm.trim() && catalog.page < catalog.totalPages && (
          <button className="load-more-btn" onClick={catalog.loadMore} disabled={catalog.loadingMore}>
            {catalog.loadingMore ? "Loading…" : `Load more (${catalog.shoes.length} of ${catalog.total})`}
          </button>
        )}
      </>
    );
  };

  const sidebar = (
    <FilterSidebar filters={filters} onChange={setFilters} onClear={clearFilters} brands={brands} retailers={retailers} />
  );
  const parsedChips = describeFilters(catalog.parsed || {});

  let page = null;
  if (route.name === "galaxy") page = <Galaxy onOpenShoe={openShoe} onBack={() => navigate("/")} />;
  if (route.name === "hunter" && EMAIL_FEATURES) page = <DealHunter onOpenShoe={openShoe} onBack={() => navigate("/")} />;
  if (route.name === "popular") page = <Popular votes={votes} onOpenShoe={openShoe} onBack={() => navigate("/")} />;

  return (
    <div className="app">
      <header className="header">
        <div className="header-title">
          <a href="/" className="site-title-link" onClick={(e) => { e.preventDefault(); navigate("/"); }}>
            <h1 className="site-title">runningshoedeals<span className="site-title-tld">.fyi</span></h1>
          </a>
        </div>
        <p className="header-tagline">Every running shoe deal, with price history that tells you whether to buy or wait.</p>
        <StatsBar stats={stats} />
        <nav className="header-nav" aria-label="Sections">
          {[
            ["/", "Deals", route.name === "home" || route.name === "shoe"],
            ["/popular", "Most loved", route.name === "popular"],
            ...(EMAIL_FEATURES ? [["/hunter", "Deal Hunter", route.name === "hunter"]] : []),
            ["/galaxy", "Shoe map", route.name === "galaxy"],
          ].map(([path, label, active]) => (
            <a key={path} href={path} className={`nav-link ${active ? "nav-link--active" : ""}`}
              aria-current={active ? "page" : undefined}
              onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); navigate(path); } }}>
              {label}
            </a>
          ))}
          <button className="nav-link nav-link--button" onClick={() => setChat({ open: true, seed: null })}>
            Ask the shoe finder
          </button>
        </nav>

        {!page && (
          <>
            <input
              type="search"
              id="search-input"
              name="search"
              placeholder='Try "wide trail shoes under $100" or "Pegasus 41"'
              value={searchTerm}
              onChange={(e) => { setSearchTerm(e.target.value); setView("all"); }}
              className="search-bar"
              autoComplete="off"
              aria-label="Search shoes"
            />
            {parsedChips.length > 0 && searchTerm.trim() && (
              <p className="understood">Searching {parsedChips.map((c) => <span key={c} className="card-chip">{c}</span>)}</p>
            )}
            <div className="category-tabs" role="tablist" aria-label="Shoe type">
              {[[null, "All shoes"], ["road", "Road"], ["trail", "Trail"]].map(([value, label]) => (
                <button key={label} role="tab" aria-selected={view === "all" && filters.category === value}
                  className={`category-tab ${view === "all" && filters.category === value ? "active" : ""}`}
                  onClick={() => { setView("all"); setCategory(value); }}>
                  {label}
                </button>
              ))}
              <button role="tab" aria-selected={view === "saved"} className={`category-tab ${view === "saved" ? "active" : ""}`}
                onClick={() => setView("saved")}>
                ♥ Saved{watchlist.saved.length ? ` (${watchlist.saved.length})` : ""}
              </button>
            </div>
            <button className="mobile-filter-toggle" onClick={() => setShowFilters((v) => !v)} aria-expanded={showFilters}>
              {showFilters ? "Hide filters" : `Filters & sort${filtersActive ? " •" : ""}`}
            </button>
          </>
        )}
      </header>

      <ErrorBoundary>
        <Suspense fallback={<div className="skeleton-grid"><div className="skeleton-card" /></div>}>
          {page || (
            <div className="app-layout">
              {sidebar}
              {showFilters && (
                <div className="mobile-filter-overlay" onClick={() => setShowFilters(false)}>
                  <div className="mobile-filter-panel" onClick={(e) => e.stopPropagation()}>
                    <div className="mobile-filter-header">
                      <h3>Filters & sort</h3>
                      <button onClick={() => setShowFilters(false)} aria-label="Close filters">×</button>
                    </div>
                    {sidebar}
                    <button className="mobile-filter-apply" onClick={() => setShowFilters(false)}>Show results</button>
                  </div>
                </div>
              )}
              <main className="app-container">
                {!catalog.loading && !catalog.error && view === "all" && (
                  <div className="results-count" aria-live="polite">
                    {catalog.total.toLocaleString()} shoe{catalog.total !== 1 ? "s" : ""}{searchTerm.trim() ? " matched" : ""}
                  </div>
                )}
                {renderGrid()}
              </main>
            </div>
          )}

          {route.name === "shoe" && (
            <ShoePage
              key={route.model}
              model={route.model}
              initialShoe={knownShoes[route.model]}
              onClose={goHome}
              onSelect={openShoe}
              onAskAi={askAi}
              isSaved={watchlist.isSaved(route.model)}
              onSaveToggle={watchlist.toggle}
              votes={votes}
            />
          )}
          {showCompare && compare.length >= 2 && <CompareModal shoes={compare} onClose={() => setShowCompare(false)} />}
        </Suspense>
      </ErrorBoundary>

      {compare.length > 0 && (
        <div className="compare-bar">
          <div className="compare-bar-items">
            {compare.map((shoe) => (
              <div key={shoe.model} className="compare-bar-item">
                <span>{shoe.model}</span>
                <button onClick={() => toggleCompare(shoe)} aria-label={`Remove ${shoe.model} from comparison`}>×</button>
              </div>
            ))}
          </div>
          <button className="compare-bar-button" onClick={() => setShowCompare(true)} disabled={compare.length < 2}>
            Compare ({compare.length}/{MAX_COMPARE})
          </button>
          <button className="compare-bar-clear" onClick={() => setCompare([])}>Clear</button>
        </div>
      )}

      <ErrorBoundary message="The chat hit a snag.">
        {chat.open && <ChatPanel seed={chat.seed} onOpenShoe={openShoe} onClose={() => setChat({ open: false, seed: null })} />}
      </ErrorBoundary>
      {!chat.open && (
        <button className="chat-fab" onClick={() => setChat({ open: true, seed: null })} aria-label="Open the AI shoe finder">
          Ask the shoe finder
        </button>
      )}

      <footer className="site-footer">
        <span>© {new Date().getFullYear()} {SITE_NAME}</span>
        <span className="site-footer-sep">·</span>
        <button className="site-footer-link" onClick={() => navigate("/privacy")}>Privacy</button>
        <span className="site-footer-sep">·</span>
        <button className="site-footer-link" onClick={() => navigate("/terms")}>Terms</button>
      </footer>
    </div>
  );
}

export default App;
