# Template DHM dengan tombol

Raw media tetap dikirim oleh News Auto-Poster. Kartu hanya dibuat oleh workflow **DHM On-Demand Card** saat dipanggil. Teks dan tampilan kartu berasal dari `dhm-template.html`. Setelah webhook terdaftar, kiriman baru punya tombol **DHM** dan **Link Post**. Album menaruh tombol di balasan. Jadwal tetap setiap dua jam pada menit ke-27 WIB.

## Aktifkan di akun Cloudflare

1. Deploy repo sebagai Cloudflare Worker Free. Gunakan `wrangler.toml` dengan entry point `dhm-worker.mjs`, atau salin isi file Worker ke editor Cloudflare.
2. Tambahkan binding **Secret** pada Worker: `TELEGRAM_BOT_TOKEN` (bot yang sama), `TELEGRAM_CHAT_ID` (ID grup numerik), `TELEGRAM_WEBHOOK_SECRET` (nilai acak 16–256 karakter memakai huruf, angka, garis bawah, atau minus), dan `GITHUB_TOKEN` (fine-grained token hanya untuk repo `fadzriforwork/fadzri`, Actions Read and write).
3. Di GitHub **Settings → Secrets and variables → Actions**, tambahkan **Secret** `TELEGRAM_WEBHOOK_SECRET` dengan nilai yang sama. Di tab **Variables**, buat `DHM_WEBHOOK_URL` berisi URL `https://NAMA.SUBDOMAIN.workers.dev/telegram`.
4. Jalankan **DHM On-Demand Card → Run workflow → operation: register** sekali. Registrasi berhenti jika bot sudah memakai webhook lain.
5. Jalankan **News Auto-Poster → live**, atau tunggu jadwal. Klik **DHM** pada kiriman baru. Worker langsung memberi pop-up dan memicu render. Kartu dikirim sebagai balasan ke pesan sumber. Riwayat raw media tetap berlaku. Kiriman lama tidak diedit.

Jika foto Telegram atau caption tidak tersedia, renderer mencoba satu lookup Apify dari shortcode, yang dapat memakai kredit. API key Gemini opsional. Saat Gemini tidak tersedia, headline lokal memakai potongan caption sampai 13 kata. Jadwal pengiriman tidak perlu laptop menyala. URL Worker harus terdaftar sebelum tombol DHM ditampilkan.

## Pembersihan foto opsional

Set variabel GitHub `DHM_IMAGE_EDIT_MODEL` ke `gemini-3.1-flash-lite-image` bila ingin mengaktifkan model edit gambar berbayar memakai `GEMINI_API_KEY`. Tahap ini hanya dipanggil saat render kartu. Hasil valid disimpan sebagai `cleaned_bg.png`. Jika model/key tidak disetel atau API gagal, kartu memakai gambar sumber. Gunakan log render untuk membedakan hasil AI dan fallback.
