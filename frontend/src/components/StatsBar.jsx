import { timeAgo } from "../lib/format";
import { Sparkline } from "./primitives";

/** Header freshness + "price index" ticker (avg price of the 100 most-listed shoes, rebased to 100). */
export default function StatsBar({ stats }) {
  if (!stats) return <p className="header-updated">Prices updated every 6 hours · AI search · Reddit reviews</p>;
  const index = stats.price_index || {};
  const series = (index.series || []).map((p) => p.value);
  const change = index.change_30d;

  return (
    <div className="stats-bar">
      {stats.last_updated && <span>Prices checked {timeAgo(stats.last_updated)}</span>}
      <span>{stats.shoe_count?.toLocaleString()} shoes · {stats.retailers?.length || 0} retailers</span>
      {stats.all_time_low_count > 0 && <span>{stats.all_time_low_count} at all-time lows</span>}
      {series.length > 1 && (
        <span className="price-index" title="Average price of the 100 most-listed shoes, rebased to 100 ninety days ago">
          Price index
          <Sparkline values={series} width={64} height={18} label="Price index, last 90 days" />
          {change !== null && change !== undefined && (
            <strong className={change < 0 ? "index-down" : "index-up"}>
              {change < 0 ? "▼" : "▲"} {Math.abs(change)}% this month
            </strong>
          )}
        </span>
      )}
    </div>
  );
}
