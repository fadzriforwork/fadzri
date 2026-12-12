# News Auto-Poster

Bot Python untuk mengirim paket berita ke Telegram dengan merek Departemen Hiburan Malam. Setiap berita menghasilkan dua pesan berurutan. Pesan pertama berisi kartu 1080 × 1440 px dan caption Instagram. Pesan kedua berisi foto asli sebagai Document dan URL artikel. Maksimal tiga berita per putaran, termasuk dokumen tertunda yang dilanjutkan.

## 1. Instal di macOS

Buka Terminal dari folder hasil ekstrak ZIP. Pakai Python 3.12 dari [python.org](https://www.python.org/downloads/macos/) atau, jika sudah punya Homebrew, jalankan `brew install python@3.12`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
python news_bot.py --demo
open output/demo/1080x1440.png
```

Mode demo memakai artikel fiktif dan latar warna untuk memeriksa render. Jalankan `python news_bot.py --dry-run` untuk mencoba RSS dan ekstraksi artikel sungguhan. Pratinjau kartu, foto asli, dan JSON caption disimpan di `output/`. Kedua mode berjalan tanpa mengirim Telegram atau mengubah `history.json`.

## 2. Siapkan akun dan jalankan dari Mac

1. Buat atau pilih bot melalui [@BotFather](https://t.me/BotFather). Untuk grup, tambahkan bot dan izinkan pengiriman foto serta dokumen. Untuk channel, jadikan bot admin dengan izin mengirim postingan. Untuk chat pribadi, tekan **Start** pada bot.
2. Catat ID chat target sebagai angka, termasuk tanda minus untuk grup/channel yang menggunakannya. Channel publik juga menerima `@username`. Untuk mengambil ID numerik, kirim pesan `/start` untuk chat pribadi atau perintah `/start@USERNAME_BOT` di grup. Lalu, setelah token diatur seperti di bawah, jalankan perintah identifikasi ID.
3. Buat API key di [Google AI Studio](https://aistudio.google.com/api-keys) pada proyek dengan **Free Tier** dan billing nonaktif. Masukkan nilainya hanya di Terminal lokal atau GitHub Secrets.

Di Terminal macOS dengan shell bawaan zsh, ini membaca token dan key tanpa menampilkannya atau menyimpan nilainya dalam riwayat perintah.

```zsh
read -rs 'TELEGRAM_BOT_TOKEN?Token bot: '; print
export TELEGRAM_BOT_TOKEN
```

Jika memakai ID numerik dan belum mengetahuinya, perintah ini menampilkan ID dan judul chat dari update terbaru. Bot yang sudah punya webhook aktif tidak bisa memakai getUpdates. Gunakan bot khusus baru atau dapatkan ID dari sistem yang menangani webhook aktif.

```bash
python - <<'PY'
import os
import requests

token = os.environ["TELEGRAM_BOT_TOKEN"]
try:
    data = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15).json()
except (requests.RequestException, ValueError):
    raise SystemExit("Telegram belum dapat dihubungi.")
if not data.get("ok"):
    raise SystemExit("getUpdates gagal. Periksa token atau webhook bot.")
for update in data["result"]:
    message = update.get("message") or update.get("channel_post") or update.get("my_chat_member")
    if message:
        chat = message["chat"]
        print(chat["id"], chat.get("title") or chat.get("username") or chat["type"])
