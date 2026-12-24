// Cloudflare Worker: Telegram webhook receiver -> Upstash Redis queue
const UPSTASH_URL = (env.UPSTASH_REDIS_URL || "").replace(/\/$/, "");
const UPSTASH_TOKEN = env.UPSTASH_REDIS_TOKEN || "";
const BOT_TOKEN = env.BOT_TOKEN || "";
const SECRET = env.WEBHOOK_SECRET || "saddiest_secret";

async function redisCmd(parts) {
  const r = await fetch(`${UPSTASH_URL}/${parts.join("/")}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${UPSTASH_TOKEN}` },
  });
  return r.json();
}

async function tgSend(chat_id, text) {
  await fetch(`https://api.telegram.org/bot${BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id, text }),
  });
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "POST") return new Response("ok");
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== (env.WEBHOOK_SECRET || "saddiest_secret")) {
      return new Response("forbidden", { status: 403 });
    }
    const update = await request.json();
    const msg = update.message || update.callback_query?.message;
    const text = update.message?.text || "";
    const chat_id = msg?.chat?.id;
    if (!chat_id) return new Response("ok");

    const urlMatch = text.match(/https?:\/\/\S+/i);
    if (urlMatch) {
      const url = urlMatch[0];
      const job = {
        job_id: Math.random().toString(36).slice(2, 12),
        chat_id,
        message_id: msg.message_id,
        url,
        format_selector: "video",
        kind: "video",
      };
      await redisCmd(["lpush", "saddiest:jobs", JSON.stringify(job)]);
      await tgSend(chat_id, "📥 Queued! Download jaldi shuru hoga.");
      return new Response("queued");
    }

    if (text.startsWith("/start")) {
      await tgSend(chat_id, "👋 Saddiest Media DW — link bhejo, download karo.");
    }
    return new Response("ok");
  },
};
