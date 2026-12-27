import { useEffect, useState } from "react";
import { apiFetch, errorMessage } from "../lib/api";
import { SWATCH } from "../lib/catalog";
import { EMAIL_FEATURES } from "../lib/features";
import { money, SITE_NAME } from "../lib/format";
import PriceAlertModal from "./PriceAlertModal";
import PriceHistoryChart from "./PriceHistoryChart";
import { VoteButton } from "./Popular";
import { RetailerList } from "./ShoeCard";
import { DealBadges, Overlay, ReviewStatsLine, ShoeImage } from "./primitives";

const REVIEW_LIMIT = 8;
const SIMILAR_LIMIT = 4;

function useJson(path) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  useEffect(() => {
    let cancelled = false;
    if (!path) {
      setState({ data: null, error: null, loading: false });
      return undefined;
    }
    setState({ data: null, error: null, loading: true });
    apiFetch(path)
      .then((data) => { if (!cancelled) setState({ data, error: null, loading: false }); })
      .catch((error) => { if (!cancelled) setState({ data: null, error: errorMessage(error), loading: false }); });
    return () => { cancelled = true; };
  }, [path]);
  return state;
}

function Reviews({ model, onAskAi }) {
  const { data, loading, error } = useJson(`/reviews?shoe_model=${encodeURIComponent(model)}&limit=${REVIEW_LIMIT}`);
  if (loading) return <p className="status-message status-message--loading">Loading reviews…</p>;
  if (error) return <p className="status-message status-message--error">{error}</p>;
  if (!data?.length) {
    return (
      <div className="status-message status-message--empty">
        <p>No Reddit reviews for this shoe yet.</p>
        <button className="secondary-btn" onClick={onAskAi}>Ask the AI about it instead</button>
      </div>
    );
  }
  return (
    <ul className="reviews-list">
      {data.map((review) => (
        <li key={review.post_url} className="review-item">
          <strong>{review.post_title}</strong>
          {(review.miles_reported || review.fit) && (
            <p className="review-meta">
              {review.miles_reported ? `${review.miles_reported} miles in` : ""}
              {review.miles_reported && review.fit ? " · " : ""}
              {review.fit || ""}
            </p>
          )}
          {review.summary && <p className="review-summary">{review.summary}</p>}
          {review.pros?.length > 0 && (
            <div className="review-pros">
              <span className="review-pros-label">✓ Pros</span>
              <ul>{review.pros.map((pro) => <li key={pro}>{pro}</li>)}</ul>
            </div>
          )}
          {review.cons?.length > 0 && (
            <div className="review-cons">
              <span className="review-cons-label">✗ Cons</span>
              <ul>{review.cons.map((con) => <li key={con}>{con}</li>)}</ul>
            </div>
          )}
          <a href={review.post_url} target="_blank" rel="noopener noreferrer" className="review-link">
            Read it on Reddit →
          </a>
        </li>
      ))}
    </ul>
  );
}

