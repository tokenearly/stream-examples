// Read the Tokenearly real-time stream and forward each message to Discord, Slack, Feishu and/or DingTalk.
// Your program opens the connection: Tokenearly does not call any URL of yours.
//
//   npm install
//   export TOKENEARLY_API_KEY=te_live_...          # dashboard → Developer API
//   export DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...   # any of the four, see ../.env.example
//   node stream-forward.js
//
// TOKENEARLY_TOPICS (default: my_alerts) chooses what to receive:
//   my_alerts            the alerts the dashboard already sends you (your sources, keywords, language);
//                        turn on the "Developer API" switch under notification channels first
//   announcement.*,...   topic events, e.g. announcement.binance,news.*,twitter.44196397
//
// Protocol (messages, close codes, heartbeat) is defined by https://api.tokenearly.com/v1/asyncapi.json
// and documented at https://tokenearly.com/en/developers/websocket.
import fs from "node:fs";
import WebSocket from "ws";
import { Destinations, formatAlert, formatEvent } from "./destinations.js";

const API_URL = process.env.TOKENEARLY_API_URL || "https://api.tokenearly.com/v1";
const STREAM_URL = process.env.TOKENEARLY_STREAM_URL || "wss://api.tokenearly.com/v1/stream";
const TOPICS = process.env.TOKENEARLY_TOPICS || "my_alerts";
const STATE_FILE = process.env.STATE_FILE || "tokenearly_state.json";
const KEY = (process.env.TOKENEARLY_API_KEY || "").trim();
if (!KEY) {
  console.error(
    "TOKENEARLY_API_KEY is not set. Create a key in the Tokenearly dashboard (Developer API) and export it, e.g. export TOKENEARLY_API_KEY=te_live_..."
  );
  process.exit(1);
}

// Close codes after which reconnecting unchanged cannot succeed (see the asyncapi.json description).
const FATAL_CLOSE = {
  4001: "API key missing, invalid, reset, revoked or expired",
  4003: "account not allowed (plan, registration, disabled account or IP allowlist)",
  4400: "bad `after` cursor: delete the state file to start live",
};

class Fatal extends Error {}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const headers = { Authorization: `Bearer ${KEY}` };

// --- checkpoint: where to resume after a restart --------------------------------------------
// A corrupt state file is an error: fix or delete it, do not guess.
const state = fs.existsSync(STATE_FILE)
  ? JSON.parse(fs.readFileSync(STATE_FILE, "utf8"))
  : { ws_cursor: "", last_event_id: "", last_alert_id: "" };
function save() {
  fs.writeFileSync(STATE_FILE + ".tmp", JSON.stringify(state));
  fs.renameSync(STATE_FILE + ".tmp", STATE_FILE);
}

// Bounded sets of ids already forwarded (replays and REST catch-up can overlap the live stream).
function seenSet(size = 5000) {
  const ids = new Set();
  return (id) => {
    if (ids.has(id)) return false;
    ids.add(id);
    if (ids.size > size) ids.delete(ids.values().next().value);
    return true;
  };
}
const firstEvent = seenSet();
const firstAlert = seenSet();
const dest = new Destinations();

// --- REST: catch up on my alerts sent while offline (the stream does not replay them) --------
async function getJson(path, params) {
  let delay = 1000;
  for (;;) {
    let res;
    try {
      res = await fetch(`${API_URL}${path}?${new URLSearchParams(params)}`, { headers, signal: AbortSignal.timeout(10_000) });
    } catch (e) {
      console.warn(`GET ${path} failed (${e.name}), retrying in ${delay / 1000}s`);
    }
    if (res) {
      if (res.status === 429) {
        const wait = Number(res.headers.get("retry-after") || 1);
        console.log(`rate limited, waiting ${wait}s`);
        await res.body?.cancel();
        await sleep(wait * 1000);
        continue;
      }
      if ([400, 401, 403].includes(res.status)) {
        const err = (await res.json()).error;
        throw new Fatal(`GET ${path} → HTTP ${res.status} ${err.code}: ${err.message}`);
      }
      if (res.status < 500) {
        if (!res.ok) throw new Error(`GET ${path} → HTTP ${res.status}`);
        return [await res.json(), Number(res.headers.get("x-ratelimit-reset") || 0)];
      }
      await res.body?.cancel();
      console.warn(`GET ${path} → HTTP ${res.status}, retrying in ${delay / 1000}s`);
    }
    await sleep(delay);
    delay = Math.min(delay * 2, 60_000);
  }
}

async function catchUpAlerts() {
  if (!state.last_alert_id) return;
  const params = { after: state.last_alert_id, limit: 200 };
  let n = 0;
  for (;;) {
    const [page, wait] = await getJson("/alerts", params);
    for (const alert of page.alerts) {
      await onAlert(alert);
      n++;
    }
    if (!page.has_more) break;
    params[page.cursor_param] = page.next_cursor;
    await sleep(wait * 1000);
  }
  console.log(`caught up ${n} alert(s) over REST`);
}

