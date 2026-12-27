import { useEffect, useState } from "react";
import { apiFetch } from "../lib/api";
import { money } from "../lib/format";
import { RetailerList } from "./ShoeCard";
import { DealBadges, Overlay, ShoeImage, Sparkline } from "./primitives";

const MAX_POINTS = 5;

function unique(items) {
  return [...new Set(items)].slice(0, MAX_POINTS);
}

/** Side-by-side: price, deal quality, trend, Reddit sentiment/lifespan/fit, pros & cons. */
export default function CompareModal({ shoes, onClose }) {
  const [reviews, setReviews] = useState(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all(
      shoes.map((shoe) =>
        apiFetch(`/reviews?shoe_model=${encodeURIComponent(shoe.model)}&limit=20`)
          .then((data) => [shoe.model, Array.isArray(data) ? data : []])
          .catch(() => [shoe.model, []]),
      ),
    ).then((entries) => { if (!cancelled) setReviews(Object.fromEntries(entries)); });
    return () => { cancelled = true; };
  }, [shoes]);

  const cheapest = Math.min(...shoes.map((s) => s.best_price ?? Infinity));

  return (
    <Overlay onClose={onClose} label="Compare shoes" className="compare-modal-overlay" panelClassName="compare-modal">
      <button className="compare-modal-close" onClick={onClose} aria-label="Close">×</button>
      <h2 className="compare-modal-title">Compare</h2>
      {!reviews ? (
        <p className="status-message status-message--loading">Loading comparison…</p>
      ) : (
        <div className="compare-grid">
          {shoes.map((shoe) => {
            const list = reviews[shoe.model] || [];
            const stats = shoe.review_stats || {};
            return (
              <div key={shoe.model} className="compare-column">
                <ShoeImage src={shoe.image} alt={shoe.model} />
                <h3>{shoe.model}</h3>
                <p className="compare-brand">{shoe.brand}</p>
                <div className="compare-section">
                  <span className="compare-label">Best price</span>
                  <span className={`compare-price ${shoe.best_price === cheapest ? "compare-price--best" : ""}`}>
                    {money(shoe.best_price)}
                  </span>
                  <DealBadges shoe={shoe} showVerdict />
                </div>
                <div className="compare-section">
                  <span className="compare-label">30-day trend</span>
                  <Sparkline values={shoe.sparkline} width={140} height={32} />
                </div>
                <div className="compare-section">
                  <span className="compare-label">Reddit</span>
                  <span>
                    {list.length} review{list.length !== 1 ? "s" : ""}
                    {stats.positive_pct != null ? ` · ${stats.positive_pct}% positive` : ""}
                  </span>
                  {stats.median_miles && <span>~{stats.median_miles} miles reported</span>}
                  {stats.fit && <span>Fit: {stats.fit}</span>}
                </div>
                {unique(list.flatMap((r) => r.pros || [])).length > 0 && (
                  <div className="compare-section">
                    <span className="compare-label compare-label--pros">Pros</span>
                    <ul className="compare-pros-list">{unique(list.flatMap((r) => r.pros || [])).map((p) => <li key={p}>{p}</li>)}</ul>
                  </div>
                )}
                {unique(list.flatMap((r) => r.cons || [])).length > 0 && (
                  <div className="compare-section">
                    <span className="compare-label compare-label--cons">Cons</span>
                    <ul className="compare-cons-list">{unique(list.flatMap((r) => r.cons || [])).map((c) => <li key={c}>{c}</li>)}</ul>
                  </div>
                )}
                <div className="compare-retailers">
                  <span className="compare-label">Retailers</span>
                  <RetailerList retailers={shoe.retailers} />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Overlay>
  );
}
