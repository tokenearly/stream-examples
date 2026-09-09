// Receive Tokenearly webhook alerts (Express) and forward them to Discord, Slack, Feishu and/or DingTalk.
//
//   npm install
//   TOKENEARLY_WEBHOOK_TOKEN=change-me \
//   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/... \
//   SLACK_WEBHOOK_URL=https://hooks.slack.com/services/... \
//   FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/... FEISHU_SECRET=... \
//   DINGTALK_WEBHOOK_URL="https://oapi.dingtalk.com/robot/send?access_token=..." DINGTALK_SECRET=... \
//   node receiver.js
//
// Then set https://<your host>/tokenearly as the Webhook URL in https://tokenearly.com/dashboard.
// Payload reference: ../docs/payload.md. Requires Node 18+ (global fetch).

import crypto from "node:crypto";
import express from "express";

const PORT = Number(process.env.PORT || 8000);
const TOKEN = process.env.TOKENEARLY_WEBHOOK_TOKEN || "";
const DISCORD_WEBHOOK_URL = process.env.DISCORD_WEBHOOK_URL || "";
const SLACK_WEBHOOK_URL = process.env.SLACK_WEBHOOK_URL || "";
const FEISHU_WEBHOOK_URL = process.env.FEISHU_WEBHOOK_URL || "";
const FEISHU_SECRET = process.env.FEISHU_SECRET || "";
const DINGTALK_WEBHOOK_URL = process.env.DINGTALK_WEBHOOK_URL || "";
const DINGTALK_SECRET = process.env.DINGTALK_SECRET || "";
const HTTP_TIMEOUT_MS = 10_000;

// ---------------------------------------------------------------------------
// Payload helpers
// ---------------------------------------------------------------------------
export function parseAlert(body) {
  const title = String(body.title ?? "").trim();
  const content = String(body.content ?? "");
  const url = String(body.url ?? "");
  const timestamp = Number(body.timestamp) || Math.floor(Date.now() / 1000);
  const source = title.startsWith("【") && title.endsWith("】") ? title.slice(1, -1) : "";
  let headline = content.split("\n", 1)[0].trim();
  for (const marker of ["[ZH] ", "[EN] "]) {
    if (headline.startsWith(marker)) headline = headline.slice(marker.length);
  }
  return { title, content, url, timestamp, source, headline: headline || title };
}

const plainText = (alert) => (alert.title ? `${alert.title}\n${alert.content}` : alert.content);

async function postJson(url, payload) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(HTTP_TIMEOUT_MS),
  });
  const text = await res.text();
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${text.slice(0, 200)}`);
  try {
    return JSON.parse(text);
  } catch {
    return {};
  }
}

// ---------------------------------------------------------------------------
// Forwarders (one function per destination)
// ---------------------------------------------------------------------------
export async function forwardToDiscord(alert) {
  if (!DISCORD_WEBHOOK_URL) return;
  const embed = {
    title: (alert.source || alert.title || "Tokenearly").slice(0, 256),
    description: alert.content.slice(0, 4096),
    timestamp: new Date(alert.timestamp * 1000).toISOString(),
    footer: { text: "Tokenearly" },
  };
  if (alert.url) embed.url = alert.url;
  await postJson(DISCORD_WEBHOOK_URL, { embeds: [embed] });
}

export async function forwardToSlack(alert) {
  if (!SLACK_WEBHOOK_URL) return;
  const text = alert.title ? `*${alert.title}*\n${alert.content}` : alert.content;
  await postJson(SLACK_WEBHOOK_URL, { text });
}

function feishuSign(secret, timestampSeconds) {
  // base64(HMAC-SHA256(key = `${timestamp}\n${secret}`, message = ""))
  return crypto.createHmac("sha256", `${timestampSeconds}\n${secret}`).update("").digest("base64");
}

export async function forwardToFeishu(alert) {
  if (!FEISHU_WEBHOOK_URL) return;
  const payload = { msg_type: "text", content: { text: plainText(alert) } };
  if (FEISHU_SECRET) {
    const ts = Math.floor(Date.now() / 1000);
    payload.timestamp = String(ts);
    payload.sign = feishuSign(FEISHU_SECRET, ts);
  }
  const data = await postJson(FEISHU_WEBHOOK_URL, payload);
  if (data.code !== undefined && data.code !== 0) throw new Error(`Feishu error: ${JSON.stringify(data)}`);
}

function dingtalkSignedUrl(url, secret) {
  // HMAC-SHA256(secret, `${timestamp_ms}\n${secret}`) → base64 → urlencode
  const ts = Date.now();
  const sign = encodeURIComponent(crypto.createHmac("sha256", secret).update(`${ts}\n${secret}`).digest("base64"));
  return `${url}${url.includes("?") ? "&" : "?"}timestamp=${ts}&sign=${sign}`;
}

export async function forwardToDingtalk(alert) {
  if (!DINGTALK_WEBHOOK_URL) return;
  const url = DINGTALK_SECRET ? dingtalkSignedUrl(DINGTALK_WEBHOOK_URL, DINGTALK_SECRET) : DINGTALK_WEBHOOK_URL;
  const data = await postJson(url, { msgtype: "text", text: { content: plainText(alert) } });
  if (data.errcode !== undefined && data.errcode !== 0) throw new Error(`DingTalk error: ${JSON.stringify(data)}`);
}

const FORWARDERS = [forwardToDiscord, forwardToSlack, forwardToFeishu, forwardToDingtalk];

async function fanOut(alert) {
  for (const forwarder of FORWARDERS) {
    try {
      await forwarder(alert);
    } catch (err) {
      console.warn(`${forwarder.name} failed: ${err.message}`);
    }
  }
}

// ---------------------------------------------------------------------------
// Server
// ---------------------------------------------------------------------------
function tokenOk(authorization) {
  if (!TOKEN) return true; // no token configured → accept everything (local testing only)
  const expected = Buffer.from(`Bearer ${TOKEN}`);
  const actual = Buffer.from(String(authorization || "").trim());
  return expected.length === actual.length && crypto.timingSafeEqual(expected, actual);
}

const app = express();
app.use(express.json({ limit: "256kb" }));

app.post("/tokenearly", (req, res) => {
  if (!tokenOk(req.get("authorization"))) return res.status(401).json({ error: "bad bearer token" });
  if (!req.body || typeof req.body !== "object") return res.status(400).json({ error: "body must be a JSON object" });
  const alert = parseAlert(req.body);
  console.log(`alert from ${alert.source || "-"}: ${alert.headline.slice(0, 120)}`);
  res.json({ ok: true }); // answer within Tokenearly's 10 s window …
  fanOut(alert); // … and forward afterwards
});

app.get("/healthz", (_req, res) => res.json({ status: "ok" }));

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split("/").pop())) {
  app.listen(PORT, () => console.log(`Tokenearly webhook receiver listening on :${PORT}/tokenearly`));
}

export default app;
