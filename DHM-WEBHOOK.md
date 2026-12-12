# Template DHM dengan tombol

Raw media tetap dikirim oleh News Auto-Poster. Kartu hanya dibuat oleh workflow **DHM On-Demand Card** saat dipanggil. Teks dan tampilan kartu berasal dari `dhm-template.html`. Setelah webhook terdaftar, kiriman baru punya tombol **DHM** dan **Link Post**. Album menaruh tombol di balasan. Jadwal tetap setiap dua jam pada menit ke-27 WIB.

## Aktifkan di akun Cloudflare

1. Deploy repo sebagai Cloudflare Worker Free. Gunakan `wrangler.toml` dengan entry point `dhm-worker.mjs`, atau salin isi file Worker ke editor Cloudflare.
2. Tambahkan binding **Secret** pada Worker: `TELEGRAM_BOT_TOKEN` (bot yang sama), `TELEGRAM_CHAT_ID` (ID grup numerik), `TELEGRAM_WEBHOOK_SECRET` (nilai acak 16–256 karakter memakai huruf, angka, garis bawah, atau minus), dan `GITHUB_TOKEN` (fine-grained token hanya untuk repo `fadzriforwork/fadzri`, Actions Read and write).
3. Di GitHub **Settings → Secrets and variables → Actions**, tambahkan **Secret** `TELEGRAM_WEBHOOK_SECRET` dengan nilai yang sama. Di tab **Variables**, buat `DHM_WEBHOOK_URL` berisi URL `https://NAMA.SUBDOMAIN.workers.dev/telegram`.
4. Jalankan **DHM On-Demand Card → Run workflow → operation: register** sekali. Registrasi berhenti jika bot sudah memakai webhook lain.
5. Jalankan **News Auto-Poster → live**, atau tunggu jadwal. Klik **DHM** pada kiriman baru. Worker langsung memberi pop-up dan memicu render. Kartu dikirim sebagai balasan ke pesan sumber. Riwayat raw media tetap berlaku. Kiriman lama tidak diedit.

Jika foto Telegram atau caption tidak tersedia, renderer mencoba satu lookup Apify dari shortcode, yang dapat memakai kredit. Headline diambil langsung dari judul atau kalimat utama caption sumber, dengan tagar dan mention dibersihkan. Judul sumber tetap verbatim dalam huruf kapital. Jadwal pengiriman tidak perlu laptop menyala. URL Worker harus terdaftar sebelum tombol DHM ditampilkan.

## Pembersihan foto wajib

Workflow render memakai `GEMINI_API_KEY` untuk meminta koordinat overlay lewat endpoint teks Gemini 3.5 Flash-Lite Vision, pengganti 2.5 Flash yang tidak tersedia untuk key baru. OpenCV membuat mask dengan padding 10 px dan membersihkan area itu di runner menggunakan Telea. Tidak ada panggilan API pembuatan gambar. Foto yang lulus pemeriksaan ulang disimpan sebagai `cleaned_bg.png`. Jika kuota Vision habis atau overlay tetap terdeteksi, kartu tidak dikirim. Untuk carousel, bot memeriksa kandidat slide alternatif dari Apify. Tidak ada panggilan Gemini untuk penulisan ulang headline. Jika judul sumber tidak muat dalam ukuran desain yang dikunci, render berhenti sebelum mengirim. Overlay diambil dari `OVERLAY DHM NEWS.png`; pada ekspor contoh yang dikenal, headline contoh di dalam PNG dikeluarkan saat render.
