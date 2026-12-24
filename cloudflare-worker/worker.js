// Cloudflare Worker — Saddiest Media DW (fixed secret fallback)
const DEFAULT_SECRET = "saddiest_2026";

async function sendTelegram(botToken, chatId, text) {
  await fetch(`https://api.telegram.org/bot${botToken}/sendMessage`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text: text }),
  });
}

async function answerCallback(botToken, callbackId, text = "") {
  await fetch(`https://api.telegram.org/bot${botToken}/answerCallbackQuery`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ callback_query_id: callbackId, text: text }),
  });
}

async function pushJob(upstashUrl, upstashToken, job) {
  const body = encodeURIComponent(JSON.stringify(job));
  const r = await fetch(`${upstashUrl}/lpush/saddiest:jobs/${body}`, {
    method: "POST",
    headers: { Authorization: `Bearer ${upstashToken}` },
  });
  return r.ok;
}

export default {
  async fetch(request, env, ctx) {
    if (request.method !== "POST") {
      return new Response("Saddiest Media DW webhook alive", { status: 200 });
    }
    const expectedSecret = env.WEBHOOK_SECRET || DEFAULT_SECRET;
    const gotSecret = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
    if (gotSecret !== expectedSecret) {
      return new Response("forbidden", { status: 403 });
    }
    const botToken = env.BOT_TOKEN || "";
    const upstashUrl = (env.UPSTASH_REDIS_URL || "").replace(/\/$/, "");
    const upstashToken = env.UPSTASH_REDIS_TOKEN || "";
    if (!botToken || !upstashUrl || !upstashToken) {
      return new Response("server misconfigured", { status: 500 });
    }
    let update;
    try { update = await request.json(); } catch { return new Response("bad json", { status: 400 }); }

    if (update.callback_query) {
      const q = update.callback_query;
      const chatId = q.message?.chat?.id;
      await answerCallback(botToken, q.id, "");
      if (!chatId) return new Response("ok");
      await sendTelegram(botToken, chatId, "⚡ Action received. Full bot poller process karega.");
      return new Response("ok");
    }

    const message = update.message;
    if (!message) return new Response("ok");
    const text = message.text || "";
    const chatId = message.chat?.id;
    if (!chatId) return new Response("ok");

    if (text.startsWith("/start")) {
      await sendTelegram(botToken, chatId, "👋 Saddiest Media DW\n\nLink bhejo, quality chuno, video lo.\n/help /premium /queue");
      return new Response("ok");
    }
    if (text.startsWith("/help")) {
      await sendTelegram(botToken, chatId, "📖 Help\n1. URL bhejo\n2. Quality select karo\n3. File yahan aayegi\n\nFiles up to 2GB via secure B2 link.");
      return new Response("ok");
    }
    if (text.startsWith("/premium")) {
      await sendTelegram(botToken, chatId, "💎 Premium ₹49/month\nUPI: Saddiestayan@okicici\nScreenshot bhej: @qtsaddiestt");
      return new Response("ok");
    }
    const urlMatch = text.match(/https?:\/\/\S+/i);
    if (urlMatch) {
      const job = {
        job_id: Math.random().toString(36).slice(2, 12),
        chat_id: chatId,
        message_id: message.message_id,
        url: urlMatch[0],
        format_selector: "video",
        kind: "video",
      };
      const ok = await pushJob(upstashUrl, upstashToken, job);
      await sendTelegram(botToken, chatId, ok ? "📥 Queue me chala gaya." : "⚠️ Queue error.");
      return new Response("queued");
    }
    await sendTelegram(botToken, chatId, "Send a valid video URL.");
    return new Response("ok");
  },
};
