import base64
import hashlib
import html
import io
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import requests

from news_bot import (APIFY_URL, GEMINI_URL, HISTORY, ROOT, SHORTCODE, fetch_file,
                      image_urls, media_from_row, telegram)

DETECTION_PROMPT = (
    "Locate all overlaid editorial elements requiring removal from this Instagram news image: "
    "poster headlines, subtitles, graphic text, publisher logos (including tiny or faint logos such "
    "as hai), stars or icons that form a logo, and watermarks. Use separate tight rectangles around "
    "individual lines or marks rather than one huge rectangle. Do not include real-world lettering "
    "physically present in the photographed scene, or faces and natural subjects. "
    "Return JSON only: {\"boxes\":[{\"bounding_box\":[ymin,xmin,ymax,xmax]}]}. "
    "Use integer coordinates normalized to 0–1000, in Y,X,Y,X order. "
    "Return {\"boxes\":[]} only if there are no visible editorial overlays."
)
BOX_SCHEMA = {
    "type": "object",
    "properties": {"boxes": {"type": "array", "items": {
        "type": "object",
        "properties": {"bounding_box": {"type": "array", "items": {"type": "integer"},
                                         "minItems": 4, "maxItems": 4}},
        "required": ["bounding_box"],
    }}},
    "required": ["boxes"],
}
CANVA_SAMPLE = "df68d8c1d49842f7162232f1606aa3cb4cb50565e4105946c7469b7c0956baeb"
OVERLAY_NAME = "OVERLAY DHM NEWS.png"


def image_part(image):
    data, mime = image
    return {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode("ascii")}}


def gemini_choice(session, token, parts, url=GEMINI_URL):
    try:
        response = session.post(url, headers={"x-goog-api-key": token},
                                json={"contents": [{"parts": parts}]},
                                timeout=(6, 22), allow_redirects=False)
        if response.ok:
            body = response.json()["candidates"][0]["content"]["parts"]
            return "".join(part.get("text", "") for part in body if not part.get("thought")).strip()
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError):
        pass
    return ""


def photo_preview(image, size=(512, 680)):
    from PIL import Image

    with Image.open(io.BytesIO(image[0])) as source:
        source.thumbnail(size)
        output = io.BytesIO()
        source.convert("RGB").save(output, format="JPEG", quality=82)
        return output.getvalue(), "image/jpeg"


def gemini_error(response, token):
    try:
        error = response.json().get("error", {})
        status = str(error.get("status", ""))
        if not re.fullmatch(r"[A-Z_]{1,40}", status):
            status = ""
        message = " ".join(str(error.get("message", "")).replace(token, "[redacted]").split())
        message = re.sub(r"https?://\S+|AIza[A-Za-z0-9_-]{20,}", "[redacted]", message)
        return " ".join(part for part in (status, message[:220]) if part)
    except (ValueError, AttributeError, TypeError):
        return ""


def detect_boxes(session, token, image):
    photo = photo_preview(image, size=(1536, 1536))
    try:
        response = session.post(
            GEMINI_URL, headers={"x-goog-api-key": token},
            json={"contents": [{"parts": [{"text": DETECTION_PROMPT}, image_part(photo)]}],
                  "generationConfig": {"responseMimeType": "application/json",
                                       "responseJsonSchema": BOX_SCHEMA}},
            timeout=(8, 35), allow_redirects=False,
        )
        if not response.ok:
            detail = gemini_error(response, token)
            raise ValueError(f"Clean-up status: FAILED — Gemini Vision HTTP {response.status_code}. {detail}")
        parts = response.json()["candidates"][0]["content"]["parts"]
        payload = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))
        entries = payload["boxes"]
        if not isinstance(entries, list):
            raise TypeError
        boxes = []
        for entry in entries:
            rect = entry["bounding_box"]
            if len(rect) != 4 or any(type(value) is not int or not 0 <= value <= 1000 for value in rect):
                raise TypeError
            y1, x1, y2, x2 = rect
            if y1 >= y2 or x1 >= x2:
                raise TypeError
            boxes.append((y1, x1, y2, x2))
        return boxes
    except ValueError as error:
        if str(error).startswith("Clean-up status:"):
            raise
    except (requests.RequestException, KeyError, IndexError, TypeError, AttributeError):
        pass
    raise ValueError("Clean-up status: FAILED — respons koordinat Gemini Vision tidak valid.")


def inpaint_boxes(pixels, boxes):
    import cv2
    import numpy as np

    height, width = pixels.shape[:2]
    mask = np.zeros((height, width), dtype=np.uint8)
    for y1, x1, y2, x2 in boxes:
        top = max(0, math.floor(y1 * height / 1000) - 10)
        left = max(0, math.floor(x1 * width / 1000) - 10)
        bottom = min(height, math.ceil(y2 * height / 1000) + 10)
        right = min(width, math.ceil(x2 * width / 1000) + 10)
        mask[top:bottom, left:right] = 255
    if cv2.countNonZero(mask) > width * height * 0.65:
        raise ValueError("Clean-up status: FAILED — area overlay terlalu besar untuk inpainting yang aman.")
    return cv2.inpaint(pixels, mask, 5, cv2.INPAINT_TELEA)


