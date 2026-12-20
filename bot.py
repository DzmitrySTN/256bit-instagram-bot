#!/usr/bin/env python3
"""256bit.by: автопубликации в Instagram.
v1: Stories каждый день + фото/карусели по плану. Reels пока пропускаются.

Режимы:
  python bot.py generate   - Claude пишет тексты, Pillow рисует картинки в public/
  python bot.py publish    - публикует то, что описано в public/manifest.json
"""
import os, sys, io, re, json, time, datetime, textwrap, html as htmllib, requests
from urllib.parse import urljoin
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

GRAPH = "https://graph.facebook.com/v27.0"
IG_ID = os.environ.get("IG_USER_ID", "")
IG_TOKEN = os.environ.get("IG_TOKEN", "")
BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")  # где лежит папка public/
OUT = "public"
MODEL = "claude-haiku-5-5"
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# 0 = понедельник. (тип, тема)
PLAN = {
    0: {"main": ("reels", "Сборка ПК: из чего состоит и на что смотреть"), "extra": ("story", "Цена недели: сборка ПК")},
    1: {"main": ("carousel", "Как выбрать процессор"), "extra": ("poll", "Какой процессор вы выбираете: Intel или AMD?")},
    2: {"main": ("reels", "Сборка игрового ПК"), "extra": ("story", "Игровой ПК: на чём нельзя экономить")},
    3: {"main": ("photo", "SSD и скорость: чем отличается SATA от NVMe"), "extra": ("question", "Вопрос аудитории про накопители")},
    4: {"main": ("reels", "Товар недели"), "extra": ("story", "Специальное предложение недели")},
    5: {"main": ("reels", "Сравнение комплектующих"), "extra": ("story", "Что сравнить в следующий раз?")},
    6: {"main": ("photo", "Полезная подборка товаров"), "extra": ("poll", "Итоги недели и опрос")},
}

SYSTEM = (
    "Ты SMM-редактор магазина компьютерной техники 256bit.by. Пиши по-русски, коротко, "
    "дружелюбно и по делу. НЕ придумывай цены, скидки, наличие и точные характеристики "
    "конкретных товаров: только общие проверенные советы. Ответ верни ТОЛЬКО в виде JSON."
)