// --- handlers --------------------------------------------------------------------------------
async function onAlert(alert) {
  if (firstAlert(alert.id)) await dest.send(formatAlert(alert));
  if (alert.id > state.last_alert_id) {
    // ids are hex ObjectIds: string order = time order
    state.last_alert_id = alert.id;
    save();
  }
}

async function onEvent(frame) {
  const ev = frame.event;
  // Forward each event once. A post can first arrive shortened (complete = false);
  // its complete version follows as a new revision, so wait for that one.
  const shortened = ev.type === "twitter" && ev.data?.complete === false;
  if (!shortened && firstEvent(ev.id)) await dest.send(formatEvent(ev));
  state.ws_cursor = frame.resume_cursor || "";
  if (ev.id > state.last_event_id) state.last_event_id = ev.id;
  save();
}

// --- one connection --------------------------------------------------------------------------
// Resolves with { code, again } when the socket closes; again = true when a replay batch was cut
// short and the next batch should be fetched right away.
let delay = 1000; // reconnect backoff: 1, 2, 4 … 60 s, reset after a successful welcome

function session() {
  const url = new URL(STREAM_URL);
  url.searchParams.set("topics", TOPICS);
  const after = state.ws_cursor || state.last_event_id;
  if (after) url.searchParams.set("after", after);

  return new Promise((resolve) => {
    const ws = new WebSocket(url, { headers, maxPayload: 16 << 20 });
    let again = false;
    let silence;
    let heartbeatMs = 0;
    let chain = Promise.resolve(); // handle frames one at a time, in order
    const watchdog = () => {
      clearTimeout(silence);
      // Nothing for two heartbeat periods means the link is dead.
      if (heartbeatMs) silence = setTimeout(() => ws.terminate(), 2 * heartbeatMs);
    };

    ws.on("message", (raw) => {
      watchdog();
      const msg = JSON.parse(raw);
      chain = chain.then(() => handle(msg)).catch((e) => {
        if (e instanceof Fatal) {
          console.error(e.message);
          process.exit(1);
        }
        console.error(`handling ${msg.op} failed: ${e.message}`);
        ws.close();
      });
    });

    async function handle(msg) {
      switch (msg.op) {
        case "welcome": {
          heartbeatMs = msg.heartbeat_seconds * 1000;
          watchdog();
          delay = 1000;
          const my = msg.my_alerts || {};
          console.log(`connected: topics=${JSON.stringify(msg.topics)} denied=${JSON.stringify(msg.denied)} unknown=${JSON.stringify(msg.unknown)} my_alerts=${JSON.stringify(my)}`);
          if (my.subscribed && !my.channel_enabled)
            console.warn('turn on the "Developer API" switch under notification channels in the dashboard, otherwise no alerts are produced');
          if (my.subscribed) await catchUpAlerts();
          break;
        }
        case "alert":
          await onAlert(msg.alert);
          break;
        case "event":
          await onEvent(msg);
          break;
        case "replay_done":
          console.log(`replayed ${msg.count} event(s)${msg.truncated ? ", more to fetch" : ""}`);
          if (msg.truncated) {
            again = true;
            ws.close();
          }
          break;
        case "notice":
          console.log(`notice: ${msg.notice.title?.en}`);
          break;
        case "error":
          console.error(`server error ${msg.code}: ${msg.message}`);
          break;
        // ping / pong / subscribed need no action
      }
    }

    ws.on("unexpected-response", (_req, res) => {
      // Handshake refused with an HTTP status instead of a WebSocket close.
      if (res.statusCode < 500) {
        console.error(`handshake rejected: HTTP ${res.statusCode}`);
        process.exit(1);
      }
      console.warn(`handshake failed: HTTP ${res.statusCode}`);
      ws.terminate();
    });
    ws.on("error", (e) => console.warn(`connection error: ${e.message}`));
    ws.on("close", (code) => {
      clearTimeout(silence);
      // Let queued frames finish before deciding what to do next.
      chain.finally(() => resolve({ code, again }));
    });
  });
}

async function main() {
  for (;;) {
    const { code, again } = await session();
    if (again) continue; // next replay batch right away
    if (FATAL_CLOSE[code]) throw new Fatal(`stream closed with ${code}: ${FATAL_CLOSE[code]}. Not reconnecting.`);
    if (code === 4029) {
      // this key's connection allowance is in use (1 connection per key)
      delay = Math.max(delay, 5000);
      console.warn(`4029: another connection is using this key; retrying in ${delay / 1000}s`);
    } else {
      console.warn(`disconnected (close code ${code}), reconnecting in ${delay / 1000}s`);
    }
    await sleep(delay);
    delay = Math.min(delay * 2, 60_000);
  }
}

main().catch((e) => {
  console.error(e.message);
  process.exit(1);
});
