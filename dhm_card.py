import base64
import html
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import requests

from news_bot import (APIFY_URL, ROOT, SHORTCODE, clean_caption, fetch_file,
                      image_urls, media_from_row, telegram)

CLEANUP_PROMPT = (
    "Remove all text, headlines, captions, logos, watermarks, graphic overlays, and dark gradient "
    "bars from this image. Reconstruct the natural background and subject seamlessly so it looks "
    "like a clean, unedited original photograph with zero text or logos. Keep the main subject, "
    "colors, and lighting completely identical."
)
IMAGE_EDIT_MODELS = {"gemini-3.1-flash-lite-image", "gemini-3.1-flash-image",
                     "gemini-2.5-flash-image", "gemini-2.0-flash-preview-image-generation"}


def clean_background(session, image, destination):
    from PIL import Image

    model = os.getenv("DHM_IMAGE_EDIT_MODEL", "").strip()
    token = os.getenv("GEMINI_API_KEY", "").strip()
    if not model or not token:
        missing = "DHM_IMAGE_EDIT_MODEL belum disetel" if not model else "GEMINI_API_KEY belum tersedia"
        print(f"AI clean-up dilewati: {missing}; memakai gambar sumber.")
        return image
    if model not in IMAGE_EDIT_MODELS:
        print("AI clean-up dilewati: model tidak didukung; memakai gambar sumber.")
        return image

    content, mime = image
    # Normalize formats that the image API may not accept inline.
    try:
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            with Image.open(io.BytesIO(content)) as source:
                buffer = io.BytesIO()
                source.convert("RGB").save(buffer, format="PNG")
                content, mime = buffer.getvalue(), "image/png"
        response = session.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": token},
            json={"contents": [{"parts": [
                      {"text": CLEANUP_PROMPT},
                      {"inline_data": {"mime_type": mime, "data": base64.b64encode(content).decode("ascii")}},
                  ]}],
                  "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}},
            timeout=(8, 100), allow_redirects=False,
        )
        if not response.ok:
            print(f"AI clean-up gagal (HTTP {response.status_code}); memakai gambar sumber.")
            return image
        for candidate in response.json().get("candidates", []):
            for part in candidate.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data") or {}
                if not inline.get("data") or not (inline.get("mimeType") or inline.get("mime_type") or "").startswith("image/"):
                    continue
                with Image.open(io.BytesIO(base64.b64decode(inline["data"], validate=True))) as edited:
                    edited.convert("RGB").save(destination, format="PNG")
                print(f"AI clean-up berhasil ({model}): {destination.name}.")
                return destination.read_bytes(), "image/png"
    except (requests.RequestException, ValueError, TypeError, OSError, AttributeError, Image.DecompressionBombError):
        pass
    print("AI clean-up tidak menghasilkan gambar yang dapat dipakai; memakai gambar sumber.")
    return image


def api_json(session, url, payload=None):
    try:
        response = session.post(url, json=payload, timeout=(6, 18), allow_redirects=False)
        body = response.json()
    except (requests.RequestException, ValueError):
        raise ValueError("Telegram API tidak dapat dihubungi") from None
    if not response.ok or not isinstance(body, dict) or body.get("ok") is not True:
        raise ValueError("Telegram API menolak permintaan")
    return body["result"]


def register(session, token):
    url = os.environ.get("DHM_WEBHOOK_URL", "").strip()
    secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
    parts = urlsplit(url)
    if (parts.scheme != "https" or not (parts.hostname or "").endswith(".workers.dev")
            or parts.path != "/telegram" or parts.query or parts.fragment or parts.username):
        raise ValueError("DHM_WEBHOOK_URL harus memakai endpoint HTTPS workers.dev/telegram")
    if not re.fullmatch(r"[A-Za-z0-9_-]{16,256}", secret):
        raise ValueError("TELEGRAM_WEBHOOK_SECRET belum disetel atau formatnya tidak valid")
    endpoint = f"https://api.telegram.org/bot{token}"
    existing = api_json(session, endpoint + "/getWebhookInfo").get("url")
    if existing and existing != url:
        raise ValueError("Bot sudah memakai webhook lain. Gunakan bot khusus atau migrasikan webhook tersebut.")
    status = session.get(url, timeout=(6, 15), allow_redirects=False)
    if status.status_code != 405:
        raise ValueError("Worker belum merespons di endpoint /telegram")
    api_json(session, endpoint + "/setWebhook", {
        "url": url, "secret_token": secret, "allowed_updates": ["callback_query"],
    })
    if api_json(session, endpoint + "/getWebhookInfo").get("url") != url:
        raise ValueError("Telegram belum mencatat webhook DHM")
    print("Webhook DHM terdaftar")


