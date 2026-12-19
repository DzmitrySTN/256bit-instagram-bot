#!/usr/bin/env python3
"""256bit.by: автопубликации в Instagram.
v1: Stories каждый день + фото/карусели по плану. Reels пока пропускаются.

Режимы:
  python bot.py generate   - Claude пишет тексты, Pillow рисует картинки в public/
  python bot.py publish    - публикует то, что описано в public/manifest.json
"""
import os, sys, json, time, datetime, textwrap, requests
from PIL import Image, ImageDraw, ImageFont

GRAPH = "https://graph.facebook.com/v26.0"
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
        model=MODEL, max_tokens=1200, system=SYSTEM,
        messages=[{"role": "user", "content": f"Тема: {topic}\nФормат JSON: {schema}"}],
    )
    text = msg.content[0].text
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