def clean_background(session, image, destination):
    import cv2
    import numpy as np
    from PIL import Image, ImageOps

    token = os.getenv("GEMINI_API_KEY", "").strip()
    try:
        with Image.open(io.BytesIO(image[0] if image else b"")) as original:
            source = ImageOps.exif_transpose(original).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        print("Clean-up status: FALLBACK — foto tidak terbaca; memakai latar polos.")
        source = Image.new("RGB", (1080, 1440), "black")
        token = ""
    pixels = np.asarray(source)
    for pass_number in range(3):
        buffer = io.BytesIO()
        Image.fromarray(pixels).save(buffer, format="PNG")
        current = buffer.getvalue(), "image/png"
        if not token:
            print("Clean-up status: FALLBACK — pemeriksaan Vision dilewati.")
            break
        try:
            boxes = detect_boxes(session, token, current)
            print(f"Vision overlay pass {pass_number + 1}: {len(boxes)} area terdeteksi.", flush=True)
            if not boxes:
                print("Clean-up status: SUCCESS")
                break
            if pass_number == 2:
                print("Clean-up status: FALLBACK — overlay tersisa; memakai hasil pembersihan terakhir.")
                break
            pixels = inpaint_boxes(pixels, boxes)
        except (ValueError, OSError, cv2.error):
            print("Clean-up status: FALLBACK — pembersihan terganggu; memakai gambar terakhir yang valid.")
            break
    destination.write_bytes(current[0])
    return current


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


def choose_photo(session, candidates):
    if len(candidates) == 1:
        return candidates[0][1]
    parts = [{"text": (
        "Select the most natural photo slide from this Instagram carousel. Avoid a poster, "
        "large typography, editorial graphics or black text bars. Prefer the image that clearly "
        "shows the main subject. Return only the slide number shown before the image."
    )}]
    for index, image in candidates:
        parts.extend([{"text": f"Slide {index}"}, image_part(photo_preview(image))])
    choice = gemini_choice(session, os.environ.get("GEMINI_API_KEY", ""), parts)
    match = re.fullmatch(r"(?:Slide\s*)?(\d+)", choice, flags=re.IGNORECASE)
    selected = int(match[1]) if match else candidates[0][0]
    for index, image in candidates:
        if index == selected:
            print(f"Smart Slide Picker: slide {index}.")
            return image
    print(f"Smart Slide Picker: fallback slide {candidates[0][0]}.")
    return candidates[0][1]


def instagram_source(session, shortcode, kind):
    token = os.getenv("APIFY_TOKEN", "").strip()
    if not token:
        return None, "", "", ""
    url = f"https://www.instagram.com/{kind}/{shortcode}/"
    caption = title = media_name = ""
    try:
        response = session.post(
            APIFY_URL, headers={"Authorization": f"Bearer {token}"},
            params={"timeout": 160, "maxTotalChargeUsd": 0.02},
            json={"username": [url], "resultsLimit": 1, "dataDetailLevel": "basicData"},
            timeout=(8, 195), allow_redirects=False,
        )
        if response.status_code not in {200, 201}:
            return None, "", "", ""
        for item in response.json():
            if not isinstance(item, dict) or item.get("shortCode") != shortcode:
                continue
            caption = str(item.get("caption") or "")
            title = str(item.get("title") or item.get("headline") or "")
            media_name = str(item.get("sourceName") or item.get("ownerFullName") or item.get("ownerUsername") or "")
            media = media_from_row(item)
            if len(media) > 1:
                candidates = []
                # Alternatives precede the cover, which often contains the text poster.
                for index, slide in (list(enumerate(media, 1))[1:6] + [(1, media[0])]):
                    if slide.kind != "photo":
                        continue
                    for photo in slide.urls[:2]:
                        image = fetch_file(session, photo, 10_000_000, url)
                        if image and image[1].startswith("image/"):
                            try:
                                photo_preview(image)
                            except (OSError, ValueError):
                                continue
                            candidates.append((index, image))
                            break
                if candidates:
                    return choose_photo(session, candidates), caption, title, media_name
            urls = image_urls(item)
            urls.extend(url for slide in media for url in (
                slide.thumbnails if slide.kind == "video" else slide.urls))
            for photo in dict.fromkeys(urls):
                image = fetch_file(session, photo, 10_000_000, url)
                if image and image[1].startswith("image/"):
                    return image, caption, title, media_name
            return None, caption, title, media_name
    except (ValueError, requests.RequestException, TypeError):
        pass
    return None, caption, title, media_name