def telegram_image(session, token, file_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,512}", file_id):
        return None
    try:
        info = api_json(session, f"https://api.telegram.org/bot{token}/getFile", {"file_id": file_id})
        path = info.get("file_path", "")
        if not re.fullmatch(r"[A-Za-z0-9_/-]+\.(?:jpg|jpeg|png|webp)", path, re.I):
            return None
        url = f"https://api.telegram.org/file/bot{token}/{path}"
        return fetch_file(session, url, 10_000_000, "https://telegram.org/")
    except ValueError:
        return None


def instagram_source(session, shortcode, kind):
    token = os.getenv("APIFY_TOKEN", "").strip()
    if not token:
        return None, ""
    url = f"https://www.instagram.com/{kind}/{shortcode}/"
    try:
        response = session.post(
            APIFY_URL, headers={"Authorization": f"Bearer {token}"},
            params={"timeout": 160, "maxTotalChargeUsd": 0.02},
            json={"username": [url], "resultsLimit": 1, "dataDetailLevel": "basicData"},
            timeout=(8, 195), allow_redirects=False,
        )
        if response.status_code not in {200, 201}:
            return None, ""
        for item in response.json():
            if not isinstance(item, dict) or item.get("shortCode") != shortcode:
                continue
            urls = image_urls(item)
            urls.extend(url for media in media_from_row(item) for url in (
                media.thumbnails if media.kind == "video" else media.urls))
            for photo in dict.fromkeys(urls):
                image = fetch_file(session, photo, 10_000_000, url)
                if image and image[1].startswith("image/"):
                    return image, str(item.get("caption") or "")
            return None, str(item.get("caption") or "")
    except (ValueError, requests.RequestException, TypeError):
        pass
    return None, ""


def headline(caption):
    lines = []
    for raw_line in clean_caption(caption).splitlines():
        line = " ".join(re.sub(r"https?://\S+", "", raw_line).split())
        if not line or re.match(
            r"(?i)^(?:(?:via|source|sumber|foto|credit|kredit)\s*:|🕒 Diposting:|🎬)", line,
        ):
            continue
        line = re.sub(r"(?i)^(?:headline|judul)\s*:\s*", "", line)
        if not any(char.isalpha() for char in line):
            continue
        if re.match(r"(?i)^\s*(?:headline|judul)\s*:", raw_line):
            return line
        lines.append(line)
    if not lines:
        return "KABAR TERBARU DARI UNGGAHAN INSTAGRAM."
    # Keep the source lead verbatim rather than creating an editorial hook.
    lead = lines[0]
    for match in re.finditer(r"[.!?]+(?=\s|$)", lead):
        fragment = lead[:match.start()]
        previous = fragment.split()[-1].rstrip(".") if fragment.split() else ""
        if previous.casefold() in {"dr", "prof", "no", "pt", "cv", "mr", "mrs", "st", "rp", "jl"}:
            continue
        if len(previous) == 1 and previous.isalpha() and match[0] == ".":
            continue
        return lead[:match.end()]
    return lead


