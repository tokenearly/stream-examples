// Turn Tokenearly stream messages into chat text and post it to Discord, Slack, Feishu and DingTalk.
//
// The URLs configured here are the *incoming webhooks of your own chat groups* (Discord channel
// webhook, Slack incoming webhook, Feishu / DingTalk group bot). They are where this forwarder
// sends messages to. Tokenearly never calls them: your program reads Tokenearly over the API and
// forwards what it receives.
import crypto from "node:crypto";

const HTTP_TIMEOUT_MS = 10_000;
const LANG = process.env.TOKENEARLY_LANG || "en"; // title language for topic events: zh / en / ko

// ---------------------------------------------------------------------------
// Formatting: one message = { title, text, url }
// ---------------------------------------------------------------------------
export function formatAlert(alert) {
  // op = "alert" (my alerts): the same text your Bark or WeCom channel receives.
  return { title: alert.title || "Tokenearly", text: alert.text || "", url: alert.url || "" };
}

function pick(texts) {
  texts = texts || {};
  return texts[LANG] || Object.values(texts).find(Boolean) || "";
}

export function formatEvent(event) {
  // op = "event" (topic events). Field reference: https://api.tokenearly.com/v1/schema
  const data = event.data || {};
  const source = event.source?.name || event.topic || "";
  let title;
  let text;
  if (event.type === "twitter") {
    title = `@${data.author?.screen_name || source} · ${data.kind || ""}`;
    text = data.change ? `${data.change.field}: ${data.change.old} → ${data.change.new}` : data.text || "";
  } else if (event.type === "signal") {
    title = `[${source}] ${pick(data.titles)}`;
    text = pick(data.contents);
  } else {
    // announcement / news
    title = `[${source}]`;
    text = pick(data.titles);
    if (event.type === "news" && data.summary) text += `\n${data.summary}`;
  }
  const url = data.url || "";
  if (url && !text.includes(url)) text += `\n${url}`;
  return { title, text, url };
}

// ---------------------------------------------------------------------------
// Destinations (one small function each)
// ---------------------------------------------------------------------------
async function post(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(HTTP_TIMEOUT_MS),
  });
  const text = await res.text();
  // Never put the webhook URL in an error: it is a secret.
  if (!res.ok) throw new Error(`HTTP ${res.status} ${text.slice(0, 200)}`);
  return text;
}

// Discord channel webhook: https://discord.com/developers/docs/resources/webhook#execute-webhook
async function toDiscord(url, msg) {
  const embed = { title: msg.title.slice(0, 256), description: msg.text.slice(0, 4096), footer: { text: "Tokenearly" } };
  if (msg.url) embed.url = msg.url;
  await post(url, { embeds: [embed] });
}

// Slack incoming webhook: https://api.slack.com/messaging/webhooks (answers plain "ok")
async function toSlack(url, msg) {
  await post(url, { text: `*${msg.title}*\n${msg.text}` });
}

// Feishu / Lark group bot, text message. Set FEISHU_SECRET if signature verification is on.
async function toFeishu(url, msg) {
  const payload = { msg_type: "text", content: { text: `${msg.title}\n${msg.text}` } };
  const secret = process.env.FEISHU_SECRET;
  if (secret) {
    const ts = Math.floor(Date.now() / 1000);
    payload.timestamp = String(ts);
    payload.sign = crypto.createHmac("sha256", `${ts}\n${secret}`).update("").digest("base64");
  }
  const body = JSON.parse(await post(url, payload));
  if (body.code !== undefined && body.code !== 0) throw new Error(`Feishu rejected the message: ${JSON.stringify(body)}`);
}

// DingTalk group bot, text message. With the "custom keyword" security setting the keyword must
// appear in the message; with "sign" set DINGTALK_SECRET.
async function toDingtalk(url, msg) {
  const secret = process.env.DINGTALK_SECRET;
  let target = url;
  if (secret) {
    const ts = Date.now();
    const sign = encodeURIComponent(crypto.createHmac("sha256", secret).update(`${ts}\n${secret}`).digest("base64"));
    target = `${url}${url.includes("?") ? "&" : "?"}timestamp=${ts}&sign=${sign}`;
  }
  const body = JSON.parse(await post(target, { msgtype: "text", text: { content: `${msg.title}\n${msg.text}` } }));
  if (body.errcode !== undefined && body.errcode !== 0) throw new Error(`DingTalk rejected the message: ${JSON.stringify(body)}`);
}

const SENDERS = {
  DISCORD_WEBHOOK_URL: toDiscord,
  SLACK_WEBHOOK_URL: toSlack,
  FEISHU_WEBHOOK_URL: toFeishu,
  DINGTALK_WEBHOOK_URL: toDingtalk,
};

export class Destinations {
  constructor() {
    this.targets = Object.entries(SENDERS)
      .filter(([name]) => process.env[name])
      .map(([name, fn]) => [name, fn, process.env[name]]);
    if (this.targets.length) console.log(`forwarding to: ${this.targets.map(([n]) => n).join(", ")}`);
    else console.warn("no chat webhook configured (see .env.example): messages are only printed here");
  }

  async send(msg) {
    if (!this.targets.length) {
      console.log(`${msg.title}\n${msg.text}\n`);
      return;
    }
    for (const [name, fn, url] of this.targets) {
      try {
        await fn(url, msg);
      } catch (e) {
        // One failing chat must not stop the others; the failure is logged.
        console.error(`forward to ${name} failed: ${e.name === "TimeoutError" ? "timeout" : e.message}`);
      }
    }
  }
}