def saved_source_title(shortcode):
    try:
        history = json.loads(HISTORY.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return next((record["source_title"] for record in history.values()
                 if record.get("shortcode") == shortcode and record.get("source_title")), "")


MEDIA_NAMES = (
    "Detik.com", "Detikcom", "Detik News", "CNN Indonesia", "Kompas.com",
    "Kompas", "Tempo.co", "Antara News", "Liputan6.com", "Tribunnews.com",
)
TITLE_LABEL = re.compile(r"^(?:judul|headline)\s*:\s*", re.IGNORECASE)
CAPTION_METADATA = re.compile(
    r"^\s*(?:🕒\s*)?(?:sumber|source|via|credit|kredit|foto|jam posting|diposting)\s*:",
    re.IGNORECASE,
)


def legacy_telegram_caption(caption):
    """The old forwarder used this exact footer for verbatim Instagram captions."""
    lines = [line.strip() for line in caption.splitlines() if line.strip()]
    if (len(lines) >= 3 and lines[-1] == "#DHM #departemenHiburanMalam"
            and lines[-2].startswith("🕒 Diposting:")
            and not any(line.startswith("🕒 Jam Posting:") for line in lines)):
        return "\n".join(lines[:-2])
    return ""


def select_headline(source_title, source_caption, media_name, shortcode, telegram_caption=""):
    """Use the current source first, and the previously recorded source title as fallback."""
    publishers = {*MEDIA_NAMES}
    publishers.update(name.strip() for name in (media_name, media_name.lstrip("@")) if name.strip())
    names = "|".join(re.escape(name) for name in sorted(publishers))
    publisher_suffix = re.compile(rf"(?:\s+[-–—]\s+|\s*\|\s*)(?:{names})\s*$", re.IGNORECASE)

    def normalized(line):
        line = TITLE_LABEL.sub("", line.strip())
        return publisher_suffix.sub("", line).strip()

    def title_line(caption):
        caption_lines = []
        for line in caption.splitlines():
            if CAPTION_METADATA.match(line):
                continue
            text = re.sub(r"(^|\s)(?:https?://\S+|[#＃@][\w.]+)", r"\1", line).strip()
            if any(letter.isalpha() for letter in normalized(text)):
                caption_lines.append(text)
        marked_title = next((line for line in caption_lines if TITLE_LABEL.match(line)), "")
        return marked_title or (caption_lines[0] if caption_lines else "")
    for origin, candidate in (
        ("judul sumber", source_title),
        ("baris caption asli", title_line(source_caption)),
        ("judul asli dari riwayat", saved_source_title(shortcode)),
        ("caption Telegram format asli", title_line(legacy_telegram_caption(telegram_caption))),
    ):
        title = normalized(candidate)
        if any(letter.isalpha() for letter in title):
            print(f"Headline DHM [{shortcode}]: {origin}", flush=True)
            return title.upper()
    raise ValueError(f"Judul atau caption asli tidak tersedia untuk {shortcode}.")


def canva_overlay():
    from PIL import Image

    asset = ROOT / OVERLAY_NAME
    if not asset.is_file():
        raise ValueError(f"{OVERLAY_NAME} belum tersedia di root repo")
    data = asset.read_bytes()
    if hashlib.sha256(data).hexdigest() != CANVA_SAMPLE:
        return data
    # This export includes a baked demonstration headline. Only normalize that known
    # export, using the exact same-row gradient from its unprinted margin.
    with Image.open(io.BytesIO(data)) as source:
        overlay = source.convert("RGBA")
    for y in range(1025, 1350):
        overlay.paste(overlay.getpixel((0, y)), (0, y, 1080, y + 1))
    output = io.BytesIO()
    overlay.save(output, format="PNG")
    print("Overlay Canva: headline contoh disembunyikan; logo, badge, dan alfa sumber dipertahankan.")
    return output.getvalue()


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
    overlay_url = "data:image/png;base64," + base64.b64encode(canva_overlay()).decode()
    page_html = page_html.replace(f'src="{OVERLAY_NAME}"', f'src="{overlay_url}"')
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
            const maxBottom = 1415;
            const size = parseFloat(style.fontSize);
            if (title.getBoundingClientRect().bottom > maxBottom) {
                let low = 1;
                let high = Math.floor(size);
                while (low < high) {
                    const middle = Math.ceil((low + high) / 2);
                    title.style.fontSize = middle + 'px';
                    if (title.getBoundingClientRect().bottom <= maxBottom) low = middle;
                    else high = middle - 1;
                }
                title.style.fontSize = low + 'px';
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
        image, source_caption, source_title, media_name = instagram_source(session, shortcode, kind)
        title = select_headline(
            source_title, source_caption, media_name, shortcode, os.getenv("DHM_CAPTION", "")
        )
        if not image:
            image = telegram_image(session, token, os.environ.get("DHM_FILE_ID", ""))
        output = Path("dhm-card.png")
        cleaned = clean_background(session, image, Path("cleaned_bg.png"))
        render(cleaned, title, output)
        result = telegram(session, token, target, "sendPhoto",
                          {"reply_parameters": json.dumps({"message_id": int(anchor)})},
                          {"photo": (output.name, output, "image/png")})
        print(f"Kartu DHM terkirim sebagai balasan ke pesan {anchor}. ID hasil: {result[0]}")


if __name__ == "__main__":
    try:
        main()
    except (requests.RequestException, ValueError) as error:
        raise SystemExit(str(error) if isinstance(error, ValueError) else "Permintaan jaringan gagal") from None
