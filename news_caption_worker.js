// Cloudflare Workers module for DHM NEWS ONLY. Deploy on the registered news webhook.
// Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET (must match setWebhook),
// TELEGRAM_CHAT_ID (actual supergroup ID), ALLOWED_USER_IDS (comma-separated).
// Optional GITHUB_TOKEN: read-only Contents for private repo or higher API limits.
const endpoint = 'https://api.github.com/repos/fadzriforwork/fadzri/contents/history.json?ref=main';
const ok = () => new Response('ok');
async function tg(env, method, body) {
  const r = await fetch('https://api.telegram.org/bot'+env.TELEGRAM_BOT_TOKEN+'/'+method, {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
  });
  const data = await r.json();
  if (!data.ok) throw new Error(method+' '+r.status);
  return data.result;
}
async function lookup(env, code, mid) {
  const headers = {'User-Agent':'DHM-News', Accept:'application/vnd.github.raw+json'};
  if (env.GITHUB_TOKEN) headers.Authorization = 'Bearer '+env.GITHUB_TOKEN;
  for (let i=0; i<3; i++) {
    if (i) await new Promise(resolve=>setTimeout(resolve,1500));
    const r = await fetch(endpoint,{headers,cache:'no-store'});
    if (!r.ok) throw new Error('History HTTP '+r.status);
    const record = Object.values(await r.json()).find(v=>v.shortcode===code &&
      [...(v.media_message_ids||[]),...(v.reply_message_ids||[])].includes(mid));
    if (record && typeof record.caption_original==='string') return record;
  }
  throw new Error('Caption not indexed');
}
export default {
  async fetch(req,env,ctx) {
    if (!['/','/webhook','/telegram'].includes(new URL(req.url).pathname)) return new Response('Not found',{status:404});
    if (req.method!=='POST') return new Response('POST only',{status:405});
    if (!env.TELEGRAM_WEBHOOK_SECRET || req.headers.get('X-Telegram-Bot-Api-Secret-Token')!==env.TELEGRAM_WEBHOOK_SECRET) return new Response('Forbidden',{status:403});
    const q = (await req.json()).callback_query;
    if (!q) return ok();
    const m=q.message, match=/^cap:([A-Za-z0-9_-]{1,40})$/.exec(q.data||'');
    const allowed=String(env.ALLOWED_USER_IDS||'').split(/[^0-9]+/).filter(Boolean);
    const valid=match && m && String(m.chat.id)===String(env.TELEGRAM_CHAT_ID) &&
      String(m.from?.id)===env.TELEGRAM_BOT_TOKEN.split(':')[0] && allowed.includes(String(q.from.id)) &&
      m.reply_markup?.inline_keyboard?.flat().some(b=>b.callback_data===q.data);
    await tg(env,'answerCallbackQuery',{callback_query_id:q.id,text:valid?'Mengambil caption…':'Akses tidak diizinkan.'}).catch(()=>console.warn('Callback expired'));
    if (!valid) return ok();
    ctx.waitUntil((async()=>{
      const send=(text,id)=>tg(env,'sendMessage',{chat_id:m.chat.id,text,
        reply_parameters:{message_id:id},link_preview_options:{is_disabled:true}});
      let rec;
      try { rec=await lookup(env,match[1],m.message_id); }
      catch(e) { console.warn(e.message); await send('Caption belum tersedia. Coba lagi sebentar.',m.message_id); return; }
      let text=rec.caption_original+'\n#departemenhiburanmalam #DHM';
      while(text.length>4096){
        const chunk=Array.from(text.slice(0,3900)).join('').replace(/[\uD800-\uDBFF]$/,'');
        await send(chunk,rec.media_message_ids[0]); text=text.slice(chunk.length);
      }
      await send(text,rec.media_message_ids[0]);
    })().catch(()=>console.error('Caption delivery failed')));
    return ok();
  }
};
