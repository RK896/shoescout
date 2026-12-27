import { useEffect, useMemo, useState } from "react";
import { apiFetch } from "../lib/api";
import { historyStats, retailerSeries } from "../lib/priceSeries";

// Matches the cardstock tokens in App.css
const COLORS = ["#d9572b", "#3f7d4e", "#3b6ea5", "#c9962b", "#8a4f7d", "#57514a"];
const THEME = { plotBg: "#fffdf9", grid: "rgba(31,28,24,0.08)", axis: "#8f877c", ink: "#1f1c18", dot: "#fffdf9" };
const W = 400;
const H = 170;
const PAD = { top: 16, right: 12, bottom: 28, left: 46 };
const PLOT_W = W - PAD.left - PAD.right;
const PLOT_H = H - PAD.top - PAD.bottom;

function smoothPath(coords) {
  if (coords.length < 2) return "";
  let d = `M ${coords[0][0]},${coords[0][1]}`;
  for (let i = 1; i < coords.length; i++) {
    const cx = (coords[i - 1][0] + coords[i][0]) / 2;
    d += ` C ${cx},${coords[i - 1][1]} ${cx},${coords[i][1]} ${coords[i][0]},${coords[i][1]}`;
  }
  return d;
}

function buildScales(series, references) {
  const times = series.flatMap((s) => s.points.map((p) => p.date.getTime()));
  const prices = [...series.flatMap((s) => s.points.map((p) => p.price)), ...references.filter(Number.isFinite)];
  const [minT, maxT] = [Math.min(...times), Math.max(...times)];
  const [minP, maxP] = [Math.min(...prices), Math.max(...prices)];
  const pad = (maxP - minP) * 0.12 || 10;
  const [lo, hi] = [Math.max(0, minP - pad), maxP + pad];
  const span = maxT - minT || 1;
  return {
    minT,
    span,
    x: (date) => PAD.left + ((date.getTime() - minT) / span) * PLOT_W,
    y: (price) => PAD.top + PLOT_H - ((price - lo) / (hi - lo)) * PLOT_H,
    grid: [0, 0.33, 0.67, 1].map((t) => lo + (hi - lo) * t),
  };
}