def ask_claude(topic, kind):
    import anthropic
    client = anthropic.Anthropic()  # ключ из ANTHROPIC_API_KEY
    schema = {
        "story": '{"title": "до 6 слов", "points": ["до 3 коротких пунктов"], "caption": ""}',
        "poll": '{"title": "вопрос до 10 слов", "points": ["вариант 1", "вариант 2"], "caption": ""}',
        "question": '{"title": "вопрос до 10 слов", "points": [], "caption": ""}',
        "photo": '{"title": "до 6 слов", "points": ["3-4 коротких пункта"], "caption": "подпись 300-500 знаков с 5 хэштегами"}',
        "carousel": '{"title": "заголовок обложки", "slides": [{"title": "...", "text": "до 20 слов"}], "caption": "подпись с 5 хэштегами"}  (5 слайдов)',
    }[kind]
    msg = client.messages.create(
        model=MODEL, max_tokens=3000, system=SYSTEM,
        messages=[{"role": "user", "content": f"Тема: {topic}\nФормат JSON: {schema}"}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")   # пропускаем блоки размышлений
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default(size)


ORANGE = (253, 156, 18)      # фирменный цвет сайта #fd9c12
DARK = (27, 27, 31)
TEXT = (58, 58, 64)
PHONE = "+375 29 26-777-26"
LOGO_URL = "https://256bit.by/upload/CMax/b58/ygekkrdkoqwz1c3tz7bgquiypvcz030j.png"


def get_logo(max_h=110):
    """Скачивает логотип с сайта. Если не вышло, вернёт None (будет текст)."""
    try:
        import io
        r = requests.get(LOGO_URL, timeout=20)
        r.raise_for_status()
        logo = Image.open(io.BytesIO(r.content)).convert("RGBA")
        k = max_h / logo.height
        return logo.resize((int(logo.width * k), max_h))
    except Exception as e:
        print("Логотип не загрузился, использую текст:", e)
        return None


def wrap_px(d, text, fnt, max_w):
    """Перенос строк по ширине в пикселях, а не по числу символов."""
    rows, cur = [], ""
    for word in text.split():
        test = (cur + " " + word).strip()
        if d.textlength(test, font=fnt) <= max_w:
            cur = test
        else:
            if cur:
                rows.append(cur)
            cur = word
    if cur:
        rows.append(cur)
    return rows


def render(path, title, lines, size, footer="256bit.by"):
    w, h = size
    story = h > 1500
    top = 250 if story else 90          # зоны, закрытые интерфейсом сторис
    bottom_margin = 260 if story else 0
    margin = 80
    max_w = w - 2 * margin

    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    for y in range(h):                   # мягкий светло-оранжевый градиент
        k = y / h
        d.line([(0, y), (w, y)], fill=(255, int(255 - 22 * k), int(255 - 70 * k)))
    d.ellipse([w - 330, -230, w + 230, 330], fill=(255, 226, 170))   # декор

    # логотип (или текст, если не загрузился)
    logo = get_logo()
    y = top
    if logo is not None:
        lum = sum(logo.convert("L").getdata()) / (logo.width * logo.height)
        pad = 18
        plate = (30, 30, 36) if lum > 170 else (255, 255, 255)
        d.rounded_rectangle([margin - pad, y - pad, margin + logo.width + pad, y + logo.height + pad],
                            radius=22, fill=plate)
        img.paste(logo, (margin, y), logo)
        y += logo.height + 70
    else:
        d.text((margin, y), "256bit.by", font=font(72), fill=ORANGE)
        y += 150

    # заголовок
    if not lines:
        y = max(y, int(h * 0.33))
    f_title = font(78)
    for row in wrap_px(d, title, f_title, max_w):
        d.text((margin, y), row, font=f_title, fill=DARK)
        y += 98
    d.rounded_rectangle([margin, y + 10, margin + 170, y + 22], radius=6, fill=ORANGE)
    y += 70

    # пункты
    f_txt = font(46)
    for line in lines:
        rows = wrap_px(d, line, f_txt, max_w - 60)
        d.ellipse([margin, y + 14, margin + 24, y + 38], fill=ORANGE)
        for row in rows:
            d.text((margin + 55, y), row, font=f_txt, fill=TEXT)
            y += 66
        y += 30

    # оранжевая плашка внизу
    band_top = h - bottom_margin - 150
    d.rectangle([0, band_top, w, h], fill=ORANGE)
    d.text((margin, band_top + 38), footer, font=font(60), fill="white")
    pw = d.textlength(PHONE, font=font(40))
    d.text((w - margin - pw, band_top + 52), PHONE, font=font(40), fill="white")
    img.save(path, "JPEG", quality=92)



# ---------- Сторис со сборкой с сайта (по одной ссылке на день недели) ----------
BUILDS = {
    0: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_amd_ryzen_5_5600x_16gb_ssd_480gb_rtx_5060_aktsiya/",
    1: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_intel_core_i5_12400f_16gb_ssd_480gb_rtx_3050/",
    2: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_amd_ryzen_5_7500f_16gb_ddr5_ssd_480gb_rtx_5060/",
    3: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_intel_core_i5_12400f_16gb_ssd_480gb_rtx_5060_aktsiya/",
    4: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_intel_core_i5_13400f_16gb_ssd_480gb_rtx_5070/",
    5: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_amd_ryzen_5_7500f_326gb_ddr5_ssd_480gb_rtx_5070/",
    6: "https://256bit.by/catalog/kompyutery/igrovye_kompyutery/kompyuter_256bit_amd_ryzen_5_5500_16gb_ssd_480gb_rtx_5050/",
}
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _meta(page, key):
    k = re.escape(key)
    for pat in (r'<meta[^>]+(?:property|name|itemprop)=["\']%s["\'][^>]*content=["\']([^"\']*)["\']' % k,
                r'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name|itemprop)=["\']%s["\']' % k):
        m = re.search(pat, page, re.I)
        if m:
            return htmllib.unescape(m.group(1)).strip()
    return None


def _pretty_cpu(s):
    out = []
    for t in s.split():
        tl = t.lower()
        if tl == "amd":
            out.append("AMD")
        elif tl in ("ryzen", "intel", "core"):
            out.append(tl.capitalize())
        elif re.match(r"i\d", tl):
            out.append("i" + tl[1:].upper())
        else:
            out.append(t.upper())
    return " ".join(out)


def parse_specs(text):
    """Достаёт ключевые комплектующие из названия. Ничего не выдумывает: нет в тексте, значит нет строки."""
    text = text.replace("_", " ").replace("/", " ")
    text = re.sub(r"\b326\s*GB", "32GB", text, flags=re.I)   # опечатка на сайте
    spec = {}
    m = re.search(r"(AMD\s+Ryzen\s+\d\s+\w+|Intel\s+Core\s+i\d[-\s]?\w+)", text, re.I)
    if m:
        spec["Процессор"] = _pretty_cpu(m.group(1))
    for m in re.finditer(r"(\d{1,3})\s*GB(?:\s*(DDR\d))?", text, re.I):
        if text[max(0, m.start() - 4):m.start()].upper().startswith("SSD"):
            continue
        if int(m.group(1)) not in (4, 8, 12, 16, 24, 32, 48, 64, 96, 128):
            continue                      # похоже на опечатку, не показываем
        ddr = m.group(2) or (re.search(r"DDR\d", text, re.I) or [None])[0]
        spec["Память"] = f"{m.group(1)} ГБ" + (f" {ddr.upper()}" if ddr else "")
        break
    m = re.search(r"SSD\s*(\d+)\s*(GB|TB)", text, re.I)
    if m:
        spec["SSD"] = f"{m.group(1)} " + ("ГБ" if m.group(2).upper() == "GB" else "ТБ")
    m = re.search(r"\b(RTX|GTX|RX|Arc)\s*(\d{3,4})((?:\s*(?:Ti|Super|XT))*)", text, re.I)
    if m:
        fam = m.group(1).upper() if m.group(1).lower() != "arc" else "Arc"
        brand = {"RTX": "NVIDIA GeForce", "GTX": "NVIDIA GeForce", "RX": "AMD Radeon", "Arc": "Intel"}[fam]
        tail = " ".join(w.capitalize() if w.lower() != "xt" else "XT" for w in m.group(3).split())
        spec["Видеокарта"] = f"{brand} {fam} {m.group(2)}" + (f" {tail}" if tail else "")
    return spec


def fetch_build(url):
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    page = r.text
    name = price = image = currency = None
    for block in re.findall(r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for node in _walk(data):
            t = node.get("@type")
            if "Product" in (t if isinstance(t, list) else [t]):
                name = name or node.get("name")
                img = node.get("image")
                img = img[0] if isinstance(img, list) and img else img
                image = image or (img.get("url") if isinstance(img, dict) else img)
                offers = node.get("offers")
                offers = offers[0] if isinstance(offers, list) and offers else offers
                if isinstance(offers, dict):
                    price = price or offers.get("price") or offers.get("lowPrice")
                    currency = currency or offers.get("priceCurrency")
    if not name:
        m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S | re.I)
        name = htmllib.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else _meta(page, "og:title")
    price = price or _meta(page, "price") or _meta(page, "product:price:amount") or _meta(page, "og:price:amount")
    image = image or _meta(page, "og:image")
    try:
        price = float(str(price).replace(" ", "").replace("\xa0", "").replace(",", "."))
    except (TypeError, ValueError):
        price = None
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    specs = parse_specs(name or "")
    for k, v in parse_specs(slug).items():     # чего нет в названии, берём из адреса страницы
        specs.setdefault(k, v)
    photo = None
    cands = [image] if image else []
    for u in re.findall(r"[\"'(]([^\"'()\s]*/upload/[^\"'()\s]+\.(?:jpe?g|png|webp))", page, re.I):
        if "iblock" in u and u not in cands:
            cands.append(u)
    best = 0
    for u in cands[:12]:
        try:
            pr = requests.get(urljoin(url, u), headers=UA, timeout=30)
            pr.raise_for_status()
            im = Image.open(io.BytesIO(pr.content))
            im.load()
        except Exception as e:
            print("Фото пропущено:", u, e)
            continue
        if im.width * im.height > best:
            best, photo = im.width * im.height, im
        if best >= 800 * 800:
            break
    if photo is not None:
        print("Выбрано фото", photo.size)
    info = {"name": name, "price": price, "currency": currency, "specs": specs, "photo": photo}
    print("Сборка:", {k: v for k, v in info.items() if k != "photo"}, "| фото:", photo is not None)
    return info


def photo_card(ph, w, h, radius=36):
    """Карточка с фото: размытый фон из самого фото и чёткое фото по центру."""
    ph = ph.convert("RGBA")
    if ph.getchannel("A").getextrema()[0] < 250:          # прозрачный фон: кладём на белое
        ph = Image.alpha_composite(Image.new("RGBA", ph.size, (255, 255, 255, 255)), ph)
    ph = ph.convert("RGB")
    bg = ImageOps.fit(ph, (w, h), Image.LANCZOS).filter(ImageFilter.GaussianBlur(28))
    if sum(bg.convert("L").getdata()) / (w * h) < 128:
        bg = Image.blend(bg, Image.new("RGB", (w, h), (0, 0, 0)), 0.25)
    fg = ImageOps.contain(ph, (w - 40, h - 30), Image.LANCZOS)   # увеличивает маленькое фото
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    return bg, mask


def local_photo(day):
    """Своё фото из репозитория: photos/<день 0-6>.jpg, иначе photos/pc.jpg."""
    for p in (f"photos/{day}.jpg", "photos/pc.jpg"):
        if os.path.exists(p):
            return Image.open(p)
    return None


def render_build(path, b):
    w, h = 1080, 1920
    margin, top = 80, 250
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)
    for y in range(h):
        k = y / h
        d.line([(0, y), (w, y)], fill=(255, int(255 - 22 * k), int(255 - 70 * k)))
    d.ellipse([w - 330, -230, w + 230, 330], fill=(255, 226, 170))

    y = top
    logo = get_logo(80)
    if logo is not None:
        lum = sum(logo.convert("L").getdata()) / (logo.width * logo.height)
        plate = (30, 30, 36) if lum > 170 else (255, 255, 255)
        d.rounded_rectangle([margin - 16, y - 16, margin + logo.width + 16, y + logo.height + 16], radius=20, fill=plate)
        img.paste(logo, (margin, y), logo)
    else:
        d.text((margin, y), "256bit.by", font=font(64), fill=ORANGE)
    y += 110
    d.text((margin, y), "Игровой компьютер", font=font(62), fill=DARK)
    y += 85

    if b["photo"] is not None:                      # карточка с фото
        card_w, card_h = w - 2 * margin, 560
        card, mask = photo_card(b["photo"], card_w, card_h)
        img.paste(card, (margin, y), mask)
        y += card_h + 30

    f_l, f_v = font(28), font(40)
    if b["specs"]:
        for label, value in b["specs"].items():
            d.text((margin, y + 8), label.upper(), font=f_l, fill=ORANGE)
            d.text((margin + 270, y), value, font=f_v, fill=DARK)
            y += 62
    elif b["name"]:
        for row in wrap_px(d, b["name"], f_v, w - 2 * margin):
            d.text((margin, y), row, font=f_v, fill=DARK)
            y += 62
    y += 15

    if b["price"]:                                  # цена только если нашли на странице
        p = b["price"]
        txt = (f"{p:,.0f}" if p == int(p) else f"{p:,.2f}").replace(",", " ") + " руб."
        f_p = font(70)
        pw = d.textlength(txt, font=f_p)
        d.rounded_rectangle([margin, y, margin + pw + 80, y + 108], radius=30, fill=ORANGE)
        d.text((margin + 40, y + 16), txt, font=f_p, fill="white")
        d.text((margin, y + 124), "Актуальную цену смотрите на сайте", font=font(32), fill=TEXT)

    band_top = h - 260 - 150
    d.rectangle([0, band_top, w, h], fill=ORANGE)
    d.text((margin, band_top + 38), "256bit.by", font=font(60), fill="white")
    pw = d.textlength(PHONE, font=font(40))
    d.text((w - margin - pw, band_top + 52), PHONE, font=font(40), fill="white")
    img.save(path, "JPEG", quality=92)


def generate():
    os.makedirs(OUT, exist_ok=True)
    today = datetime.date.today()
    plan = PLAN[today.weekday()]
    tag = today.isoformat()
    items = []

    kind, topic = plan["main"]
    if kind == "reels":
        print("Reels пока не автоматизируются, пропускаю:", topic)
    else:
        c = ask_claude(topic, kind)
        size = (1080, 1350)
        files = []
        if kind == "carousel":
            render(f"{OUT}/{tag}-c0.jpg", c["title"], [], size)
            files.append(f"{tag}-c0.jpg")
            for i, s in enumerate(c["slides"][:9], 1):
                render(f"{OUT}/{tag}-c{i}.jpg", s["title"], [s["text"]], size)
                files.append(f"{tag}-c{i}.jpg")
        else:
            render(f"{OUT}/{tag}-p.jpg", c["title"], c.get("points", []), size)
            files.append(f"{tag}-p.jpg")
        items.append({"type": kind, "files": files, "caption": c.get("caption", "")})

    kind, topic = plan["extra"]
    c = ask_claude(topic, kind)
    pts = c.get("points", [])
    if kind in ("poll", "question"):  # стикеры опросов через API недоступны
        pts = pts + ["Ответьте нам в директ 👇"]
    render(f"{OUT}/{tag}-s.jpg", c["title"], pts, (1080, 1920))
    items.append({"type": "story", "files": [f"{tag}-s.jpg"], "caption": ""})

    url = BUILDS.get(today.weekday())      # дополнительная сторис со сборкой
    if url:
        try:
            b = fetch_build(url)
            lp = local_photo(today.weekday())
            if lp is not None:
                b["photo"] = lp                 # своё фото вместо маленьких с сайта
            render_build(f"{OUT}/{tag}-b.jpg", b)
            items.append({"type": "story", "files": [f"{tag}-b.jpg"], "caption": ""})
        except Exception as e:
            print("Сторис со сборкой пропущена:", e)

    with open(f"{OUT}/manifest.json", "w", encoding="utf-8") as f:
        json.dump({"date": tag, "items": items}, f, ensure_ascii=False, indent=2)
    print("Готово:", [i["files"] for i in items])


def api(method, path, **params):
    params["access_token"] = IG_TOKEN
    r = requests.request(method, f"{GRAPH}/{path}", data=params if method == "POST" else None,
                         params=params if method == "GET" else None, timeout=60)
    if not r.ok:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text}")
    return r.json()


