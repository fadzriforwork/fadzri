const repository = "fadzriforwork/fadzri";
const workflow = "dhm_card.yml";

async function telegram(env, method, body) {
  const response = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error("Telegram request failed");
  const payload = await response.json();
  if (!payload.ok) throw new Error("Telegram rejected the request");
}

function jobFrom(query, env) {
  const shortcode = /^dhm:([A-Za-z0-9_-]{1,40})$/.exec(query?.data ?? "")?.[1];
  const message = query?.message;
  if (!shortcode || String(message?.chat?.id) !== env.TELEGRAM_CHAT_ID) return null;
  if (String(message?.from?.id) !== env.TELEGRAM_BOT_TOKEN.split(":")[0]) return null;
  const original = message.reply_to_message ?? message;
  const file = original.photo?.at(-1) ?? original.video?.thumbnail ?? original.document?.thumbnail;
  const permalink = message.reply_markup?.inline_keyboard?.flat()
    .find((button) => button.text === "Link Post")?.url;
  const match = /^https:\/\/www\.instagram\.com\/(p|reel|tv)\/([A-Za-z0-9_-]{1,40})\/$/.exec(permalink ?? "");
  const postKind = (match?.[2] === shortcode && match?.[1] === "reel") ? "reel" : "p";
  return {
    shortcode,
    post_kind: postKind,
    reply_to: String(original.message_id),
    file_id: file?.file_id ?? "",
    caption: (original.caption || message.text || message.caption || "").slice(0, 8000),
  };
}

async function dispatch(job, env) {
  try {
    const response = await fetch(`https://api.github.com/repos/${repository}/actions/workflows/${workflow}/dispatches`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "DHM-Telegram-Worker",
      },
      body: JSON.stringify({ref: "main", inputs: job}),
    });
    if (!response.ok) throw new Error("Workflow dispatch failed");
  } catch {
    await telegram(env, "sendMessage", {
      chat_id: env.TELEGRAM_CHAT_ID,
      text: "Template DHM belum bisa dibuat. Coba lagi sebentar.",
      reply_parameters: {message_id: Number(job.reply_to)},
    }).catch(() => null);
  }
}

export default {
  async fetch(request, env, ctx) {
    if (new URL(request.url).pathname !== "/telegram") return new Response("Not found", {status: 404});
    if (request.method !== "POST") return new Response("Method not allowed", {status: 405});
    if (!env.TELEGRAM_WEBHOOK_SECRET || !env.TELEGRAM_BOT_TOKEN ||
        !env.TELEGRAM_CHAT_ID || !env.GITHUB_TOKEN) {
      return new Response("Webhook not configured", {status: 503});
    }
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.TELEGRAM_WEBHOOK_SECRET) {
      return new Response("Forbidden", {status: 403});
    }
    let update;
    try {
      update = await request.json();
    } catch {
      return new Response("Bad request", {status: 400});
    }
    const query = update?.callback_query;
    const job = jobFrom(query, env);
    if (job) {
      ctx.waitUntil(dispatch(job, env));
      return Response.json({
        method: "answerCallbackQuery",
        callback_query_id: query.id,
        text: "⏳ Sedang membuat template DHM...",
      });
    }
    if (typeof query?.id === "string" && /^dhm:/.test(query.data ?? "")) {
      return Response.json({
        method: "answerCallbackQuery",
        callback_query_id: query.id,
        text: "Tombol DHM ini tidak cocok dengan grup atau bot yang dikonfigurasi.",
      });
    }
    return new Response("OK");
  },
};