PY
```

```zsh
read -r 'TELEGRAM_CHAT_ID?Chat ID: '
read -rs 'GEMINI_API_KEY?Gemini API key (Enter untuk ringkasan lokal): '; print
export TELEGRAM_CHAT_ID GEMINI_API_KEY
python news_bot.py --dry-run
python news_bot.py
```

Perintah terakhir mengirim pesan sungguhan dan memperbarui riwayat lokal. Periksa target sebelum menjalankannya.

## 3. Jalankan tiap jam lewat GitHub Actions

1. Buat repositori **public** jika ingin menit komputasi runner standar tanpa biaya. Repositori public membuat kode dan history URL berita terlihat publik. Repo private memakai kuota menit akun. GitHub menyediakan jadwal terbaik-usaha yang dapat terlambat, dan jadwal repo public dapat nonaktif setelah 60 hari tanpa aktivitas. [Harga Actions](https://docs.github.com/en/actions/concepts/billing-and-usage) · [Aturan jadwal](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
2. Dari folder proyek, unggah seluruh proyek termasuk `.github/`, `.gitignore`, dan `history.json`. Pertahankan history yang sudah terisi jika sebelumnya pernah mengirim ke target yang sama. Buat repository kosong tanpa README bawaan jika memakai perintah berikut.

```bash
git init -b main
git add .gitignore .github README.md requirements.txt config.json template.html news_bot.py history.json
git commit -m "Add Telegram news auto-poster"
git remote add origin https://github.com/USERNAME/NAMA-REPO.git
git push -u origin main
```

3. Buka **Settings → Secrets and variables → Actions → New repository secret**. Tambahkan `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` dan, jika memakai Gemini, `GEMINI_API_KEY`. Jangan masukkan nilai tersebut ke kode atau file JSON.
4. Pastikan **Actions** aktif dan kebijakan repo/organisasi memperbolehkan `GITHUB_TOKEN` menulis ke default branch. Workflow meminta `contents: write` dan hanya meng-commit `history.json`. Branch rules yang mengharuskan pull request atau signed commit dapat memblokir commit/push bot. Pakai repo khusus dengan aturan yang mengizinkan alur ini.
5. Buka **Actions → News Auto-Poster → Run workflow**. Biarkan `dry_run` dicentang untuk uji pertama, lalu cek log dan unduh artifact **news-previews** bila ada kandidat. Untuk uji kirim, jalankan lagi dengan `dry_run` tidak dicentang.
6. Setelah workflow masuk default branch, jadwal berjalan tiap jam pada menit **17 WIB**, termasuk saat Mac mati. Jalankan hanya satu pemasang live untuk target yang sama. Setelah cloud aktif, gunakan `--dry-run` untuk uji dari Mac agar riwayat cloud dan lokal tidak bersaing.

Jika ada `logo.png`, tambahkan di samping template dan commit juga. Jika kosong, kartu menampilkan nama merek dari pengaturan. Sesuaikan feed, tagar, filter kata, usia berita, dan batas kiriman lewat `config.json`.

## Kuota, sumber, dan pemulihan

- Model bawaan `gemini-3.5-flash-lite` adalah pengganti resmi `gemini-2.5-flash`. Gunakan Free Tier tanpa billing. Tidak ada cara untuk mendeteksi tier key lewat skrip ini. Kuota akun bisa berubah, dan akses bergantung pada kelayakan proyek. Saat key kosong atau Gemini gagal, fallback bawaan membuat headline dan caption ekstraktif dari pembuka artikel. Set `fallback_local` ke `false` jika ingin melewati artikel ketika Gemini gagal. [Siklus model](https://aistudio.google.com/docs/deprecations) · [Harga Gemini](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)
- Feed bawaan adalah CNN Indonesia Hiburan, detikHot, dan ANTARA Hiburan. Gunakan RSS penerbit yang memberi URL artikel langsung. Bot melewati tautan Google News yang masih berupa URL perantara, artikel tanpa tanggal valid, artikel yang terhalang akses, atau artikel tanpa foto/teks yang dapat dibaca. Resolusi foto asli mengikuti file yang disediakan penerbit.
- Riwayat mengenali URL kanonis dan judul yang dinormalisasi. Liputan berbeda dengan URL dan judul berbeda dapat masuk sebagai berita terpisah. Workflow mengunci eksekusi bersamaan dan mendorong riwayat ke Git sebelum dan setelah setiap pengiriman. Jika push sebelum pengiriman gagal, permintaan Telegram belum dijalankan pada tahap tersebut.
- `card_sent` berarti kartu sudah terkirim. Putaran berikutnya hanya mencoba Document, dengan memeriksa sidik file agar foto yang berubah tidak dikirim sebagai foto asli. `complete` berarti kedua pesan selesai.
- `card_sending` atau `original_sending` berarti hasil tahap tersebut perlu dikonfirmasi. Status ini muncul jika proses terputus atau respons Telegram tidak pasti. Bot menahannya agar tidak mengirim ulang otomatis. Untuk pemulihan, nonaktifkan workflow sementara dan cek chat memakai URL/ID riwayat di log. Jika kedua pesan sudah ada, ubah status ke `complete`. Jika hanya kartu yang sudah ada, ubah status ke `card_sent`. Jika keduanya jelas belum terkirim, hapus entri untuk mengizinkan pemrosesan ulang selama artikel masih masuk batas usia. Commit perubahan history sebelum mengaktifkan workflow kembali.
