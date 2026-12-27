import { useEffect, useState } from "react";
import { apiPost, errorMessage } from "../lib/api";
import { describeFilters, money } from "../lib/format";
import { ShoeImage } from "./primitives";

const EXAMPLES = [
  "stability daily trainer, size 10.5 wide, under $110",
  "carbon plate racer under $160",
  "women's trail shoe for ultras, under $130",
];
const PREVIEW_DELAY_MS = 600;

/** Natural-language standing search: re-checked after every price update, emails when something fits. */
export default function DealHunter({ onBack, onOpenShoe }) {
  const [brief, setBrief] = useState("");
  const [email, setEmail] = useState("");
  const [preview, setPreview] = useState(null);
  const [status, setStatus] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const text = brief.trim();
    if (text.length < 3) { setPreview(null); return undefined; }
    const timer = setTimeout(() => {
      apiPost("/hunts/preview", { brief: text }).then(setPreview).catch(() => setPreview(null));
    }, PREVIEW_DELAY_MS);
    return () => clearTimeout(timer);
  }, [brief]);

  const submit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setStatus(null);
    try {
      const data = await apiPost("/hunts", { email: email.trim(), brief: brief.trim() });
      setStatus({ type: "success", message: data.message });
    } catch (err) {
      setStatus({ type: "error", message: errorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  };

  const understood = describeFilters(preview?.filters);

  return (
    <main className="hunter-page">
      <button className="legal-back" onClick={onBack}>← Back to deals</button>
      <p className="eyebrow">Deal Hunter</p>
      <h1 className="page-title">Don't set an alert. Set a hunter.</h1>
      <p className="page-lede">
        Describe the shoe you need in your own words. After every price update (4× a day) we check every retailer and email
        you when something fits, with a short note on why. No account, one email per find, stop anytime.
      </p>

      <form className="hunter-form" onSubmit={submit}>
        <label className="alert-label">
          What are you hunting for?
          <textarea className="alert-input hunter-brief" rows={3} maxLength={400} value={brief}
            onChange={(e) => setBrief(e.target.value)} placeholder={EXAMPLES[0]} required />
        </label>
        <div className="suggestion-chips">
          {EXAMPLES.map((example) => (
            <button type="button" key={example} className="suggestion-chip" onClick={() => setBrief(example)}>{example}</button>
          ))}
        </div>

        {understood.length > 0 && (
          <p className="understood">
            Understood as: {understood.map((part) => <span key={part} className="card-chip">{part}</span>)}
            {preview?.text && <span className="understood-text">“{preview.text}”</span>}
          </p>
        )}

        {preview?.matches_now?.length > 0 && (
          <div className="hunter-preview">
            <h4>Already matching today</h4>
            <div className="similar-shoes-grid">
              {preview.matches_now.map((shoe) => (
                <button type="button" key={shoe.model} className="similar-shoe-card" onClick={() => onOpenShoe(shoe)}>
                  <ShoeImage src={shoe.image} alt={shoe.model} />
                  <span className="similar-shoe-name">{shoe.model}</span>
                  <span className="similar-shoe-price">{money(shoe.best_price)}</span>
                </button>
              ))}
            </div>
            <p className="alert-hint">The hunter emails you about new finds and further price drops.</p>
          </div>
        )}

        <label className="alert-label">
          Your email
          <input className="alert-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com" required autoComplete="email" />
        </label>

        {status && (
          <div className={`alert-result alert-result--${status.type}`} role={status.type === "error" ? "alert" : "status"}>
            {status.type === "success" ? "📬 " : "✗ "}{status.message}
          </div>
        )}
        <button className="alert-submit-btn" type="submit" disabled={submitting || brief.trim().length < 3 || !email.trim()}>
          {submitting ? "Starting…" : "Start hunting"}
        </button>
        <p className="alert-fineprint">Hunts run for 90 days. New emails confirm once first.</p>
      </form>
    </main>
  );
}
