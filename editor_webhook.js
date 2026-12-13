export default {
  async fetch(req, env) {
    const done = (status=200) => new Response(null,{status})
    if (req.method !== "POST") return done(405)
    if (!env.WEBHOOK_SECRET ||
        req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET)
      return done(403)

    const u = await req.json(), q = u.callback_query
    const m = q ? q.message : u.message
    const uid = String((q || m)?.from?.id)
    const ack = text => Response.json({
      method:"answerCallbackQuery", callback_query_id:q.id, text
    })
    if (!m?.chat || !(env.ALLOWED_USER_IDS || "").split(",").map(x=>x.trim()).includes(uid))
      return q ? ack("Akses ditolak.") : done()

    const chat_id = m.chat.id
    const send = (text, reply_markup) => Response.json({
      method:"sendMessage", chat_id, text, reply_markup
    })
    const tg = async (method, data={}) => {
      if (!env.EDITOR_BOT_TOKEN) return
      try {
        const r = await fetch("https://api.telegram.org/bot"+env.EDITOR_BOT_TOKEN+"/"+method,{
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify({chat_id,...data})
        })
        return (await r.json()).result
      } catch { return null }
    }
    const dispatch = async (action, data={}) => {
      try {
        const r = await fetch("https://api.github.com/repos/fadzriforwork/fadzri/dispatches",{
          method:"POST",headers:{"User-Agent":"dhm-photo-editor",
            Authorization:"Bearer "+env.GH_DISPATCH_TOKEN,"Content-Type":"application/json"},
          body:JSON.stringify({event_type:"dhm-photo",client_payload:{
            action,update_id:u.update_id,chat_id,message_id:m.message_id,owner:uid,...data
          }})
        })
        return r.ok
      } catch { return false }
    }
    const render = async (action,data) => {
      await tg("sendChatAction",{action:"upload_photo"})
      const status = await tg("sendMessage",{
        text:"✦ Memproses gambar & menyusun layout DHM...",
        reply_parameters:{message_id:m.message_id,allow_sending_without_reply:true}
      })
      const status_id = status?.message_id
      if (await dispatch(action,{...data,status_id})) return done()
      const text = "Gagal memulai render. Coba lagi."
      if (status_id && await tg("editMessageText",{message_id:status_id,text})) return done()
      return send(text)
    }

    const text = m.text?.trim() || ""
    const menu = {inline_keyboard:[[
      {text:"Start",callback_data:"start"},
      {text:"Mulai Edit Foto",callback_data:"edit"}
    ]]}
    const guide = "Kirim satu foto dengan teks berita. Untuk revisi, klik Edit Teks / Ulangi di bawah DHM.png."
    if (q) {
      if (["start","edit"].includes(q.data))
        return ack(await dispatch(q.data) ? "Panduan segera dikirim." : "Gagal membuka menu.")
      const match = /^redo:(\d+):(\d+)$/.exec(q.data)
      if (!match || match[1] !== uid || m.forward_origin)
        return ack("Pilih hasil edit milikmu sendiri.")
      const sent = await dispatch("prompt",{
        original_id:Number(match[2]),caption:"",
        file_id:m.reply_to_message?.photo?.at(-1)?.file_id || ""
      })
      return ack(sent ? "Balas foto berikutnya dengan headline baru." : "Gagal memulai revisi.")
    }
    const cmd = /^\/?(start|edit)(@\w+)?$/i.exec(text)
    if (cmd) {
      await dispatch("commands")
      return send((cmd[1].toLowerCase()==="start" ? "Selamat datang di DHM Photo Editor!" : "Siap edit!")+"\n\n"+guide,menu)
    }
    const prev = m.reply_to_message
    if (text && prev?.from?.is_bot && prev.photo?.length &&
        prev.caption?.split("\n")[0] === "Balas foto ini dengan headline baru • DHM "+uid) {
      if (text.length > 120 || text.split(/\s+/).length < 4)
        return send("Balas lagi foto revisinya dengan minimal 4 kata, maksimal 120 karakter.")
      return render("revise",{file_id:prev.photo.at(-1).file_id,
        original_id:prev.message_id,headline:text})
    }
    if (!m.photo?.length) return text ? send(guide,menu) : done()
    if (!m.caption?.trim()) return send("Kirim ulang foto dengan teks berita.")
    const photo = m.photo.reduce((a,b)=>a.width*a.height>b.width*b.height?a:b)
    return render("photo",{file_id:photo.file_id,caption:m.caption})
  }
}