def wait_ready(container_id):
    for _ in range(40):
        st = api("GET", container_id, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Контейнер {container_id}: {st}")
        time.sleep(5)
    raise TimeoutError("Instagram не обработал файл за 200 секунд")


def publish_container(container_id):
    wait_ready(container_id)
    return api("POST", f"{IG_ID}/media_publish", creation_id=container_id)


def publish():
    global IG_ID
    if not IG_ID:                       # номер аккаунта берём по токену
        acc = api("GET", "me/assigned_instagram_accounts")
        IG_ID = acc["data"][0]["id"]
        print("Instagram-аккаунт найден:", IG_ID)
    with open(f"{OUT}/manifest.json", encoding="utf-8") as f:
        m = json.load(f)
    if m["date"] != datetime.date.today().isoformat():
        sys.exit("manifest.json не за сегодня, ничего не публикую")
    url = lambda name: f"{BASE_URL}/{name}"
    for it in m["items"]:
        if it["type"] == "story":
            c = api("POST", f"{IG_ID}/media", image_url=url(it["files"][0]), media_type="STORIES")
        elif it["type"] == "photo":
            c = api("POST", f"{IG_ID}/media", image_url=url(it["files"][0]), caption=it["caption"])
        else:  # carousel
            kids = [api("POST", f"{IG_ID}/media", image_url=url(f), is_carousel_item="true")["id"] for f in it["files"]]
            for k in kids:
                wait_ready(k)
            c = api("POST", f"{IG_ID}/media", media_type="CAROUSEL", children=",".join(kids), caption=it["caption"])
        print(it["type"], "->", publish_container(c["id"]))


if __name__ == "__main__":
    {"generate": generate, "publish": publish}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: sys.exit(__doc__))()