/** Price history with typical-price and all-time-low reference lines. */
export default function PriceHistoryChart({ shoe }) {
  const [history, setHistory] = useState(null);
  const [tooltip, setTooltip] = useState(null);
  const model = shoe.model;

  useEffect(() => {
    let cancelled = false;
    setHistory(null);
    apiFetch(`/shoes/${encodeURIComponent(model)}/price-history`)
      .then((data) => { if (!cancelled) setHistory(Array.isArray(data.history) ? data.history : []); })
      .catch(() => { if (!cancelled) setHistory([]); });
    return () => { cancelled = true; };
  }, [model]);

  const series = useMemo(() => retailerSeries(history), [history]);
  const stats = useMemo(() => historyStats(history), [history]);
  const typical = shoe.typical_price;
  const allTimeLow = shoe.all_time_low ?? stats?.min;

  if (history === null) return <div className="price-history-section price-history-section--loading" aria-busy="true" />;
  if (!stats) return null;

  const hasChart = series.length > 0;
  const scale = hasChart ? buildScales(series, [typical, allTimeLow]) : null;
  const gradientId = `ph-${model.replace(/[^a-zA-Z0-9]/g, "").slice(0, 24)}`;

  const handleMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / rect.width) * W - PAD.left;
    if (relX < 0 || relX > PLOT_W) { setTooltip(null); return; }
    const hover = scale.minT + (relX / PLOT_W) * scale.span;
    const entries = series.map((s, i) => {
      const nearest = s.points.reduce((best, p) => (Math.abs(p.date - hover) < Math.abs(best.date - hover) ? p : best));
      return { retailer: s.retailer, price: nearest.price, date: nearest.date, color: COLORS[i % COLORS.length] };
    });
    setTooltip({ x: PAD.left + relX, date: entries[0]?.date, entries });
  };

  const tickCount = hasChart ? Math.min(4, series[0].points.length) : 0;
  const xTicks = hasChart
    ? Array.from({ length: tickCount }, (_, i) => {
        const t = scale.minT + scale.span * (i / Math.max(tickCount - 1, 1));
        return { date: new Date(t), x: PAD.left + ((t - scale.minT) / scale.span) * PLOT_W };
      })
    : [];

  return (
    <div className="price-history-section">
      <h4>Price history</h4>
      {shoe.buy_signal && (
        <p className={`buy-verdict buy-verdict--${shoe.buy_signal.verdict}`}>{shoe.buy_signal.reason}</p>
      )}

      {hasChart && (
        <div className="price-chart-wrapper" onMouseLeave={() => setTooltip(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} className="price-chart-svg" onMouseMove={handleMove}
            role="img" aria-label={`Price history for ${model}`}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={COLORS[0]} stopOpacity="0.18" />
                <stop offset="100%" stopColor={COLORS[0]} stopOpacity="0" />
              </linearGradient>
            </defs>
            <rect x={PAD.left} y={PAD.top} width={PLOT_W} height={PLOT_H} fill={THEME.plotBg} rx="4" />
            {scale.grid.map((price) => (
              <g key={price}>
                <line x1={PAD.left} x2={PAD.left + PLOT_W} y1={scale.y(price)} y2={scale.y(price)} stroke={THEME.grid} />
                <text x={PAD.left - 6} y={scale.y(price) + 4} textAnchor="end" fontSize="9" fill={THEME.axis}>
                  ${Math.round(price)}
                </text>
              </g>
            ))}

            {Number.isFinite(allTimeLow) && !(Number.isFinite(typical) && typical - allTimeLow < 1) && (
              <g className="chart-ref chart-ref--low">
                <line x1={PAD.left} x2={PAD.left + PLOT_W} y1={scale.y(allTimeLow)} y2={scale.y(allTimeLow)} />
                <text x={PAD.left + PLOT_W - 2} y={scale.y(allTimeLow) - 4} textAnchor="end">low ${Math.round(allTimeLow)}</text>
              </g>
            )}
            {Number.isFinite(typical) && (
              <g className="chart-ref chart-ref--typical">
                <line x1={PAD.left} x2={PAD.left + PLOT_W} y1={scale.y(typical)} y2={scale.y(typical)} />
                <text x={PAD.left + 4} y={scale.y(typical) - 4}>typical ${Math.round(typical)}</text>
              </g>
            )}

            {series.length === 1 && (
              <path
                d={`${smoothPath(series[0].points.map((p) => [scale.x(p.date), scale.y(p.price)]))} L ${scale.x(series[0].points.at(-1).date)},${PAD.top + PLOT_H} L ${scale.x(series[0].points[0].date)},${PAD.top + PLOT_H} Z`}
                fill={`url(#${gradientId})`}
              />
            )}
            {series.map((s, i) => (
              <path key={s.retailer} d={smoothPath(s.points.map((p) => [scale.x(p.date), scale.y(p.price)]))}
                fill="none" stroke={COLORS[i % COLORS.length]} strokeWidth={series.length === 1 ? 2.5 : 2}
                strokeLinecap="round" strokeLinejoin="round" />
            ))}

            {xTicks.map((tick, i) => (
              <text key={i} x={tick.x} y={H - 4} fontSize="8.5" fill={THEME.axis}
                textAnchor={i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle"}>
                {tick.date.toLocaleDateString("en-US", { month: "short", day: "numeric" })}
              </text>
            ))}

            {tooltip && (
              <>
                <line x1={tooltip.x} x2={tooltip.x} y1={PAD.top} y2={PAD.top + PLOT_H}
                  stroke={THEME.ink} strokeDasharray="3,2" opacity="0.45" />
                {tooltip.entries.map((entry) => (
                  <circle key={entry.retailer} cx={tooltip.x} cy={scale.y(entry.price)} r="4.5"
                    fill={entry.color} stroke={THEME.dot} strokeWidth="2" />
                ))}
              </>
            )}
          </svg>

          {tooltip && (
            <div className="price-chart-tooltip" style={{ left: `${Math.min(((tooltip.x - PAD.left) / PLOT_W) * 100, 58)}%` }}>
              <div className="price-chart-tooltip-date">
                {tooltip.date?.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}
              </div>
              {tooltip.entries.map((entry) => (
                <div key={entry.retailer} className="price-chart-tooltip-row">
                  <span className="price-chart-tooltip-dot" style={{ background: entry.color }} />
                  <span className="price-chart-tooltip-retailer">{entry.retailer}</span>
                  <span className="price-chart-tooltip-price">${entry.price.toFixed(2)}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {hasChart && series.length > 1 && (
        <div className="price-chart-legend">
          {series.map((s, i) => (
            <div key={s.retailer} className="price-chart-legend-item">
              <span className="price-chart-legend-dot" style={{ background: COLORS[i % COLORS.length] }} />
              <span>{s.retailer}</span>
            </div>
          ))}
        </div>
      )}

      <div className="price-history-stats">
        <div className="price-stat">
          <span className="price-stat-label">Lowest</span>
          <span className="price-stat-value price-stat--low">${stats.min.toFixed(0)}</span>
        </div>
        <div className="price-stat">
          <span className="price-stat-label">Typical</span>
          <span className="price-stat-value">${(typical ?? stats.avg).toFixed(0)}</span>
        </div>
        <div className="price-stat">
          <span className="price-stat-label">Highest</span>
          <span className="price-stat-value price-stat--high">${stats.max.toFixed(0)}</span>
        </div>
      </div>
    </div>
  );
}
