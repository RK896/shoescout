import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import FilterSidebar from "../components/FilterSidebar";
import ShoeCard from "../components/ShoeCard";
import { DealBadges, Overlay, ReviewStatsLine, Sparkline } from "../components/primitives";
import { EMPTY_FILTERS } from "../lib/catalog";

afterEach(cleanup);

const shoe = {
  model: "Nike Pegasus 41", brand: "Nike", category: "road", best_price: 89.99, best_retailer: "Zappos",
  is_all_time_low: true, sparkline: [120, 110, 89.99],
  review_stats: { count: 14, positive_pct: 83, fit: "runs small" },
  retailers: [
    { retailer: "Nike", price: "$130.00", link: "https://nike.example" },
    { retailer: "Zappos", price: "$89.99", link: "https://zappos.example", last_seen: new Date().toISOString() },
  ],
};

const cardProps = {
  shoe, onOpen: vi.fn(), onCompareToggle: vi.fn(), isCompareSelected: false, canCompare: true,
  onSaveToggle: vi.fn(), isSaved: false, priceChange: null,
};

describe("ShoeCard", () => {
  it("shows best price, badges, review stats and cheapest retailer first", () => {
    render(<ShoeCard {...cardProps} />);
    expect(document.querySelector(".card-best-price").textContent).toBe("$89.99");
    expect(screen.getByText("All-time low")).toBeTruthy();
    expect(screen.getByText(/14 Reddit reviews · 83% positive · runs small/)).toBeTruthy();
    const names = screen.getAllByRole("listitem").map((li) => li.querySelector("strong")?.textContent);
    expect(names).toEqual(["Zappos", "Nike"]);
  });

  it("opens the shoe page via a real link, and saves", () => {
    const onOpen = vi.fn();
    const onSaveToggle = vi.fn();
    render(<ShoeCard {...cardProps} onOpen={onOpen} onSaveToggle={onSaveToggle} />);
    const link = screen.getByRole("link", { name: /Nike Pegasus 41/ });
    expect(link.getAttribute("href")).toBe("/shoe/Nike%20Pegasus%2041");
    fireEvent.click(link);
    expect(onOpen).toHaveBeenCalledWith(shoe);
    fireEvent.click(screen.getByRole("button", { name: "Save Nike Pegasus 41" }));
    expect(onSaveToggle).toHaveBeenCalledWith(shoe);
  });

  it("shows price change since saving", () => {
    render(<ShoeCard {...cardProps} isSaved priceChange={-12} />);
    expect(screen.getByText(/↓ \$12.00 since you saved it/)).toBeTruthy();
  });
});

describe("primitives", () => {
  it("badges discount when not an all-time low, verdict on demand", () => {
    render(<DealBadges shoe={{ discount_pct: 22.4, buy_signal: { verdict: "wait", reason: "r" } }} showVerdict />);
    expect(screen.getByText("22% below typical")).toBeTruthy();
    expect(screen.getByText("Might drop: wait")).toBeTruthy();
  });
  it("hides empty review stats and short sparklines", () => {
    const { container } = render(<><ReviewStatsLine stats={{ count: 0 }} /><Sparkline values={[1]} /></>);
    expect(container.innerHTML).toBe("");
  });
  it("overlay closes on Escape and labels the dialog", () => {
    const onClose = vi.fn();
    render(<Overlay onClose={onClose} label="Test dialog"><button>inside</button></Overlay>);
    expect(screen.getByRole("dialog", { name: "Test dialog" })).toBeTruthy();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

describe("FilterSidebar", () => {
  it("emits immutable updates", () => {
    const onChange = vi.fn();
    render(<FilterSidebar filters={EMPTY_FILTERS} onChange={onChange} onClear={vi.fn()}
      brands={[{ brand: "HOKA", model_count: 3 }]} retailers={["Zappos"]} />);
    fireEvent.click(screen.getByLabelText(/HOKA/));
    expect(onChange).toHaveBeenLastCalledWith({ ...EMPTY_FILTERS, brands: ["HOKA"] });
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "discount" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...EMPTY_FILTERS, sort: "discount" });
    expect(EMPTY_FILTERS.brands).toEqual([]);
  });
});

describe("VoteButton", () => {
  it("shows the count and toggles via the votes hook", async () => {
    const { VoteButton } = await import("../components/Popular");
    const votes = { hasVoted: () => false, countFor: () => 7, toggle: vi.fn() };
    render(<VoteButton shoe={{ model: "Ghost 17" }} votes={votes} />);
    const button = screen.getByRole("button", { name: "Vote for Ghost 17" });
    expect(button.textContent).toContain("7");
    fireEvent.click(button);
    expect(votes.toggle).toHaveBeenCalledWith("Ghost 17");
  });
});
