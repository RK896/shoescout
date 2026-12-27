import { COLOR_OPTIONS, PRICE_CEILING, SIZE_OPTIONS, SORT_OPTIONS, WIDTH_OPTIONS, hasActiveFilters, toggleIn } from "../lib/catalog";

const PRICE_GAP = 10;

/** All catalog filters. `filters` is immutable; every change goes through onChange(next). */
export default function FilterSidebar({ filters, onChange, onClear, brands, retailers }) {
  const set = (patch) => onChange({ ...filters, ...patch });
  const [low, high] = filters.priceRange;

  return (
    <aside className="filter-sidebar" aria-label="Filters">
      <div className="filter-header">
        <h3>Filters</h3>
        {hasActiveFilters(filters) && <button className="clear-filters-btn" onClick={onClear}>Clear all</button>}
      </div>

      <div className="filter-section">
        <h4>Sort by</h4>
        <select className="sort-select" value={filters.sort} onChange={(e) => set({ sort: e.target.value })} aria-label="Sort by">
          {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
      </div>

      <div className="filter-section">
        <h4>Deals</h4>
        <label className="filter-checkbox">
          <input type="checkbox" checked={filters.allTimeLow} onChange={(e) => set({ allTimeLow: e.target.checked })} />
          <span>All-time lows only</span>
        </label>
        <div className="discount-summary">
          <span className="discount-summary-value">{filters.minDiscount}%</span>
          <span className="discount-summary-label">below typical or more</span>
        </div>
        <div className="price-slider-container">
          <input type="range" min="0" max="60" step="5" value={filters.minDiscount} className="price-slider"
            aria-label="Minimum discount" onChange={(e) => set({ minDiscount: Number(e.target.value) })} />
        </div>
      </div>

      <div className="filter-section">
        <h4>Gender</h4>
        <div className="gender-pills" role="group" aria-label="Gender">
          {[["mens", "Men's"], ["womens", "Women's"]].map(([value, label]) => (
            <button key={value} className={`gender-pill ${filters.gender === value ? "active" : ""}`} aria-pressed={filters.gender === value}
              onClick={() => set({ gender: filters.gender === value ? null : value })}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="filter-section">
        <h4>Size & width</h4>
        <div className="filter-row">
          <select className="sort-select" value={filters.size} onChange={(e) => set({ size: e.target.value })} aria-label="Size">
            <option value="">Any size</option>
            {SIZE_OPTIONS.map((size) => <option key={size} value={size}>{size}</option>)}
          </select>
          <select className="sort-select" value={filters.width} onChange={(e) => set({ width: e.target.value })} aria-label="Width">
            {WIDTH_OPTIONS.map((o) => <option key={o.value || "any"} value={o.value}>{o.label}</option>)}
          </select>
        </div>
      </div>

      <div className="filter-section">
        <h4>Color</h4>
        <div className="color-swatches" role="group" aria-label="Color">
          {COLOR_OPTIONS.map((c) => {
            const on = filters.colors.includes(c.value);
            return (
              <button key={c.value} className={`color-swatch ${on ? "color-swatch--on" : ""}`} aria-pressed={on}
                title={c.label} aria-label={c.label} style={{ "--swatch": c.swatch }}
                onClick={() => set({ colors: toggleIn(filters.colors, c.value) })} />
            );
          })}
        </div>
      </div>

      <div className="filter-section">
        <h4>Price</h4>
        <div className="price-range-inputs">
          <span>${low}</span><span>–</span><span>{high >= PRICE_CEILING ? `$${PRICE_CEILING}+` : `$${high}`}</span>
        </div>
        <div className="price-slider-container">
          <input type="range" min="0" max={PRICE_CEILING} step="5" value={low} className="price-slider" aria-label="Minimum price"
            onChange={(e) => set({ priceRange: [Math.min(Number(e.target.value), high - PRICE_GAP), high] })} />
          <input type="range" min="0" max={PRICE_CEILING} step="5" value={high} className="price-slider" aria-label="Maximum price"
            onChange={(e) => set({ priceRange: [low, Math.max(Number(e.target.value), low + PRICE_GAP)] })} />
        </div>
      </div>

      <div className="filter-section">
        <h4>Brand</h4>
        <div className="filter-checkboxes">
          {brands.map(({ brand, model_count: count }) => (
            <label key={brand} className="filter-checkbox">
              <input type="checkbox" checked={filters.brands.includes(brand)}
                onChange={() => set({ brands: toggleIn(filters.brands, brand) })} />
              <span>{brand}</span>
              {count ? <span className="filter-count">({count})</span> : null}
            </label>
          ))}
        </div>
      </div>

      {retailers.length > 0 && (
        <div className="filter-section">
          <h4>Retailer</h4>
          <div className="filter-checkboxes">
            {retailers.map((retailer) => (
              <label key={retailer} className="filter-checkbox">
                <input type="checkbox" checked={filters.retailers.includes(retailer)}
                  onChange={() => set({ retailers: toggleIn(filters.retailers, retailer) })} />
                <span>{retailer}</span>
              </label>
            ))}
          </div>
        </div>
      )}
    </aside>
  );
}
