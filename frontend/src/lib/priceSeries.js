/**
 * Turn raw price_history entries into chart-ready series.
 * @typedef {{ retailer?: string, price_value?: number|null, timestamp: string }} HistoryEntry
 * @typedef {{ date: Date, price: number }} Point
 */

const MAX_SERIES = 6;

function dayKey(date) {
  return date.toISOString().slice(0, 10);
}

/**
 * One series per retailer: daily average price, retailers with ≥2 days, most data first.
 * @param {HistoryEntry[]} history
 * @returns {{ retailer: string, points: Point[] }[]}
 */
export function retailerSeries(history) {
  const byRetailer = new Map();
  for (const entry of history || []) {
    const price = entry.price_value;
    if (typeof price !== "number" || !Number.isFinite(price) || price <= 0) continue;
    const date = new Date(entry.timestamp);
    if (Number.isNaN(date.getTime())) continue;
    const retailer = entry.retailer || "Unknown";
    const days = byRetailer.get(retailer) || new Map();
    const key = dayKey(date);
    days.set(key, [...(days.get(key) || []), price]);
    byRetailer.set(retailer, days);
  }
  return [...byRetailer.entries()]
    .map(([retailer, days]) => ({
      retailer,
      points: [...days.entries()]
        .map(([key, prices]) => ({ date: new Date(key), price: prices.reduce((a, b) => a + b, 0) / prices.length }))
        .sort((a, b) => a.date - b.date),
    }))
    .filter((s) => s.points.length >= 2)
    .sort((a, b) => b.points.length - a.points.length)
    .slice(0, MAX_SERIES);
}

/** Min / max / mean over all valid history prices, or null. */
export function historyStats(history) {
  const prices = (history || []).map((h) => h.price_value).filter((p) => typeof p === "number" && Number.isFinite(p) && p > 0);
  if (!prices.length) return null;
  return {
    min: Math.min(...prices),
    max: Math.max(...prices),
    avg: prices.reduce((a, b) => a + b, 0) / prices.length,
  };
}

/** SVG polyline points for a sparkline (values oldest → newest). */
export function sparklinePoints(values, width, height, pad = 2) {
  const clean = (values || []).filter((v) => typeof v === "number" && Number.isFinite(v));
  if (clean.length < 2) return "";
  const min = Math.min(...clean);
  const max = Math.max(...clean);
  const span = max - min || 1;
  return clean
    .map((v, i) => {
      const x = pad + (i / (clean.length - 1)) * (width - pad * 2);
      const y = pad + (1 - (v - min) / span) * (height - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}
