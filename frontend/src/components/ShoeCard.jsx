import { memo } from "react";
import { SWATCH } from "../lib/catalog";
import { money, parsePrice, shoePath, timeAgo } from "../lib/format";
import { VoteButton } from "./Popular";
import { DealBadges, ReviewStatsLine, ShoeImage, Sparkline } from "./primitives";

const MAX_RETAILERS_ON_CARD = 4;

/** Retailer rows, cheapest first, with "checked Xh ago" freshness. */
export function RetailerList({ retailers, limit = Infinity, onLinkClick }) {
  const sorted = [...(retailers || [])].sort((a, b) => parsePrice(a.price) - parsePrice(b.price));
  return (
    <ul className="retailer-list">
      {sorted.slice(0, limit).map((r) => (
        <li key={r.retailer}>
          <span className="retailer-name">
            <strong>{r.retailer}</strong>
            {r.last_seen && <span className="retailer-checked">checked {timeAgo(r.last_seen)}</span>}
          </span>
          <span className="retailer-price-group">
            <span className="retailer-price">{r.price}</span>
            <a href={r.link} target="_blank" rel="noopener noreferrer sponsored" className="buy-button" onClick={onLinkClick}>
              Buy
            </a>
          </span>
        </li>
      ))}
      {sorted.length > limit && <li className="retailer-more">+{sorted.length - limit} more</li>}
    </ul>
  );
}

function ShoeCard({ shoe, onOpen, onCompareToggle, isCompareSelected, canCompare, onSaveToggle, isSaved, priceChange, votes }) {
  const stop = (e) => e.stopPropagation();
  const open = (e) => {
    if (e.metaKey || e.ctrlKey) return; // let cmd-click open a new tab
    e.preventDefault();
    onOpen(shoe);
  };

  return (
    <article className="shoe-card-wrapper">
      <div className={`shoe-card ${isCompareSelected ? "shoe-card--selected" : ""}`}>
        <div className="card-topline" onClick={stop}>
          <label className="compare-checkbox">
            <input type="checkbox" checked={isCompareSelected} onChange={() => onCompareToggle(shoe)}
              disabled={!isCompareSelected && !canCompare} />
            <span>Compare</span>
          </label>
          <span className="card-actions">
            {votes && <VoteButton shoe={shoe} votes={votes} compact />}
            <button className={`save-toggle ${isSaved ? "save-toggle--on" : ""}`} onClick={() => onSaveToggle(shoe)}
              aria-pressed={isSaved} aria-label={isSaved ? `Remove ${shoe.model} from saved` : `Save ${shoe.model}`}>
              {isSaved ? "♥" : "♡"}
            </button>
          </span>
        </div>

        <a href={shoePath(shoe.model)} className="card-link" onClick={open}>
          <ShoeImage src={shoe.image} alt={shoe.model} />
          <h2>{shoe.model}</h2>
        </a>
        <p className="card-brand-row">
          <span className="brand-name">{shoe.brand}</span>
          {shoe.category && <span className="card-chip">{shoe.category}</span>}
          {shoe.colorway_count > 1 && (
            <span className="card-colors" title={`${shoe.colorway_count} colorways`}>
              {(shoe.color_keys || []).slice(0, 5).map((c) => <i key={c} style={{ background: SWATCH[c] }} />)}
              <span>{shoe.colorway_count} colors</span>
            </span>
          )}
        </p>

        <div className="card-price-row">
          <div>
            <span className="card-best-price">{money(shoe.best_price)}</span>
            {shoe.best_retailer && <span className="card-best-retailer">at {shoe.best_retailer}</span>}
          </div>
          <Sparkline values={shoe.sparkline} />
        </div>
        {priceChange !== null && priceChange !== undefined && priceChange !== 0 && (
          <p className={`saved-change ${priceChange < 0 ? "saved-change--down" : "saved-change--up"}`}>
            {priceChange < 0 ? "↓" : "↑"} {money(Math.abs(priceChange))} since you saved it
          </p>
        )}
        <DealBadges shoe={shoe} />
        <ReviewStatsLine stats={shoe.review_stats} />

        <RetailerList retailers={shoe.retailers} limit={MAX_RETAILERS_ON_CARD} onLinkClick={stop} />

        <div className="shoe-card-buttons">
          <a href={shoePath(shoe.model)} className="reviews-toggle-button" onClick={open}>Details & reviews</a>
        </div>
      </div>
    </article>
  );
}

export default memo(ShoeCard);
