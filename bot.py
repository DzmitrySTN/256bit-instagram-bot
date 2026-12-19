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


def render(path, title, lines, size, footer="256bit.by"):
    w, h = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    for y in range(h):  # простой градиент
        k = y / h
        d.line([(0, y), (w, y)], fill=(int(15 + 25 * k), int(20 + 10 * k), int(45 + 60 * k)))
    y = int(h * 0.15)
    for row in textwrap.wrap(title, 18):
        d.text((80, y), row, font=font(84), fill="white")
        y += 105
    y += 50
    for line in lines:
        for i, row in enumerate(textwrap.wrap("• " + line if line else "", 30)):
            d.text((80, y), row if i == 0 else "  " + row.lstrip(), font=font(50), fill=(200, 215, 255))
            y += 68
        y += 22
    d.text((80, h - 160), footer, font=font(60), fill=(120, 200, 255))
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
