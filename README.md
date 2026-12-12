# DHM News Auto-Poster

Bot Python untuk memantau postingan foto dari **@btgfeed, @cegilera.id, @halucymedia, @cretivox, dan @volix.media** dan mengirimnya ke Telegram. Edit daftar sumber di `config.json`.

Satu putaran memanggil [Actor resmi Instagram Post Scraper](https://apify.com/apify/instagram-post-scraper) sekali melalui `run-sync-get-dataset-items`. Actor meminta maksimal dua postingan per akun dan melewati pinned posts. Bot memproses maksimal tiga kandidat baru per putaran, termasuk slot yang dipakai untuk mencoba kiriman dokumen tertunda. Posting video/Reels dilewati. Untuk carousel campuran, bot memakai slide foto pertama. Jika Actor menyediakan beberapa versi dari slide yang sama, bot memilih yang memiliki dimensi piksel terbesar.

Ia mengirim **kartu 1080 × 1440** dengan caption bergaya DHM, lalu **foto sumber sebagai Document**. Caption dan dokumen mencantumkan `Via: @username` beserta URL postingan. Resolusi mengikuti yang diberikan Instagram lewat Actor. Gemini menghasilkan headline dan caption. Saat key kosong atau layanan gagal, bot memakai ringkasan ekstraktif lokal. Headline menggunakan kapital, maksimal 12 kata, dengan titik atau tanda seru penutup. Kartu memakai Arial Bold atau Liberation Sans Bold 52 px. Tambahkan `assets/logo_utama.png` dan `assets/logo_kategori.png` untuk memakai logo asli. Fallback teks mengikuti warna dan susunan referensi.

## Instal di macOS

Pakai [Python 3.12](https://www.python.org/downloads/macos/), buka folder hasil ekstrak, lalu jalankan:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
python news_bot.py --demo
open output/demo/1080x1440.png
```

Mode demo menggunakan postingan fiktif dan berjalan tanpa API atau kiriman Telegram. Salin `.env.example` ke `.env` dan isi nilainya sendiri di editor lokal. `.env` dikecualikan dari commit.

| Variabel | Isi |
| --- | --- |
| `APIFY_TOKEN` | Token API dari akun [Apify Free](https://console.apify.com/) |
| `TELEGRAM_BOT_TOKEN` | Token dari [BotFather](https://t.me/BotFather) |
| `TELEGRAM_CHAT_ID` | Chat ID **DHM DAILY UPDATE** atau `@username` bila channel publik |
| `GEMINI_API_KEY` | Opsional. API key proyek [Google AI Studio](https://aistudio.google.com/api-keys) dengan Free Tier dan billing nonaktif |

Tambahkan bot ke chat tujuan dan beri izin mengirim foto dan dokumen. Untuk channel, jadikan bot admin dengan izin posting. Gunakan `python news_bot.py --dry-run` untuk membuat pratinjau dari postingan Instagram sungguhan. Mode ini menggunakan kredit Apify, menyimpan hasil di `output/`, dan tidak mengirim Telegram atau mengubah riwayat. Jalankan `python news_bot.py` untuk pengiriman sungguhan dari Mac.

## GitHub Actions

1. Salin kode proyek ke default branch repo, termasuk `.github/workflows/auto_news.yml`, `.env.example`, `.gitignore`, dan folder `assets/`. Bila memperbarui repo yang sudah aktif, pertahankan `history.json` yang ada dan hindari menyalin riwayat kosong dari ZIP. Runner Linux standar di repositori publik gratis. Pada repo publik, Git juga menampilkan URL postingan yang pernah dikirim.
2. Buka **Settings → Secrets and variables → Actions**. Tambahkan tiga Secret wajib sesuai tabel dan, jika dipakai, `GEMINI_API_KEY`. Git tidak menyimpan token atau URL CDN sementara.
3. Buka **Actions → News Auto-Poster → Run workflow**. Pilih **demo** untuk tes gratis tanpa API, **preview** untuk pratinjau dari Apify, atau **live** untuk kirim ke Telegram. Mode demo dan preview menyediakan artifact **news-previews** bila ada hasil.
4. Jadwal bawaan berjalan setiap dua jam pada menit **17 WIB**. Jika salah satu Secret wajib kosong, jadwal melewati pengiriman. Kebijakan repo perlu mengizinkan `GITHUB_TOKEN` menulis history ke default branch. Jalankan hanya satu pemasang live untuk target yang sama.

## Kuota Apify

Apify Free memberi kredit USD 5 per bulan. Batas tiga kiriman hanya membatasi pemrosesan Gemini dan Telegram. Apify masih bisa menghitung sampai sepuluh hasil per putaran, termasuk postingan lama yang sudah ada di history. Bot meminta paket data dasar dan batas USD 0,02 per run lewat `maxTotalChargeUsd`. Jadwal dua jam sekali masih bisa menghabiskan kredit Free sebelum akhir bulan. Jika ingin anggaran terburuk sekitar USD 4,96 untuk putaran terjadwal selama 31 hari, ubah cron ke `17 */3 * * *` dan hindari pemakaian kredit untuk run lain. [Harga Apify](https://apify.com/pricing) · [Harga Actor](https://apify.com/apify/instagram-post-scraper/pricing) · [Opsi API](https://docs.apify.com/api/v2/actor-run-sync-get-dataset-items-post)

## Riwayat dan pemulihan

- `history.json` mencatat shortcode dan URL kanonis. URL berparameter dan kemunculan lintas profil untuk shortcode yang sama tidak membuat kiriman ganda. Kiriman dengan shortcode berbeda dianggap postingan terpisah.
- Riwayat disimpan sebelum dan sesudah tiap tahap. Jika respons Telegram tidak pasti, status `card_sending` atau `original_sending` menahan kiriman itu untuk dicek manual. `complete` berarti dua pesan selesai.
- Status `card_sent` berarti putaran berikutnya hanya mencoba mengirim Document, selama postingan masih termasuk dua hasil terbaru dan file mempunyai sidik jari yang sama. Jika postingan sudah keluar dari hasil terbaru, cek log dan selesaikan dokumen secara manual.
- Jika perlu memperbaiki status, nonaktifkan workflow sementara dan periksa chat. Atur `complete` jika kedua pesan sudah diterima, `card_sent` jika baru kartu yang diterima, atau hapus entri hanya jika kedua pesan pasti belum terkirim. Commit history sebelum mengaktifkan workflow lagi.
