import { useEffect, useMemo, useState } from "react";
import { apiFetch, errorMessage } from "../lib/api";
import { money } from "../lib/format";

// Validated (dataviz validator, light, #fffdf9): clay ↔ blue ΔE 28, CVD 18.4.
const CATEGORY_COLORS = { road: "#d9572b", trail: "#3b6ea5" };
const OTHER_COLOR = "#b3aa9c";
const W = 800;
const H = 520;
const PAD = 24;
const R = 4.5;
const HIT_R = 9;

const toX = (x) => PAD + ((x + 1) / 2) * (W - PAD * 2);
const toY = (y) => PAD + ((1 - y) / 2) * (H - PAD * 2);

/** "Shoe Galaxy": every shoe placed by embedding similarity; neighbors are alike. */
export default function Galaxy({ onOpenShoe, onBack }) {
  const [points, setPoints] = useState(null);
  const [error, setError] = useState(null);
  const [hover, setHover] = useState(null);
  const [query, setQuery] = useState("");
  const [showList, setShowList] = useState(false);

  useEffect(() => {
    apiFetch("/galaxy")
      .then((data) => setPoints(data.points || []))
      .catch((err) => setError(errorMessage(err)));
  }, []);

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q || !points) return null;
    return new Set(points.filter((p) => `${p.brand} ${p.model}`.toLowerCase().includes(q)).map((p) => p.model));
  }, [points, query]);

  if (error) return <main className="galaxy-page"><p className="status-message status-message--error">{error}</p></main>;

  return (
    <main className="galaxy-page">
      <button className="legal-back" onClick={onBack}>← Back to deals</button>
      <h1 className="page-title">Shoe Galaxy</h1>
      <p className="page-lede">
        Every shoe we track, placed by how similar its description and reviews are. Neighbors are alike: find a shoe you
        love, then look at what's around it.
      </p>

      <div className="galaxy-controls">
        <input className="search-bar galaxy-search" placeholder="Highlight a shoe, e.g. pegasus" value={query}
          onChange={(e) => setQuery(e.target.value)} aria-label="Highlight shoes" />
        <div className="galaxy-legend" aria-label="Legend">
          <span><i style={{ background: CATEGORY_COLORS.road }} /> Road</span>
          <span><i style={{ background: CATEGORY_COLORS.trail }} /> Trail</span>
          <span><i style={{ background: OTHER_COLOR }} /> Other</span>
          <span><i className="legend-ring" /> On sale</span>
        </div>
      </div>

      {!points ? (
        <div className="galaxy-canvas galaxy-canvas--loading" aria-busy="true" />
      ) : points.length === 0 ? (
        <p className="status-message status-message--empty">The map appears after the next catalog refresh.</p>
      ) : (
        <div className="galaxy-canvas" onMouseLeave={() => setHover(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Map of ${points.length} shoes by similarity`}>
            {points.map((p) => {
              const dim = matches && !matches.has(p.model);
              const color = CATEGORY_COLORS[p.category] || OTHER_COLOR;
              return (
                <g key={p.model} className="galaxy-point" opacity={dim ? 0.12 : 1}
                  onMouseEnter={() => setHover(p)} onClick={() => onOpenShoe({ model: p.model })}>
                  <circle cx={toX(p.x)} cy={toY(p.y)} r={HIT_R} fill="transparent" />
                  <circle cx={toX(p.x)} cy={toY(p.y)} r={matches?.has(p.model) ? R + 2 : R} fill={color}
                    stroke={p.discount >= 10 ? "#1f1c18" : "#fffdf9"} strokeWidth={p.discount >= 10 ? 1.75 : 1.5} />
                </g>
              );
            })}
          </svg>
          {hover && (
            <div className="galaxy-tooltip" style={{ left: `${(toX(hover.x) / W) * 100}%`, top: `${(toY(hover.y) / H) * 100}%` }}>
              <strong>{hover.model}</strong>
              <span>{hover.brand} · {money(hover.price)}{hover.discount >= 5 ? ` · ${Math.round(hover.discount)}% below typical` : ""}</span>
            </div>
          )}
        </div>
      )}

      {points?.length > 0 && (
        <div className="galaxy-list">
          <button className="secondary-btn" onClick={() => setShowList((v) => !v)} aria-expanded={showList}>
            {showList ? "Hide list" : "Show as a list"}
          </button>
          {showList && (
            <table className="data-table">
              <thead><tr><th>Shoe</th><th>Brand</th><th>Type</th><th>Price</th></tr></thead>
              <tbody>
                {[...points].sort((a, b) => a.model.localeCompare(b.model)).map((p) => (
                  <tr key={p.model}>
                    <td><button className="link-btn" onClick={() => onOpenShoe({ model: p.model })}>{p.model}</button></td>
                    <td>{p.brand}</td><td>{p.category || "—"}</td><td>{money(p.price)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </main>
  );
}