def render(image, title, output):
    from PIL import ImageFont
    from playwright.sync_api import sync_playwright

    content, mime = image
    if mime not in {"image/jpeg", "image/png", "image/webp", "image/avif"}:
        raise ValueError("Format gambar sumber belum didukung")
    template = (ROOT / "dhm-template.html").read_text(encoding="utf-8")
    page_html = template.replace("{{IMAGE_URL}}", f"data:{mime};base64,{base64.b64encode(content).decode('ascii')}")
    page_html = page_html.replace("{{HEADLINE_TEXT}}", html.escape(title))
    font = ROOT / "LeagueSpartan-Bold.ttf"
    if not font.is_file():
        raise ValueError("File LeagueSpartan-Bold.ttf belum tersedia di root runner")
    font_data = font.read_bytes()
    if len(font_data) <= 50_000 or font_data[:4] != b"\x00\x01\x00\x00":
        raise ValueError("LeagueSpartan-Bold.ttf bukan file TrueType yang valid atau ukurannya tidak lebih dari 50 KB")
    try:
        axes = ImageFont.truetype(io.BytesIO(font_data), size=64).get_variation_axes()
    except OSError as error:
        raise ValueError("File League Spartan tidak bisa dibaca sebagai font variabel") from error
    if not any(axis["name"] == b"Weight" and axis["minimum"] <= 800 <= axis["maximum"] for axis in axes):
        raise ValueError("Font lokal tidak menyediakan axis Weight untuk bobot 800")
    font_url = "data:font/ttf;base64," + base64.b64encode(font_data).decode()
    page_html = page_html.replace("{{LEAGUE_SPARTAN_FONT}}", font_url)
    overlay = ROOT / "overlay_dhm.png"
    if not overlay.is_file():
        raise ValueError("overlay_dhm.png belum tersedia di root repo")
    overlay_url = "data:image/png;base64," + base64.b64encode(overlay.read_bytes()).decode()
    page_html = page_html.replace('src="overlay_dhm.png"', f'src="{overlay_url}"')
    options = {}
    if os.getenv("PLAYWRIGHT_CHROMIUM_PATH"):
        options["executable_path"] = os.environ["PLAYWRIGHT_CHROMIUM_PATH"]
    with sync_playwright() as engine, engine.chromium.launch(**options) as browser:
        page = browser.new_page(viewport={"width": 1080, "height": 1440}, device_scale_factor=1)
        page.route("**/*", lambda route: route.abort())
        page.set_content(page_html, wait_until="load")
        page.evaluate(r"""async () => {
            await Promise.all([...document.images].map(image => image.decode()));
            const overlay = document.querySelector('.overlay');
            if (overlay.naturalWidth !== 1080 || overlay.naturalHeight !== 1440) {
                throw new Error('Overlay Canva harus berukuran tepat 1080 × 1440 px.');
            }
            const title = document.querySelector('.headline');
            const faces = await document.fonts.load('800 64px "League Spartan"', title.textContent);
            await document.fonts.ready;
            const style = getComputedStyle(title);
            if (!faces.some(face => face.status === 'loaded') || style.fontWeight !== '800'
                || style.fontVariationSettings !== '"wght" 800') {
                throw new Error('Font lokal League Spartan 800 tidak berhasil dimuat.');
            }
            const words = title.textContent.trim().split(/\s+/);
            const fits = () => title.getBoundingClientRect().bottom <= 1415;
            if (!fits()) {
                let low = 1, high = words.length - 1, count = 1;
                while (low <= high) {
                    const middle = Math.floor((low + high) / 2);
                    title.textContent = words.slice(0, middle).join(' ') + '…';
                    if (fits()) {
                        count = middle;
                        low = middle + 1;
                    } else {
                        high = middle - 1;
                    }
                }
                title.textContent = words.slice(0, count).join(' ') + '…';
            }
        }""")
        page.screenshot(path=output)
        print("Render 1080 × 1440: foto, overlay Canva, dan headline sumber; League Spartan lokal 800 loaded.")


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    target = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    operation = os.getenv("DHM_OPERATION", "render")
    if not re.fullmatch(r"\d+:[\w-]+", token):
        raise ValueError("TELEGRAM_BOT_TOKEN belum tersedia")
    with requests.Session() as session:
        if operation == "register":
            register(session, token)
            return
        if operation != "render":
            raise ValueError("Operasi workflow tidak valid")
        shortcode = os.environ.get("DHM_SHORTCODE", "")
        kind = os.environ.get("DHM_POST_KIND") or "p"
        anchor = os.environ.get("DHM_REPLY_TO", "")
        if not SHORTCODE.fullmatch(shortcode) or kind not in {"p", "reel"} or not re.fullmatch(r"[1-9]\d{0,14}", anchor):
            raise ValueError("Shortcode, jenis post, atau ID pesan sumber tidak valid")
        if not re.fullmatch(r"-?\d+", target):
            raise ValueError("TELEGRAM_CHAT_ID harus berupa ID numerik untuk balasan")
        caption = os.environ.get("DHM_CAPTION", "").strip()
        image = telegram_image(session, token, os.environ.get("DHM_FILE_ID", ""))
        if not image or not clean_caption(caption):
            source_image, source_caption = instagram_source(session, shortcode, kind)
            image = image or source_image
            caption = source_caption or caption
        if not image:
            raise ValueError("Foto atau cover sumber belum bisa diambil dari Telegram maupun Apify")
        output = Path("dhm-card.png")
        cleaned = clean_background(session, image, Path("cleaned_bg.png"))
        render(cleaned, headline(caption), output)
        result = telegram(session, token, target, "sendPhoto",
                          {"reply_parameters": json.dumps({"message_id": int(anchor)})},
                          {"photo": (output.name, output, "image/png")})
        print(f"Kartu DHM terkirim sebagai balasan ke pesan {anchor}. ID hasil: {result[0]}")


if __name__ == "__main__":
    try:
        main()
    except (requests.RequestException, ValueError) as error:
        raise SystemExit(str(error) if isinstance(error, ValueError) else "Permintaan jaringan gagal") from None
