import { useEffect, useRef, useState } from "react";
import { sparklinePoints } from "../lib/priceSeries";

/** Product photo in a paper "tray" (white backgrounds multiply into it). */
export function ShoeImage({ src, alt, width = 240, height = 160 }) {
  const [failed, setFailed] = useState(false);
  return (
    <div className="shoe-img-tray">
      {!src || failed ? (
        <div className="shoe-img-placeholder" aria-hidden="true">👟</div>
      ) : (
        <img
          src={src}
          alt={alt}
          className="shoe-img"
          width={width}
          height={height}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
        />
      )}
    </div>
  );
}

/** Tiny 30-day trend line. Moss when the latest price is below the first, clay when above. */
export function Sparkline({ values, width = 84, height = 24, label }) {
  const points = sparklinePoints(values, width, height);
  if (!points) return null;
  const first = values[0];
  const last = values[values.length - 1];
  const tone = last < first ? "down" : last > first ? "up" : "flat";
  return (
    <svg
      className={`sparkline sparkline--${tone}`}
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      role="img"
      aria-label={label || `30-day price trend: ${tone}`}
    >
      <polyline points={points} fill="none" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const VERDICT_LABEL = { buy: "Good time to buy", wait: "Might drop: wait", fair: "Fair price" };

/** Deal-quality chips: all-time low, % below typical, buy/wait verdict. */
export function DealBadges({ shoe, showVerdict = false }) {
  const verdict = shoe.buy_signal;
  return (
    <div className="deal-badges">
      {shoe.is_all_time_low && <span className="badge badge--atl">All-time low</span>}
      {!shoe.is_all_time_low && shoe.discount_pct >= 5 && (
        <span className="badge badge--discount">{Math.round(shoe.discount_pct)}% below typical</span>
      )}
      {showVerdict && verdict && (
        <span className={`badge badge--verdict badge--${verdict.verdict}`} title={verdict.reason}>
          {VERDICT_LABEL[verdict.verdict] || verdict.verdict}
        </span>
      )}
    </div>
  );
}

/** "💬 14 Reddit reviews · 83% positive · runs small" */
export function ReviewStatsLine({ stats }) {
  if (!stats?.count) return null;
  const parts = [`${stats.count} Reddit review${stats.count > 1 ? "s" : ""}`];
  if (stats.positive_pct !== null && stats.positive_pct !== undefined) parts.push(`${stats.positive_pct}% positive`);
  if (stats.fit) parts.push(stats.fit);
  return <p className="review-stats-line">💬 {parts.join(" · ")}</p>;
}

// Open overlays, innermost last: only the top one reacts to Escape/Tab.
const overlayStack = [];

/**
 * Accessible modal shell: role=dialog, Escape closes, focus moves in and returns on close,
 * Tab stays inside.
 */
export function Overlay({ onClose, label, className = "", panelClassName = "", children }) {
  const panelRef = useRef(null);
  const closeRef = useRef(onClose);

  useEffect(() => {
    closeRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const token = {};
    overlayStack.push(token);
    const previouslyFocused = document.activeElement;
    const panel = panelRef.current;
    const focusables = () =>
      panel ? [...panel.querySelectorAll('a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])')] : [];
    (focusables()[0] || panel)?.focus();

    const onKey = (e) => {
      if (overlayStack[overlayStack.length - 1] !== token) return;
      if (e.key === "Escape") {
        e.stopPropagation();
        closeRef.current();
        return;
      }
      if (e.key !== "Tab") return;
      const items = focusables();
      if (!items.length) return;
      const [first, last] = [items[0], items[items.length - 1]];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    document.addEventListener("keydown", onKey);
    const { overflow } = document.body.style;
    document.body.style.overflow = "hidden";
    return () => {
      overlayStack.splice(overlayStack.indexOf(token), 1);
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
      previouslyFocused?.focus?.();
    };
  }, []);

  return (
    <div className={className} onClick={onClose}>
      <div
        ref={panelRef}
        className={panelClassName}
        role="dialog"
        aria-modal="true"
        aria-label={label}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        {children}
      </div>
    </div>
  );
}