function SimilarShoes({ model, onSelect }) {
  const { data } = useJson(`/shoes/${encodeURIComponent(model)}/similar?limit=${SIMILAR_LIMIT}`);
  if (!data?.length) return null;
  return (
    <div className="similar-shoes">
      <h4>Similar shoes</h4>
      <div className="similar-shoes-grid">
        {data.map((s) => (
          <button key={s.model} className="similar-shoe-card" onClick={() => onSelect(s)} title={`View ${s.model}`}>
            <ShoeImage src={s.image} alt={s.model} />
            <span className="similar-shoe-name">{s.model}</span>
            <span className="similar-shoe-price">{money(s.best_price)}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/** Every colorway we've seen, cheapest first, each linking to its own cheapest listing. */
function Colorways({ colorways }) {
  const [showAll, setShowAll] = useState(false);
  if (!colorways?.length) return null;
  const visible = showAll ? colorways : colorways.slice(0, 8);
  return (
    <div className="colorways">
      <h4>{colorways.length} colorway{colorways.length > 1 ? "s" : ""}</h4>
      <div className="colorway-grid">
        {visible.map((c) => (
          <a key={c.name} className="colorway" href={c.link || undefined} target="_blank" rel="noopener noreferrer sponsored">
            <ShoeImage src={c.image} alt={c.name} width={120} height={80} />
            <span className="colorway-name">
              {(c.colors || []).map((k) => <i key={k} style={{ background: SWATCH[k] }} />)}
              {c.name}
            </span>
            {c.price_value ? <span className="colorway-price">{money(c.price_value)}{c.retailer ? ` · ${c.retailer}` : ""}</span> : null}
          </a>
        ))}
      </div>
      {colorways.length > 8 && (
        <button className="secondary-btn" onClick={() => setShowAll((v) => !v)}>
          {showAll ? "Show fewer" : `Show all ${colorways.length}`}
        </button>
      )}
    </div>
  );
}

function CopyLinkButton() {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };
  return <button className="secondary-btn" onClick={copy}>{copied ? "Link copied ✓" : "Copy link"}</button>;
}

/** Full shoe view at /shoe/:model. Uses the card we already have, else fetches /shoe. */
export default function ShoePage({ model, initialShoe, onClose, onSelect, onAskAi, isSaved, onSaveToggle, votes }) {
  const fetched = useJson(`/shoe?model=${encodeURIComponent(model)}`);
  const shoe = fetched.data || initialShoe;
  const colorwayData = fetched.data?.colorways;
  const [showAlert, setShowAlert] = useState(false);

  useEffect(() => {
    const previous = document.title;
    document.title = `${model} price history & deals · ${SITE_NAME}`;
    return () => { document.title = previous; };
  }, [model]);

  return (
    <Overlay onClose={onClose} label={model} className="reviews-popout-overlay" panelClassName="reviews-popout-panel">
      <button className="reviews-popout-close" onClick={onClose} aria-label="Close">×</button>
      {!shoe ? (
        <div className="shoe-page-status">
          {fetched.loading ? <p className="status-message status-message--loading">Loading…</p>
            : <p className="status-message status-message--error">{fetched.error === "Shoe not found" ? "We don't track that shoe (anymore)." : fetched.error}</p>}
        </div>
      ) : (
        <>
          <div className="reviews-popout-left">
            <div className="shoe-card reviews-popout-card">
              <ShoeImage src={shoe.image} alt={shoe.model} />
              <h2>{shoe.model}</h2>
              <p className="card-brand-row"><span className="brand-name">{shoe.brand}</span></p>
              <div className="card-price-row">
                <span className="card-best-price">{money(shoe.best_price)}</span>
                {shoe.best_retailer && <span className="card-best-retailer">at {shoe.best_retailer}</span>}
              </div>
              <DealBadges shoe={shoe} showVerdict />
              <ReviewStatsLine stats={shoe.review_stats} />
              {shoe.review_stats?.median_miles && (
                <p className="lifespan-line">
                  Runners report ~{shoe.review_stats.median_miles} miles ({shoe.review_stats.miles_reports} report{shoe.review_stats.miles_reports > 1 ? "s" : ""})
                </p>
              )}
              {shoe.available_sizes?.length > 0 && (
                <p className="sizes-line">Sizes in stock: {shoe.available_sizes.slice(0, 18).join(", ")}</p>
              )}
              <RetailerList retailers={shoe.retailers} />
              <div className="shoe-page-actions">
                {votes && <VoteButton shoe={shoe} votes={votes} />}
                {EMAIL_FEATURES && <button className="alert-toggle-button" onClick={() => setShowAlert(true)}>Price alert</button>}
                <button className="secondary-btn" onClick={() => onSaveToggle(shoe)} aria-pressed={isSaved}>
                  {isSaved ? "Saved" : "Save"}
                </button>
                <CopyLinkButton />
              </div>
              <Colorways colorways={colorwayData} />
              <PriceHistoryChart shoe={shoe} />
            </div>
          </div>
          <div className="reviews-popout-right">
            <h3>What runners say</h3>
            <Reviews model={shoe.model} onAskAi={() => onAskAi(`What do you know about the ${shoe.model}? Is it worth it at ${money(shoe.best_price)}?`)} />
            <SimilarShoes model={shoe.model} onSelect={onSelect} />
          </div>
        </>
      )}
      {showAlert && shoe && <PriceAlertModal shoe={shoe} onClose={() => setShowAlert(false)} />}
    </Overlay>
  );
}
