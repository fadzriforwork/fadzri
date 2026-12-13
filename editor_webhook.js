export default {
  async fetch(req, env) {
    if (req.method !== "POST") return new Response(null, {status:405})
    if (!env.WEBHOOK_SECRET ||
        req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET)
      return new Response(null, {status:403})

    const u = await req.json(), q = u.callback_query
    const m = q ? q.message : u.message
    const uid = String((q || m)?.from?.id)
    const ok = () => new Response("ok")
    const ack = text => Response.json({
      method:"answerCallbackQuery", callback_query_id:q.id, text
    })
    if (!m?.chat || !(env.ALLOWED_USER_IDS || "").split(",").map(x=>x.trim()).includes(uid))
      return q ? ack("Akses ditolak.") : ok()

    const send = (text, reply_markup) => Response.json({
      method:"sendMessage", chat_id:m.chat.id, text, reply_markup
    })
    const dispatch = async (action, data={}) => {
      const r = await fetch("https://api.github.com/repos/fadzriforwork/fadzri/dispatches", {
        method:"POST", headers:{
          "User-Agent":"dhm-photo-editor",
          Authorization:"Bearer " + env.GH_DISPATCH_TOKEN,
          "Content-Type":"application/json"
        },
        body:JSON.stringify({event_type:"dhm-photo", client_payload:{
          action, update_id:u.update_id, chat_id:m.chat.id,
          message_id:m.message_id, owner:uid, ...data
        }})
      })
      return r.ok
    }

    const text = m.text?.trim() || ""
    const cmd = q ? q.data : text.toLowerCase().replace(/^\//,"").split(/[@\s]/)[0]
    const menu = {inline_keyboard:[[
      {text:"Start",callback_data:"start"},
      {text:"Mulai Edit Foto",callback_data:"edit"}
    ]]}
    const guide = "Kirim satu foto dengan caption berita di pesan yang sama. Untuk revisi, klik Edit Teks / Ulangi di bawah DHM.png."
    if (q) {
      if (cmd === "start" || cmd === "edit")
        return ack(await dispatch(cmd) ? "Panduan segera dikirim." : "Gagal membuka menu.")
      const match = /^redo:(\d+):(\d+)$/.exec(cmd)
      if (!match || match[1] !== uid || m.forward_origin)
        return ack("Pilih hasil edit milikmu sendiri.")
      const sent = await dispatch("prompt", {
        original_id:Number(match[2]), caption:m.caption || "",
        file_id:m.reply_to_message?.photo?.at(-1)?.file_id || ""
      })
      return ack(sent ? "Tunggu foto balasan, lalu balas dengan headline baru." : "Gagal memulai revisi.")
    }

    if (/^\/?(start|edit)(@\w+)?$/i.test(text)) {
      await dispatch("commands").catch(()=>false)
      return send((cmd === "start" ? "Selamat datang di DHM Photo Editor!\n\n" : "Siap edit!\n\n") + guide, menu)
    }
    const prev = m.reply_to_message
    if (text && prev?.from?.is_bot && prev.photo?.length &&
        prev.caption?.startsWith("Balas foto ini dengan headline baru • DHM " + uid + "\n")) {
      if (text.length > 120) return send("Maksimal 120 karakter. Balas lagi foto revisinya.")
      const sent = await dispatch("revise", {
        file_id:prev.photo.at(-1).file_id, original_id:prev.message_id,
        caption:prev.caption.split("\n").slice(1).join("\n"), headline:text
      })
      return sent ? ok() : send("Revisi gagal dikirim. Balas lagi foto revisinya.")
    }
    if (!m.photo?.length) return text ? send(guide,menu) : ok()
    if (!m.caption?.trim()) return send("Kirim ulang foto dengan caption berita.")
    const photo = m.photo.reduce((a,b)=>a.width*a.height>b.width*b.height?a:b)
    return await dispatch("photo",{file_id:photo.file_id,caption:m.caption})
      ? ok() : new Response(null,{status:503})
  }
}
