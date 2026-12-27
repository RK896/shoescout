/**
 * Catalog filter state ↔ /shoes query params. Every filter runs server-side.
 * @typedef {{
 *   brands: string[], retailers: string[], gender: string|null, category: string|null,
 *   size: string, width: string, minDiscount: number, priceRange: [number, number],
 *   allTimeLow: boolean, colors: string[], sort: string
 * }} Filters
 */

export const PRICE_CEILING = 300;
export const PAGE_SIZE = 24;

export const SORT_OPTIONS = [
  { value: "featured", label: "Featured" },
  { value: "discount", label: "Biggest discount" },
  { value: "price_asc", label: "Price: low to high" },
  { value: "price_desc", label: "Price: high to low" },
  { value: "name", label: "Brand & name" },
];

export const SIZE_OPTIONS = Array.from({ length: 23 }, (_, i) => {
  const size = 5 + i * 0.5;
  return Number.isInteger(size) ? String(size) : size.toFixed(1);
});

/** Color filter buckets (match backend identity.COLOR_ORDER) with swatch fills. */
export const COLOR_OPTIONS = [
  { value: "black", label: "Black", swatch: "#1f1c18" },
  { value: "white", label: "White", swatch: "#fbf8f2" },
  { value: "grey", label: "Grey", swatch: "#9a958d" },
  { value: "blue", label: "Blue", swatch: "#3b6ea5" },
  { value: "red", label: "Red", swatch: "#c23b2b" },
  { value: "green", label: "Green", swatch: "#3f7d4e" },
  { value: "orange", label: "Orange", swatch: "#e07b2e" },
  { value: "yellow", label: "Yellow", swatch: "#e2c13a" },
  { value: "pink", label: "Pink", swatch: "#e48aa6" },
  { value: "purple", label: "Purple", swatch: "#7d5a9a" },
  { value: "brown", label: "Brown / tan", swatch: "#a07a52" },
];
export const SWATCH = Object.fromEntries(COLOR_OPTIONS.map((c) => [c.value, c.swatch]));

export const WIDTH_OPTIONS = [
  { value: "", label: "Any" },
  { value: "narrow", label: "Narrow" },
  { value: "standard", label: "Standard" },
  { value: "wide", label: "Wide" },
];

/** @type {Filters} */
export const EMPTY_FILTERS = Object.freeze({
  brands: [],
  retailers: [],
  gender: null,
  category: null,
  size: "",
  width: "",
  minDiscount: 0,
  priceRange: [0, PRICE_CEILING],
  allTimeLow: false,
  colors: [],
  sort: "featured",
});

/** @param {Filters} filters @param {number} page @returns {string} */
export function catalogQuery(filters, page = 1) {
  const params = new URLSearchParams({ page: String(page), limit: String(PAGE_SIZE), sort: filters.sort });
  if (filters.brands.length) params.set("brand", filters.brands.join(","));
  if (filters.retailers.length) params.set("retailer", filters.retailers.join(","));
  if (filters.gender) params.set("gender", filters.gender);
  if (filters.category) params.set("category", filters.category);
  if (filters.size) params.set("size", filters.size);
  if (filters.width) params.set("width", filters.width);
  if (filters.minDiscount > 0) params.set("min_discount", String(filters.minDiscount));
  if (filters.priceRange[0] > 0) params.set("min_price", String(filters.priceRange[0]));
  if (filters.priceRange[1] < PRICE_CEILING) params.set("max_price", String(filters.priceRange[1]));
  if (filters.allTimeLow) params.set("all_time_low", "true");
  if (filters.colors?.length) params.set("color", filters.colors.join(","));
  return params.toString();
}

/** True when anything differs from the defaults (sort excluded). */
export function hasActiveFilters(filters) {
  return (
    filters.brands.length > 0 ||
    filters.retailers.length > 0 ||
    filters.gender !== null ||
    filters.category !== null ||
    filters.size !== "" ||
    filters.width !== "" ||
    filters.minDiscount > 0 ||
    filters.priceRange[0] > 0 ||
    filters.priceRange[1] < PRICE_CEILING ||
    filters.allTimeLow ||
    (filters.colors?.length ?? 0) > 0
  );
}

/** Immutable list toggle. */
export function toggleIn(list, value) {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}
