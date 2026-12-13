export default {
  async fetch(req, env, ctx) {
    const ok = (status=200) => new Response(null,{status})
    if (req.method !== "POST") return ok(405)
    if (!env.WEBHOOK_SECRET ||
        req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET)
      return ok(403)

    const u = await req.json(), q = u.callback_query
    const m = q ? q.message : u.message
    const uid = String((q || m)?.from?.id)
    const ack = text => Response.json({
      method:"answerCallbackQuery",callback_query_id:q.id,text
    })
    if (!m?.chat || !(env.ALLOWED_USER_IDS || "").split(",").map(x=>x.trim()).includes(uid))
      return q ? ack("Akses ditolak.") : ok()

    const chat_id = m.chat.id, kv = env.DHM_DESIGNS
    const send = (text,reply_markup) => Response.json({
      method:"sendMessage",chat_id,text,reply_markup
    })
    if (!kv) return q ? ack("DHM_DESIGNS belum terhubung.") : send("DHM_DESIGNS belum terhubung.")
    const key = "user:"+uid
    const source = id => "photo:"+chat_id+":"+uid+":"+id
    let design_id = (await kv.get(key)) === "2" ? 2 : 1
    const menu = () => ({inline_keyboard:[[
      {text:(design_id===1?"✅ ":"")+"Desain 1 (Arial)",callback_data:"design_1"},
      {text:(design_id===2?"✅ ":"")+"Desain 2 (League Spartan)",callback_data:"design_2"}
    ]]})
    const tg = async (method,data) => {
      const r = await fetch("https://api.telegram.org/bot"+env.EDITOR_BOT_TOKEN+"/"+method,{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({chat_id,...data})
      })
      return (await r.json()).result
    }
    const dispatch = async (action,data={}) => {
      const r = await fetch("https://api.github.com/repos/fadzriforwork/fadzri/dispatches",{
        method:"POST",headers:{"User-Agent":"dhm-photo-editor",
          Authorization:"Bearer "+env.GH_DISPATCH_TOKEN,"Content-Type":"application/json"},
        body:JSON.stringify({event_type:"dhm-photo",client_payload:{
          action,update_id:u.update_id,chat_id,message_id:m.message_id,owner:uid,design_id,...data
        }})
      })
      return r.ok
    }
    const render = async (action,data) => {
      await tg("sendChatAction",{action:"upload_photo"}).catch(()=>null)
      const status = await tg("sendMessage",{
        text:"⏳ Memproses gambar & menyusun layout DHM...",
        reply_parameters:{message_id:m.message_id,allow_sending_without_reply:true}
      }).catch(()=>null)
      const status_id = status?.message_id
      if (!await dispatch(action,{...data,status_id}).catch(()=>false)) {
        const text = "Gagal memulai render. Coba lagi."
        if (status_id) await tg("editMessageText",{message_id:status_id,text})
        else await tg("sendMessage",{text})
      }
    }
    const guide = "Pilih desain lalu kirim satu foto dengan teks berita."
    if (q) {
      if (["start","edit"].includes(q.data)) {
        ctx.waitUntil(tg("sendMessage",{text:guide,reply_markup:menu()}))
        return ack("Menu dibuka.")
      }
      const pick = /^design_([12])$/.exec(q.data)
      const button = /^(design_1|design_2|redo):(\d+):(\d+)$/.exec(q.data)
      if (m.forward_origin || (!pick && button?.[2] !== uid))
        return ack("Pilih hasil edit milikmu sendiri.")
      if (pick || button[1] !== "redo") {
        const next = Number(pick ? pick[1] : button[1].at(-1))
        if (next !== design_id) await kv.put(key,String(next))
        design_id = next
      }
      if (pick) {
        ctx.waitUntil(tg("editMessageReplyMarkup",{message_id:m.message_id,reply_markup:menu()}))
        return ack("Desain "+design_id+" aktif.")
      }
      const original_id = Number(button[3])
      const file_id = await kv.get(source(original_id)) || m.reply_to_message?.photo?.at(-1)?.file_id
      if (button[1] === "redo") {
        ctx.waitUntil(dispatch("prompt",{original_id,file_id:file_id || ""}))
        return ack("Balas foto berikutnya dengan headline baru.")
      }
      if (!file_id || !m.document) return ack("Foto asal tidak tersedia.")
      ctx.waitUntil(render("restyle",{original_id,file_id,document_id:m.document.file_id}))
      return ack("Merender Desain "+design_id+"…")
    }

    const text = m.text?.trim() || "", prev = m.reply_to_message
    if (/^\/?(start|edit)(@\w+)?$/i.test(text)) {
      ctx.waitUntil(dispatch("commands"))
      return send("DHM Photo Editor\n\n"+guide,menu())
    }
    if (text && prev?.from?.is_bot && prev.photo?.length &&
        prev.caption?.split("\n")[0] === "Balas foto ini dengan headline baru • DHM "+uid) {
      if (text.length>120 || text.split(/\s+/).length<3)
        return send("Balas lagi dengan minimal 3 kata, maksimal 120 karakter.")
      const file_id = prev.photo.at(-1).file_id
      await kv.put(source(prev.message_id),file_id,{expirationTtl:2592000})
      ctx.waitUntil(render("revise",{file_id,original_id:prev.message_id,headline:text}))
      return ok()
    }
    if (!m.photo?.length) return text ? send(guide,menu()) : ok()
    if (!m.caption?.trim()) return send("Kirim ulang foto dengan teks berita.")
    const photo = m.photo.reduce((a,b)=>a.width*a.height>b.width*b.height?a:b)
    await kv.put(source(m.message_id),photo.file_id,{expirationTtl:2592000})
    ctx.waitUntil(render("photo",{file_id:photo.file_id,caption:m.caption}))
    return ok()
  }
}
