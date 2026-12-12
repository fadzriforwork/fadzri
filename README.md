# DHM Raw Media + Clean Caption Forwarder

Bot Python meneruskan foto, carousel dan Reels dari btgfeed, cegilera.id, halucymedia, cretivox volix.media, jakarta.keras, ussfeeds, feelsgood.id_, lique.id, dan hai_online ke Telegram. Dependensi runtime hanya `requests`.

- Apify mengambil satu postingan terbaru per akun secara bawaan. Bot memproses maksimal lima postingan baru per putaran. Riwayat Git mengenali shortcode dan URL yang pernah dikirim. Filter berbasis aturan melewati kutipan motivasi/galau tanpa isyarat berita dan mencatat status `skipped_quote`.
- Foto tunggal dikirim melalui sendPhoto dengan fallback Document jika Telegram menolak foto tersebut. Carousel mengirim sampai 10 slide sebagai album. Video dikirim dari `videoUrl`. Jika tidak bisa diunggah, bot memakai thumbnail yang tersedia dan tautan media atau postingan asli.
- Bot mempertahankan teks dan kredit dari caption asal, menghapus hashtag lama dan menambahkan `#DHM #departemenHiburanMalam`. Caption di atas 1000 unit UTF-16 dikirim sebagai balasan teks. Album mendapat balasan karena Telegram tidak mendukung tombol inline pada album.
- Tombol **🔗 Lihat Postingan Asli** membuka permalink Instagram.

Isi `APIFY_TOKEN`, `TELEGRAM_BOT_TOKEN`, dan `TELEGRAM_CHAT_ID` sebagai GitHub Actions Secrets. Jalankan **Actions → News Auto-Poster → Run workflow → live** untuk mengirim ke Telegram. Mode **preview** membaca Apify dan mencatat kandidat di log tanpa mengirim. Jadwal tetap setiap tiga jam pada menit ke-17 WIB. Apify memiliki batas USD 0,02 per putaran. Maksimal 248 jadwal dalam 31 hari menyisakan kurang dari USD 0,05 dari kredit USD 5 dalam skenario batas maksimum. Run manual dan penggunaan Actor lain memakai kredit yang sama.

Untuk Mac atau Linux, buat virtual environment, instal `pip install -r requirements.txt`, ekspor variabel sesuai `.env.example`, lalu jalankan `python news_bot.py --preview` atau `python news_bot.py` untuk langsung mengirim. Jangan menjalankan lokal dan GitHub secara bersamaan memakai tujuan yang sama.

`history.json` di-commit sebelum dan sesudah pengiriman agar timeout tidak menyebabkan kiriman ganda. Jika status berhenti pada `*_sending`, cek pesan di Telegram sebelum mengubah status. `complete` menandai pengiriman selesai.
