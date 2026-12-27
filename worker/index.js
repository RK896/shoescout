// Serves the built site (static assets with SPA fallback) and keeps the Render API warm.
// Render's free tier sleeps after ~15 idle minutes; a cold start takes 1-2 minutes.
// The cron trigger in wrangler.jsonc pings /health every 10 minutes so visitors never wait.

const HEALTH_URL = "https://shoescout.onrender.com/health";

export default {
  async fetch(request, env) {
    return env.ASSETS.fetch(request);
  },

  async scheduled(_event, _env, ctx) {
    ctx.waitUntil(
      fetch(HEALTH_URL, { headers: { "User-Agent": "runningshoedeals-keepalive" } }).catch(() => undefined),
    );
  },
};
