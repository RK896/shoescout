import { useState } from "react";
import { apiPost, errorMessage } from "../lib/api";
import { bestPrice, money } from "../lib/format";
import { Overlay } from "./primitives";

const SUGGESTED_DISCOUNT = 0.9;

export default function PriceAlertModal({ shoe, onClose }) {
  const current = bestPrice(shoe);
  const suggested = Number.isFinite(current) ? Math.floor(current * SUGGESTED_DISCOUNT) : "";
  const [email, setEmail] = useState("");
  const [target, setTarget] = useState(suggested);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setResult(null);
    try {
      const data = await apiPost("/alerts", { email: email.trim(), shoe_model: shoe.model, target_price: Number(target) });
      setResult({ type: data.status === "pending" ? "pending" : "success", message: data.message });
    } catch (err) {
      setResult({ type: "error", message: errorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Overlay onClose={onClose} label={`Price alert for ${shoe.model}`} className="alert-modal-overlay" panelClassName="alert-modal">
      <button className="alert-modal-close" onClick={onClose} aria-label="Close">×</button>
      <div className="alert-modal-header">
        <span className="alert-modal-icon" aria-hidden="true">🔔</span>
        <div>
          <h3 className="alert-modal-title">Set a price alert</h3>
          <p className="alert-modal-subtitle">{shoe.model}</p>
        </div>
      </div>

      {Number.isFinite(current) && (
        <div className="alert-current-price-row">
          <span className="alert-current-label">Current best price</span>
          <span className="alert-current-value">{money(current)}</span>
        </div>
      )}

      {result && result.type !== "error" ? (
        <div className={`alert-result alert-result--success`} role="status">
          {result.type === "pending" ? "📬" : "✓"} {result.message}
          {result.type === "pending" && <p className="alert-hint">The link in that email turns the alert on.</p>}
          <button className="alert-done-btn" onClick={onClose}>Done</button>
        </div>
      ) : (
        <form className="alert-form" onSubmit={submit}>
          {result?.type === "error" && <div className="alert-result alert-result--error" role="alert">✗ {result.message}</div>}
          <label className="alert-label">
            Your email
            <input className="alert-input" type="email" placeholder="you@example.com" value={email}
              onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          </label>
          <label className="alert-label">
            Email me when the price drops to
            <div className="alert-price-input-wrapper">
              <span className="alert-dollar">$</span>
              <input className="alert-input alert-input--price" type="number" min="1" max="2000" step="1"
                value={target} onChange={(e) => setTarget(e.target.value)} required />
            </div>
            {suggested && <span className="alert-hint">Suggested: ${suggested} (10% below today)</span>}
          </label>
          <button className="alert-submit-btn" type="submit" disabled={submitting || !email.trim() || !target}>
            {submitting ? "Setting alert…" : "🔔 Notify me"}
          </button>
          <p className="alert-fineprint">We'll send one confirmation email first. Every alert email has an unsubscribe link.</p>
        </form>
      )}
    </Overlay>
  );
}
