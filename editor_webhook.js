export default {
  async fetch(req, env) {
    if (req.method !== "POST") return new Response(null, {status:405})
    if (!env.WEBHOOK_SECRET || req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET)
      return new Response(null, {status:403})
    const {message:m, update_id} = await req.json()
    const allowed = (env.ALLOWED_USER_IDS || "").split(",").map(x=>x.trim())
    if (!m?.photo?.length || !allowed.includes(String(m.from?.id)))
      return new Response("ignored")
    if (!m.caption?.trim()) return Response.json({method:"sendMessage",
      chat_id:m.chat.id,text:"Kirim ulang fotonya dengan caption berita."})
    const photo=m.photo.reduce((a,b)=>a.width*a.height>b.width*b.height?a:b)
    const result=await fetch("https://api.github.com/repos/fadzriforwork/fadzri/dispatches",{
      method:"POST",headers:{"User-Agent":"dhm-photo-editor",
      Authorization:"Bearer "+env.GH_DISPATCH_TOKEN,"Content-Type":"application/json"},
      body:JSON.stringify({event_type:"dhm-photo",client_payload:{
        update_id,chat_id:m.chat.id,message_id:m.message_id,
        file_id:photo.file_id,caption:m.caption}})
    })
    return new Response(null,{status:result.ok?200:503})
  }
}
