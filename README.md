# DHM Raw Media + Clean Caption Forwarder

Bot Python meneruskan foto, carousel dan Reels dari btgfeed, cegilera.id, halucymedia, cretivox volix.media, jakarta.keras, ussfeeds, feelsgood.id_, lique.id, dan hai_online ke Telegram. Dependensi runtime hanya `requests`.

- Apify mengambil satu postingan terbaru per akun secara bawaan. Bot memproses maksimal lima postingan baru per putaran. Riwayat Git mengenali shortcode dan URL yang pernah dikirim. Filter global membaca caption serta foto, slide, atau cover video. Gemini dipakai bila `GEMINI_API_KEY` tersedia (opsional); saat tidak tersedia, Tesseract membaca teks Indonesia dan Inggris. Kutipan atau curhatan tanpa nilai informasi dicatat sebagai `skipped_quote`. Visual yang belum berhasil diperiksa ditunda.
- Foto tunggal dikirim melalui sendPhoto dengan fallback Document jika Telegram menolak foto tersebut. Carousel mengirim sampai 10 slide sebagai album. Video dikirim dari `videoUrl`. Jika tidak bisa diunggah, bot memakai thumbnail yang tersedia dan tautan media atau postingan asli.
- Bot mempertahankan teks dan kredit dari caption asal, menghapus hashtag lama dan menambahkan `#DHM #departemenHiburanMalam`. Caption di atas 1000 unit UTF-16 dikirim sebagai balasan teks. Album mendapat balasan karena Telegram tidak mendukung tombol inline pada album.
- Tombol **🔗 Lihat Postingan Asli** membuka permalink Instagram.

Isi `APIFY_TOKEN`, `TELEGRAM_BOT_TOKEN`, dan `TELEGRAM_CHAT_ID` sebagai GitHub Actions Secrets. Jalankan **Actions → News Auto-Poster → Run workflow → live** untuk mengirim ke Telegram. Mode **preview** membaca Apify dan mencatat kandidat di log tanpa mengirim. Jadwal berjalan setiap dua jam pada menit ke-27 WIB. Apify memiliki batas USD 0,02 per putaran. Jadwal ini dapat menghabiskan kredit gratis sebelum akhir bulan.

Untuk Mac atau Linux, pasang Tesseract dengan data bahasa `ind` dan `eng` jika memakai OCR lokal, buat virtual environment, instal `pip install -r requirements.txt`, ekspor variabel sesuai `.env.example`, lalu jalankan `python news_bot.py --preview` atau `python news_bot.py` untuk langsung mengirim. Jangan menjalankan lokal dan GitHub secara bersamaan memakai tujuan yang sama.

`history.json` di-commit sebelum dan sesudah pengiriman agar timeout tidak menyebabkan kiriman ganda. Jika status berhenti pada `*_sending`, cek pesan di Telegram sebelum mengubah status. `complete` menandai pengiriman selesai.
