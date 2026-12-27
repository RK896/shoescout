import { describe, expect, it } from "vitest";
import { EMPTY_FILTERS, catalogQuery, hasActiveFilters, toggleIn } from "../lib/catalog";
import { toHistory } from "../lib/chat";
import { bestPrice, describeFilters, money, parsePrice, shoePath, timeAgo } from "../lib/format";
import { historyStats, retailerSeries, sparklinePoints } from "../lib/priceSeries";
import { parseRoute } from "../lib/router";
import { changeSinceSaved, loadWatchlist, toggleSaved } from "../lib/watchlist";

describe("format", () => {
  it("parses prices", () => {
    expect(parsePrice("$1,299.99")).toBe(1299.99);
    expect(parsePrice(null)).toBe(Infinity);
  });
  it("prefers server best_price, falls back to retailers", () => {
    expect(bestPrice({ best_price: 90, retailers: [{ price: "$10" }] })).toBe(90);
    expect(bestPrice({ retailers: [{ price: "$120" }, { price: "$95.50" }] })).toBe(95.5);
  });
  it("formats money and missing values", () => {
    expect(money(89.5)).toBe("$89.50");
    expect(money(Infinity)).toBe("N/A");
  });
  it("time ago treats naive server timestamps as UTC", () => {
    const now = new Date("2026-12-26T12:00:00Z");
    expect(timeAgo("2026-12-26T09:00:00", now)).toBe("3 hours ago");
    expect(timeAgo("2026-12-26T11:59:30Z", now)).toBe("just now");
  });
  it("describes parsed filters", () => {
    expect(describeFilters({ max_price: 100, category: "trail", width: "wide" })).toEqual(["trail", "wide width", "under $100"]);
  });
  it("encodes shoe paths", () => {
    expect(shoePath("Speedgoat 6 / GTX")).toBe("/shoe/Speedgoat%206%20%2F%20GTX");
  });
});

describe("router", () => {
  it("round-trips shoe paths", () => {
    expect(parseRoute(shoePath("Nike Pegasus 41"))).toEqual({ name: "shoe", model: "Nike Pegasus 41" });
  });
  it("names static pages and defaults home", () => {
    expect(parseRoute("/galaxy/")).toEqual({ name: "galaxy" });
    expect(parseRoute("/nope")).toEqual({ name: "home" });
    expect(parseRoute("/shoe/%E0%A4%A")).toEqual({ name: "home" });
  });
});

describe("catalog query", () => {
  it("sends only non-default filters", () => {
    expect(catalogQuery(EMPTY_FILTERS)).toBe("page=1&limit=24&sort=featured");
  });
  it("joins multi-selects and maps every filter", () => {
    const query = new URLSearchParams(catalogQuery({
      ...EMPTY_FILTERS, brands: ["Nike", "HOKA"], retailers: ["Zappos"], size: "10.5", width: "wide",
      minDiscount: 20, priceRange: [50, 150], allTimeLow: true, sort: "discount", gender: "womens", category: "trail",
    }, 3));
    expect(Object.fromEntries(query)).toEqual({
      page: "3", limit: "24", sort: "discount", brand: "Nike,HOKA", retailer: "Zappos", gender: "womens",
      category: "trail", size: "10.5", width: "wide", min_discount: "20", min_price: "50", max_price: "150",
      all_time_low: "true",
    });
  });
  it("detects active filters and toggles immutably", () => {
    expect(hasActiveFilters(EMPTY_FILTERS)).toBe(false);
    expect(hasActiveFilters({ ...EMPTY_FILTERS, sort: "price_asc" })).toBe(false);
    expect(hasActiveFilters({ ...EMPTY_FILTERS, allTimeLow: true })).toBe(true);
    const list = ["a"];
    expect(toggleIn(list, "b")).toEqual(["a", "b"]);
    expect(toggleIn(list, "a")).toEqual([]);
    expect(list).toEqual(["a"]);
  });
});

describe("price series", () => {
  const history = [
    { retailer: "A", price_value: 100, timestamp: "2026-12-01T01:00:00Z" },
    { retailer: "A", price_value: 120, timestamp: "2026-12-01T13:00:00Z" },
    { retailer: "A", price_value: 90, timestamp: "2026-12-02T01:00:00Z" },
    { retailer: "B", price_value: 80, timestamp: "2026-12-02T01:00:00Z" },
    { retailer: "A", price_value: null, timestamp: "2026-12-03T01:00:00Z" },
  ];
  it("averages per day and drops single-day retailers", () => {
    const [a, ...rest] = retailerSeries(history);
    expect(rest).toEqual([]);
    expect(a.points.map((p) => p.price)).toEqual([110, 90]);
  });
  it("computes stats over valid prices", () => {
    expect(historyStats(history)).toEqual({ min: 80, max: 120, avg: 97.5 });
    expect(historyStats([])).toBeNull();
  });
  it("builds sparkline points within bounds", () => {
    expect(sparklinePoints([1], 10, 10)).toBe("");
    expect(sparklinePoints([10, 5, 10], 100, 20)).toBe("2.0,2.0 50.0,18.0 98.0,2.0");
  });
});

describe("watchlist", () => {
  it("toggles and records the price at save time", () => {
    const shoe = { model: "X", best_price: 100 };
    const saved = toggleSaved([], shoe, new Date("2026-12-26T00:00:00Z"));
    expect(saved).toEqual([{ model: "X", brand: undefined, image: undefined, savedPrice: 100, savedAt: "2026-12-26T00:00:00.000Z" }]);
    expect(toggleSaved(saved, shoe)).toEqual([]);
    expect(changeSinceSaved(saved[0], { best_price: 85 })).toBe(-15);
  });
  it("survives corrupt storage", () => {
    expect(loadWatchlist({ getItem: () => "{nope" })).toEqual([]);
    expect(loadWatchlist({ getItem: () => JSON.stringify([{ model: "A" }, 5]) })).toEqual([{ model: "A" }]);
  });
});

describe("chat history", () => {
  it("skips greeting and errors, caps length", () => {
    const messages = [
      { role: "assistant", text: "hi" },
      { role: "user", text: "road shoe" },
      { role: "assistant", text: "oops", error: true },
      { role: "assistant", text: "x".repeat(3000) },
    ];
    const history = toHistory(messages);
    expect(history[0]).toEqual({ role: "user", content: "road shoe" });
    expect(history).toHaveLength(2);
    expect(history[1].content).toHaveLength(2000);
  });
});
