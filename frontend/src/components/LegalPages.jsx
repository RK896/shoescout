import { SITE_NAME } from "../lib/format";

const CONTACT = "rk999@njit.edu";

export function PrivacyPage({ onBack }) {
  return (
    <main className="legal-page">
      <button className="legal-back" onClick={onBack}>← Back</button>
      <h1>Privacy Policy</h1>
      <p className="legal-updated">Last updated: December 2026</p>

      <h2>What we collect</h2>
      <p>No accounts and no email addresses. When you vote for a shoe we store the vote with a one-way, salted hash of your IP address (never the address itself), only to keep it to one vote per shoe per visitor.</p>

      <h2>AI features</h2>
      <p>Messages you send to the shoe finder chat are processed by Anthropic's Claude API to generate answers. Don't include personal details in them.</p>

      <h2>Saved shoes</h2>
      <p>Shoes you save with ♡ are stored only in your own browser (localStorage). They never reach our servers.</p>

      <h2>Your rights</h2>
      <p>You can take back any vote with the same button. If we add email alerts later, they'll require your confirmation and this policy will be updated first.</p>

      <h2>Cookies</h2>
      <p>{SITE_NAME} uses no cookies, tracking pixels, analytics or ad scripts.</p>

      <h2>Third parties</h2>
      <p>We show publicly available prices from retailer websites and aren't affiliated with them. Once you follow a link, the retailer's own privacy policy applies.</p>

      <h2>Contact</h2>
      <p>Privacy questions or deletion requests: <a href={`mailto:${CONTACT}`}>{CONTACT}</a>.</p>
    </main>
  );
}

export function TermsPage({ onBack }) {
  return (
    <main className="legal-page">
      <button className="legal-back" onClick={onBack}>← Back</button>
      <h1>Terms of Service</h1>
      <p className="legal-updated">Last updated: December 2026</p>

      <h2>Service</h2>
      <p>{SITE_NAME} is a free tool that collects public running-shoe prices, tracks their history, and offers AI search, Reddit review summaries and community votes.</p>

      <h2>No warranties</h2>
      <p>Prices, stock and "buy or wait" verdicts are provided as-is, can be out of date, and are not financial advice. Always check the retailer's site before you buy. AI answers can be wrong.</p>

      <h2>Affiliate disclosure</h2>
      <p>{SITE_NAME} may earn a commission on purchases made through its links. That never changes the prices shown or which shoes we recommend.</p>

      <h2>Acceptable use</h2>
      <p>Don't scrape, republish or resell our data, get around rate limits, or access admin endpoints.</p>

      <h2>Liability</h2>
      <p>We aren't liable for purchase decisions made using this site, or for retailer pricing errors and stock changes.</p>

      <h2>Changes</h2>
      <p>We may update these terms; using the site afterwards means you accept them.</p>

      <h2>Contact</h2>
      <p><a href={`mailto:${CONTACT}`}>{CONTACT}</a></p>
    </main>
  );
}
