export const SITE_NAME = "runningshoedeals.fyi";

/** Parse "$1,299.99" → 1299.99; Infinity when absent. @param {string|undefined|null} text */
export function parsePrice(text) {
  if (!text) return Infinity;
  const match = String(text).match(/[\d,.]+/);
  return match ? parseFloat(match[0].replace(/,/g, "")) : Infinity;
}

/** Lowest current price for a shoe: prefers the server-computed best_price. */
export function bestPrice(shoe) {
  if (typeof shoe?.best_price === "number") return shoe.best_price;
  const prices = (shoe?.retailers || []).map((r) => parsePrice(r.price));
  return prices.length ? Math.min(...prices) : Infinity;
}

/** @param {number|null|undefined} value @param {number} [digits] */
export function money(value, digits = 2) {
  if (value === null || value === undefined || !Number.isFinite(value)) return "N/A";
  return `$${value.toFixed(digits)}`;
}

const UNITS = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

/** "3 hours ago". @param {string|Date|null|undefined} value @param {Date} [now] */
export function timeAgo(value, now = new Date()) {
  if (!value) return "";
  const then = new Date(typeof value === "string" && !/[zZ]|[+-]\d\d:?\d\d$/.test(value) ? `${value}Z` : value);
  const seconds = Math.max(0, (now.getTime() - then.getTime()) / 1000);
  for (const [unit, size] of UNITS) {
    const count = Math.floor(seconds / size);
    if (count >= 1) return `${count} ${unit}${count > 1 ? "s" : ""} ago`;
  }
  return "just now";
}

/** URL path for a shoe's page. */
export function shoePath(model) {
  return `/shoe/${encodeURIComponent(model)}`;
}

/** Human label for parsed search filters, e.g. {max_price: 100} → "under $100". */
export function describeFilters(filters = {}) {
  const parts = [];
  if (filters.brand) parts.push(filters.brand);
  if (filters.gender) parts.push(filters.gender === "womens" ? "women's" : "men's");
  if (filters.category) parts.push(filters.category);
  if (filters.width) parts.push(`${filters.width} width`);
  if (filters.size) parts.push(`size ${filters.size}`);
  if (filters.min_price && filters.max_price) parts.push(`$${filters.min_price}–$${filters.max_price}`);
  else if (filters.max_price) parts.push(`under $${filters.max_price}`);
  else if (filters.min_price) parts.push(`over $${filters.min_price}`);
  if (filters.min_discount) parts.push("on sale");
  return parts;
}
