// Cloudflare Worker: receive Tokenearly webhook alerts and forward them to a Discord webhook.
//
//   npx wrangler secret put TOKENEARLY_WEBHOOK_TOKEN   # same value as "Bearer Token" in the Tokenearly dashboard
//   npx wrangler secret put DISCORD_WEBHOOK_URL
//   npx wrangler deploy
//
// Then set https://<worker>.<account>.workers.dev/tokenearly as the Webhook URL in https://tokenearly.com/dashboard.
// Payload reference: ../docs/payload.md

function parseAlert(body) {
  const title = String(body.title ?? "").trim();
  const content = String(body.content ?? "");
  const url = String(body.url ?? "");
  const timestamp = Number(body.timestamp) || Math.floor(Date.now() / 1000);
  const source = title.startsWith("【") && title.endsWith("】") ? title.slice(1, -1) : "";
  return { title, content, url, timestamp, source };
}

function tokenOk(request, env) {
  if (!env.TOKENEARLY_WEBHOOK_TOKEN) return true; // no token configured → accept everything
  const header = request.headers.get("authorization") || "";
  const expected = `Bearer ${env.TOKENEARLY_WEBHOOK_TOKEN}`;
  if (header.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < expected.length; i++) diff |= header.charCodeAt(i) ^ expected.charCodeAt(i);
  return diff === 0;
}

async function forwardToDiscord(alert, env) {
  const embed = {
    title: (alert.source || alert.title || "Tokenearly").slice(0, 256),
    description: alert.content.slice(0, 4096),
    timestamp: new Date(alert.timestamp * 1000).toISOString(),
    footer: { text: "Tokenearly" },
  };
  if (alert.url) embed.url = alert.url;
  const res = await fetch(env.DISCORD_WEBHOOK_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ embeds: [embed] }),
  });
  if (!res.ok) throw new Error(`Discord HTTP ${res.status}`);
}

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    if (pathname === "/healthz") return Response.json({ status: "ok" });
    if (pathname !== "/tokenearly" || request.method !== "POST") return new Response("not found", { status: 404 });
    if (!tokenOk(request, env)) return Response.json({ error: "bad bearer token" }, { status: 401 });

    let body;
    try {
      body = await request.json();
    } catch {
      return Response.json({ error: "body must be JSON" }, { status: 400 });
    }
    if (!body || typeof body !== "object") return Response.json({ error: "body must be a JSON object" }, { status: 400 });

    const alert = parseAlert(body);
    if (env.DISCORD_WEBHOOK_URL) {
      // Respond immediately; keep the worker alive until the forward finishes.
      ctx.waitUntil(forwardToDiscord(alert, env).catch((err) => console.warn(`discord failed: ${err.message}`)));
    }
    return Response.json({ ok: true });
  },
};
