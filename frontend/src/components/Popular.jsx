import { useEffect, useState } from "react";
import { apiFetch, errorMessage } from "../lib/api";
import { money, shoePath } from "../lib/format";
import { DealBadges, ShoeImage } from "./primitives";

export function VoteButton({ shoe, votes, compact = false }) {
  const on = votes.hasVoted(shoe.model);
  const count = votes.countFor(shoe);
  return (
    <button
      className={`vote-btn ${on ? "vote-btn--on" : ""} ${compact ? "vote-btn--compact" : ""}`}
      onClick={(e) => { e.stopPropagation(); votes.toggle(shoe.model); }}
      aria-pressed={on}
      aria-label={on ? `Remove your vote for ${shoe.model}` : `Vote for ${shoe.model}`}
      title={on ? "You voted for this shoe" : "Vote: I love this shoe"}
    >
      <span aria-hidden="true">▲</span>
      <span className="vote-count">{count}</span>
    </button>
  );
}

/** Community leaderboard: all-time votes, or this week's most-voted. */
export default function Popular({ votes, onOpenShoe, onBack }) {
  const [period, setPeriod] = useState("all");
  const [state, setState] = useState({ shoes: null, error: null });

  useEffect(() => {
    let cancelled = false;
    setState({ shoes: null, error: null });
    apiFetch(`/popular?period=${period}&limit=50`)
      .then((data) => { if (!cancelled) setState({ shoes: data.shoes, error: null }); })
      .catch((err) => { if (!cancelled) setState({ shoes: [], error: errorMessage(err) }); });
    return () => { cancelled = true; };
  }, [period]);

  return (
    <main className="popular-page">
      <button className="legal-back" onClick={onBack}>← Back to deals</button>
      <p className="eyebrow">Community picks</p>
      <h1 className="page-title">Most-loved running shoes</h1>
      <p className="page-lede">
        Voted by runners who use this site. Tap ▲ on any shoe you'd recommend to a friend; one vote per shoe, and you
        can take it back.
      </p>

      <div className="category-tabs popular-tabs" role="tablist" aria-label="Period">
        {[["all", "All time"], ["week", "This week"]].map(([value, label]) => (
          <button key={value} role="tab" aria-selected={period === value}
            className={`category-tab ${period === value ? "active" : ""}`} onClick={() => setPeriod(value)}>
            {label}
          </button>
        ))}
      </div>

      {state.error && <p className="status-message status-message--error">{state.error}</p>}
      {state.shoes === null && <div className="skeleton-grid"><div className="skeleton-card" /></div>}
      {state.shoes?.length === 0 && !state.error && (
        <div className="empty-state">
          <h3>No votes yet</h3>
          <p>Be the first: open any shoe and tap ▲.</p>
        </div>
      )}

      {state.shoes?.length > 0 && (
        <ol className="leaderboard">
          {state.shoes.map((shoe, i) => (
            <li key={shoe.model} className="leaderboard-row">
              <span className={`leaderboard-rank ${i < 3 ? "leaderboard-rank--top" : ""}`}>{i + 1}</span>
              <a href={shoePath(shoe.model)} className="leaderboard-shoe"
                onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onOpenShoe(shoe); } }}>
                <ShoeImage src={shoe.image} alt={shoe.model} width={96} height={64} />
                <span className="leaderboard-name">
                  <strong>{shoe.model}</strong>
                  <span>{money(shoe.best_price)}{shoe.best_retailer ? ` at ${shoe.best_retailer}` : ""}</span>
                  <DealBadges shoe={shoe} />
                </span>
              </a>
              {period === "all" && shoe.votes_7d > 0 && <span className="leaderboard-trend">+{shoe.votes_7d} this week</span>}
              <VoteButton shoe={shoe} votes={votes} />
            </li>
          ))}
        </ol>
      )}
    </main>
  );
}
