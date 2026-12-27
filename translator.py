"""Перевод английского текста поверх приложения Discord. Панель — значок возле часов."""
import ctypes, html, json, urllib.parse, urllib.request, os, re, sys, threading, time, queue
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
DATA = os.path.join(os.environ.get("APPDATA", "."), "ChatTranslator")  # сюда можно писать
os.makedirs(DATA, exist_ok=True)
if sys.stdout is None or sys.executable.lower().endswith("pythonw.exe"):  # без окна: пишем в журнал
    sys.stdout = sys.stderr = open(os.path.join(DATA, "log.txt"),
                                   "w", encoding="utf-8", buffering=1)

import cv2, mss, numpy as np, winocr
from tracker import Tracker, small
import capture, offline, wheel
from compose import Composer
from welcome import Welcome
from wordfreq import zipf_frequency
from PIL import Image
from PyQt6 import QtCore, QtGui, QtWidgets
from panel import CONFIG, Panel, tr

# Отступы от краёв окна, где НЕ переводить (пиксели при масштабе 100%)
LEFT, TOP, RIGHT, BOTTOM = 312, 56, 0, 68
UPSCALE = 2  # увеличение картинки для точного распознавания

u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
ONLY_RU = set("бгджзийлпфцчшщъыьэюяБГДЖЗИЙЛПФЦЧШЩЫЭЮЯ")


last_log = {}
STATUS = {"окно": "открой Discord", "строк": 0, "блоков": 0, "переведено": 0, "показано": 0, "мс_экран": 0, "мс_ocr": 0, "мс_пер": 0, "ошибка": "", "сервис": "-"}

def log_once(key, value):
    """Пишет в log.txt только когда значение меняется."""
    if key not in last_log:
        last_log[key] = value
        print(f"{key}: {value}", flush=True)

last_hwnd = None
ENABLED = [True]
SHARE = [False]  # перевод виден на демке

def discord_window():
    """Окно Discord, если оно сейчас активно: (x, y, w, h, масштаб)."""
    global last_hwnd
    hwnd = u32.GetForegroundWindow()
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    ours = pid.value == os.getpid()
    if ours and last_hwnd:
        hwnd = last_hwnd
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = k32.OpenProcess(0x1000, False, pid.value)
    if not proc:
        return None
    buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
    k32.QueryFullProcessImageNameW(proc, 0, buf, ctypes.byref(size))
    k32.CloseHandle(proc)
    if not os.path.basename(buf.value).lower().startswith("discord"):
        return None
    title = ctypes.create_unicode_buffer(300)
    u32.GetWindowTextW(hwnd, title, 300)
    STATUS["окно"] = "найдено"
    log_once("окно Discord", "найдено")
    if re.search(r"\b(Friends|Друзья)\b", title.value):
        return None
    # закрыт в трей или свёрнут: не рисуем
    if not u32.IsWindowVisible(hwnd) or u32.IsIconic(hwnd):
        return None
    r, p = wintypes.RECT(), wintypes.POINT(0, 0)
    u32.GetClientRect(hwnd, ctypes.byref(r))
    u32.ClientToScreen(hwnd, ctypes.byref(p))
    if ours:  # открыта наша панель: Discord под ней не должен быть закрыт другим окном
        middle = wintypes.POINT(p.x + r.right // 2, p.y + r.bottom // 2)
        if u32.GetAncestor(u32.WindowFromPoint(middle), 2) != hwnd:
            return None
    last_hwnd = hwnd
    scale = (u32.GetDpiForWindow(hwnd) or 96) / 96
    return p.x, p.y, r.right, r.bottom, scale


# ---------- перевод (в отдельном потоке, с памятью) ----------
cache, todo, pending = {}, queue.Queue(), set()

# готовые переводы сленга: мгновенно и правильно
PHRASES = {"hi": "Привет", "hello": "Привет", "ok": "Ок", "okay": "Окей", "yes": "Да", "no": "Нет",
           "thanks": "Спасибо", "thanks bud": "Спасибо, бро", "ty": "Спасибо", "lol": "лол",
           "fdym ok": "В смысле «ок»?!", "merry christmas": "С Рождеством"}
SLANG = {"wtf": "what the hell", "omg": "oh my god", "tbh": "to be honest", "imo": "in my opinion",
         "nvm": "never mind", "btw": "by the way", "gg": "good game", "afk": "away from keyboard",
         "lmao": "haha", "bro": "bro", "yall": "you all", "gonna": "going to", "wanna": "want to",
         "gotta": "have to", "ikr": "I know, right", "smth": "something", "cuz": "because",
         "fr": "for real", "asap": "as soon as possible", "dm": "private message",
         "aa": "admin abuse", "fdym": "what do you mean", "wdym": "what do you mean", "idk": "I don't know",
         "brb": "be right back", "rn": "right now", "pls": "please", "plz": "please", "u": "you",
         "ur": "your", "bud": "buddy", "tmr": "tomorrow", "ngl": "not gonna lie", "keydrops": "key giveaways"}

def expand(text):
    if CONFIG["source"] != "en":
        return text
    return re.sub(r"[A-Za-z]+", lambda m: SLANG.get(m[0].lower(), m[0]), text)

def fetch(url, **params):
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.load(r)

def google(text):
    data = fetch("https://translate.googleapis.com/translate_a/single",
                 client="gtx", sl=CONFIG["source"], tl=CONFIG["target"], dt="t", q=text)
    return "".join(part[0] for part in data[0] if part[0])

def google2(text):
    first = fetch("https://clients5.google.com/translate_a/t",
                  client="dict-chrome-ex", sl=CONFIG["source"], tl=CONFIG["target"], q=text)[0]
    return first[0] if isinstance(first, list) else first

def mymemory(text):
    data = fetch("https://api.mymemory.translated.net/get", q=text, langpair=CONFIG["source"] + "|" + CONFIG["target"])
    if int(data["responseStatus"]) != 200:
        raise RuntimeError("лимит MyMemory")
    return html.unescape(data["responseData"]["translatedText"])

SERVICES = [("Google", google), ("Google 2", google2), ("MyMemory", mymemory)]
blocked = {}

def translate_any(text):
    """Пробует сервисы по очереди; отказавший отдыхает."""
    error = "все сервисы на паузе"
    for name, service in SERVICES:
        if time.time() < blocked.get(name, 0):
            continue
        try:
            result = service(text)
            STATUS["сервис"], STATUS["ошибка"] = name, ""
            return result
        except Exception as e:
            code = getattr(e, "code", None)
            blocked[name] = time.time() + (120 if code == 429 else 20)
            error = f"{name}: {code or type(e).__name__}"
    raise RuntimeError(error)

KEEP = re.compile(r"(?:[$€£¥₽₸₴]\s?\d[\d,.]*[kKmM]?\b|\d[\d,.]*\s?[$€£¥₽₸₴%]|https?://\S+|\b[\w-]+\.(?:com|net|org|gg|io|me|ru)\b\S*|\b[A-Z]?[a-z]+[A-Z]\w*)")

def protect(text):
    kept = []
    def hide(m):
        kept.append(m[0])
        return "{%d}" % (89 + len(kept))
    return KEEP.sub(hide, text), kept

def restore(text, kept):
    for i, word in enumerate(kept):
        text = text.replace("{%d}" % (90 + i), word)
    return text

SLANG.update({
    "abt": "about", "af": "very", "atm": "at the moment", "bc": "because", "bet": "okay, deal",
    "bf": "boyfriend", "gf": "girlfriend", "bff": "best friend", "cap": "lie", "nocap": "no lie",
    "dc": "disconnect", "deadass": "seriously", "dw": "don't worry", "ez": "easy", "fyi": "for your information",
    "gj": "good job", "gl": "good luck", "hf": "have fun", "gn": "good night", "gm": "good morning",
    "hbu": "how about you", "hru": "how are you", "hmu": "contact me", "idc": "I don't care",
    "ily": "I love you", "irl": "in real life", "jk": "just kidding", "k": "okay", "kk": "okay",
    "lfg": "let's go", "lmk": "let me know", "mb": "my mistake", "msg": "message", "nah": "no",
    "np": "no problem", "ofc": "of course", "omw": "on my way", "op": "overpowered", "ppl": "people",
    "prolly": "probably", "rip": "rest in peace", "sry": "sorry", "stfu": "shut up", "sus": "suspicious",
    "tho": "though", "thx": "thanks", "tysm": "thank you so much", "tyt": "take your time",
    "w": "win", "wya": "where are you", "wyd": "what are you doing", "ya": "you", "yea": "yes",
    "yh": "yes", "yw": "you're welcome", "lemme": "let me", "gimme": "give me", "kinda": "kind of",
    "sorta": "sort of", "dunno": "don't know", "aint": "is not", "bruh": "bro", "vc": "voice chat",
})
PRIVATE_SPLIT = re.compile("(" + KEEP.pattern + r"|\{\d+\})")

def translate_private(texts):
    """Без интернета. Ссылки, суммы и эмодзи не переводим, а вставляем обратно."""
    parts = [PRIVATE_SPLIT.split(expand(t.replace("[", "").replace("]", ""))) for t in texts]
    todo_parts = [p for line in parts for i, p in enumerate(line)
                  if i % 2 == 0 and re.search(r"[^\W\d_]", p)]
    done = iter(offline.translate(todo_parts, CONFIG["source"], CONFIG["target"]) if todo_parts else [])
    return [" ".join(x for x in (next(done) if i % 2 == 0 and re.search(r"[^\W\d_]", p) else p.strip()
                                 for i, p in enumerate(line)) if x) for line in parts]

def guess_language(text):
    for code, chars in (("kk", "[әғқңөұүһі]"), ("ru", "[а-яё]"), ("zh-CN", "[\u4e00-\u9fff]"),
                        ("ko", "[\uac00-\ud7a3]"), ("ar", "[\u0600-\u06ff]")):
        if re.search(chars, text, re.I):
            return code
    words = re.findall(r"[^\W\d_]+", text.lower())
    return max(("en", "de", "fr"), key=lambda l: sum(zipf_frequency(w, l) for w in words))

def translate_typed(text):
    """Твой текст → язык из списка «#456»."""
    target, source = CONFIG["compose"], guess_language(text)
    if source == target:
        return text
    if CONFIG["offline"]:
        return "\n".join(offline.translate(text.split("\n"), source, target))
    for attempt in (
            lambda: "".join(p[0] for p in fetch("https://translate.googleapis.com/translate_a/single",
                            client="gtx", sl="auto", tl=target, dt="t", q=text)[0] if p[0]),
            lambda: fetch("https://clients5.google.com/translate_a/t", client="dict-chrome-ex",
                          sl="auto", tl=target, q=text)[0],
            lambda: fetch("https://api.mymemory.translated.net/get", q=text,
                          langpair=source + "|" + target)["responseData"]["translatedText"]):
        try:
            result = attempt()
            return result[0] if isinstance(result, list) else result
        except Exception as e:
            error = e
    raise RuntimeError("сервисы перевода не отвечают: " + type(error).__name__)

def translate_worker():
    while True:
        batch = [todo.get()]
        time.sleep(0.02)
        while not todo.empty() and sum(map(len, batch)) < 1500:
            batch.append(todo.get())
        try:
            start = time.perf_counter()
            target = CONFIG["target"]
            private = CONFIG["offline"]
            safe = [protect(t) for t in batch] if not private else [(t, []) for t in batch]
            if private:  # ничего не уходит в интернет, даже при ошибке
                lines = translate_private(batch)
                STATUS["сервис"], STATUS["ошибка"] = "Offline", ""
            else:
                lines = translate_any("\n".join(expand(t) for t, _ in safe)).split("\n")
                if len(lines) != len(batch):
                    lines = [translate_any(expand(t)) for t, _ in safe]
            STATUS["мс_пер"] = int((time.perf_counter() - start) * 1000)
            for text, line, (_, kept) in zip(batch, lines, safe):
                if target == CONFIG["target"]:  # язык не сменили, пока ждали
                    cache[text] = restore(line.strip(), kept) or text
                pending.discard(text)
                STATUS["переведено"] += 1
        except Exception as e:
            STATUS["ошибка"] = "перевод: " + str(e)[:80]
            log_once("ошибка перевода", STATUS["ошибка"])
            time.sleep(5)
            for text in batch:
                todo.put(text)

def request(text):
    if not ENABLED[0]:
        return  # перевод выключен: текст никуда не отправляем
    if CONFIG["source"] == CONFIG["target"]:
        return
    while len(cache) > 2000:
        cache.pop(next(iter(cache)), None)
    key = text.lower().strip(" .!")
    if key in PHRASES and (CONFIG["source"], CONFIG["target"]) == ("en", "ru"):
        cache[text] = PHRASES[key]
    elif text not in cache and text not in pending:
        pending.add(text)
        todo.put(text)


# ---------- распознавание ----------
def boxes(result, dx=0):
    for line in result["lines"]:
        words = []
        for w in line["words"]:
            b = w["bounding_rect"]
            words.append((w["text"], b["x"] / UPSCALE + dx, b["y"] / UPSCALE,
                          (b["x"] + b["width"]) / UPSCALE + dx, (b["y"] + b["height"]) / UPSCALE))
        yield words

def looks_english(word):
    w = word.strip(".,!?:;\"'()[]…-")
    return bool(re.fullmatch(r"[A-Za-z][a-z'’]*|[A-Z'’]+", w)) and bool(re.search("[aeiouyAEIOUY]", w))

def is_russian(word, ru_words):
    text, x1, y1, x2, y2 = word
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    for t, a, b, c, d in ru_words:
        if a <= cx <= c and b <= cy <= d:
            return any(ch in ONLY_RU for ch in t) and not looks_english(text)
    return False

HEADER = re.compile(r"(Вчера|Сегодня|Yesterday|Today|БОТ|BOT|APP)\b.*\d{1,2}[:.]\d\d"
                    r"|\d{1,2}[./]\d{1,2}[./]\d{2,4}|^\W*\d{1,2}:\d\d\W*$", re.I)
pool = ThreadPoolExecutor(2)
LIMIT = 10000

def colored(arr, w):
    """Цветной текст — это ник, упоминание или ссылка."""
    _, x1, y1, x2, y2 = w
    a = arr[int(y1):int(y2) + 1, int(x1):int(x2) + 1].reshape(-1, 3).astype(int)
    if not len(a):
        return False
    back = np.median(a, axis=0)
    if back[2] - back[0] > 22:
        return True
    dist = np.abs(a - back).sum(axis=1)
    fg = np.median(a[dist >= np.percentile(dist, 90)], axis=0)
    return fg.max() - fg.min() > 70

def chat_columns(arr):
    """Границы переписки: самая широкая полоса между вертикальными краями панелей."""
    g = arr.astype(int).sum(axis=2)
    edges = np.where((np.abs(np.diff(g, axis=1)) > 6).mean(axis=0) > 0.97)[0]
    xs = [0, *edges.tolist(), arr.shape[1]]
    return max(zip(xs, xs[1:]), key=lambda p: p[1] - p[0])

# названия игр и сервисов, которые не переводим
NAMES = set("fortnite rage multiplayer playstation xbox steam spotify nitro orbs checkpoint discord "
            "roblox minecraft rust gta valorant youtube tiktok twitch".split())

def only_names(text):
    words = re.findall(r"[A-Za-z]+", text.lower())
    return all(w in NAMES for w in words)

def bare(word):
    return word.strip(".,!?:;\"'()[]{}…-*•#").lower().replace("’", "'")

def known_en(word):
    w = bare(word)
    return w in SLANG or (w.isascii() and any(c.isalpha() for c in w) and zipf_frequency(w, "en") > 2.2)

def russian_at(word, ru_words):
    """Это место на самом деле написано по-русски?"""
    text, x1, y1, x2, y2 = word
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    for t, a, b, c, d in ru_words:
        if a <= cx <= c and b <= cy <= d:
            w = bare(t)
            return (any("а" <= ch <= "я" or ch == "ё" for ch in w)
                    and zipf_frequency(w, "ru") > 2.0 and not known_en(text))
    return False

DATE = re.compile(r"^\W*\d{1,2}\s+\S+\s+20\d\d(\s*\S{1,3})?\W*$")

def fix_zero(text):
    """OCR путает 0 и О: решаем по соседям."""
    text = re.sub(r"(?<![A-Za-z])(?=[Oo]*\d)[\dOo.,:]+(?![A-Za-z])",
                  lambda m: m[0].replace("O", "0").replace("o", "0"), text)
    text = re.sub(r"\b[Oo](?=\s*[/|]\s*\d)|(?<=\d[/|] )[Oo]\b|(?<=\d[/|])[Oo]\b", "0", text)
    return re.sub(r"(?<=[A-Za-z])0(?=[a-z])", "o", text)

def on_picture(arr, s):
    """Текст на картинке: вокруг него пёстрый фон, а не ровный цвет."""
    H, W = arr.shape[:2]
    x1, x2 = max(int(s["x1"]) - 8, 0), min(int(s["x2"]) + 8, W)
    y1, y2 = max(int(s["y1"]) - 4, 0), min(int(s["y2"]) + 4, H)
    a = arr[y1:y2, x1:x2].astype(int)
    ring = np.concatenate([a[:2].reshape(-1, 3), a[-2:].reshape(-1, 3),
                           a[:, :3].reshape(-1, 3), a[:, -3:].reshape(-1, 3)])
    near = np.abs(ring - np.median(ring, axis=0)).sum(axis=1) < 24
    rest = ring[~near]
    if len(rest):
        second = np.abs(ring - np.median(rest, axis=0)).sum(axis=1) < 24
        near = near | second
    return near.mean() < 0.85

def ink(arr, x1, y1, x2, y2):
    a = arr[max(int(y1), 0):int(y2) + 1, max(int(x1), 0):max(int(x2), 0)].astype(int)
    if a.size == 0:
        return np.zeros((0, 0), bool)
    return np.abs(a - np.median(a.reshape(-1, 3), axis=0)).sum(axis=2) > 90

def thickness(arr, w):
    """Толщина штриха относительно высоты слова: у жирного она больше."""
    m = ink(arr, w[1], w[2], w[3], w[4])
    starts = (np.diff(np.pad(m.astype(int), ((0, 0), (1, 0))), axis=1) == 1).sum()
    return m.sum() / max(starts, 1) / max(w[4] - w[2], 1)

def emoji_at(arr, x1, x2, y1, y2, h):
    """Картинка эмодзи в промежутке между словами: (вырезка, правый край) или None."""
    x1, x2 = int(x1) + 2, min(int(x2), arr.shape[1])
    top, bottom = max(int((y1 + y2) / 2 - h * .8), 0), int((y1 + y2) / 2 + h * .8)
    if x2 - x1 < h * .8:
        return None
    m = ink(arr, x1, top, x2, bottom)
    cols = np.where(m.any(axis=0))[0]
    rows = np.where(m.any(axis=1))[0]
    if len(cols) < h * .7 or m[rows][:, cols].mean() < .35:
        return None
    crop = arr[top + rows[0]:top + rows[-1] + 1, x1 + cols[0]:x1 + cols[-1] + 1].copy()
    mid = np.median(crop.reshape(-1, 3), axis=0)
    if cols[-1] - cols[0] > h * 1.9 or cols[-1] >= x2 - x1 - 1 or mid[2] - mid[0] > 24:
        return None  # широкое, обрезанное или синяя плашка: это упоминание или ссылка
    colorful = (np.ptp(crop.astype(int), axis=2) > 60).mean() > .15
    if not colorful and len(rows) < h * .95:
        return None
    return crop, x1 + cols[-1] + 1

def english_blocks(img):
    arr = np.asarray(img)
    left, right = chat_columns(arr)
    global UPSCALE, LIMIT
    column = img.crop((left, 0, right, img.height))
    for attempt in (1, 2):
        UPSCALE = min(2.0, LIMIT / max(column.size))
        big = column.resize((int(column.width * UPSCALE), int(column.height * UPSCALE)), Image.LANCZOS)
        try:
            jobs = [pool.submit(winocr.recognize_pil_sync, big, lang) for lang in ("en", "ru")]
            en, ru = (j.result() for j in jobs)
            break
        except Exception:
            if attempt == 2:
                raise
            LIMIT = 2500  # эта Windows не берёт большие картинки
    ru_lines = list(boxes(ru, left))
    STATUS["строк"] = len(en["lines"])
    ru_words = [w for line in ru_lines for w in line]
    headers = []  # высоты строк «ник + время»
    for line in ru_lines + list(boxes(en, left)):
        if line and (HEADER.search(" ".join(w[0] for w in line)) or DATE.search(" ".join(w[0] for w in line))):
            headers.append(float(np.median([(w[2] + w[4]) / 2 for w in line])))
    segments, ru_rows = [], []
    widths = [thickness(arr, w) for l in boxes(en, left) for w in l if len(w[0]) > 2]
    normal = float(np.median(widths)) if widths else 1
    for line in boxes(en, left):
        if not line:
            continue
        line = [w for w in line if left <= w[1] and w[3] <= right]
        if not line:
            continue
        cy = float(np.median([(w[2] + w[4]) / 2 for w in line]))
        h_line = float(np.median([w[4] - w[2] for w in line]))
        if any(abs(cy - y) < h_line * .8 for y in headers):
            continue
        while line and not any(c.isalnum() for c in line[0][0]):
            line = line[1:]  # маркеры списка не трогаем
        foreign = [w for w in line if russian_at(w, ru_words)]
        english = [w for w in line if known_en(w[0])]
        big_title = line and max(w[4] - w[2] for w in line) > 26
        if len(foreign) > len(english):  # русская строка: не трогаем целиком
            ru_rows.append(cy)
            continue
        if big_title and any(0 < cy - y < h_line * 2.2 for y in ru_rows):
            continue  # перенос русского заголовка («Добро пожаловать…»)
        part, whole = [], True
        for w in line + [None]:
            if (w and not russian_at(w, ru_words) and not colored(arr, w)
                    and not re.match(r"(https?://|@|#|www\.)", w[0])
                    and not re.search(r"_|[A-Za-z]{3,}\d{2,}", w[0])):
                part.append(w)
                continue
            if w:
                whole = False
            text = " ".join(p[0] for p in part)
            letters = [p[0] for p in part if any(c.isalpha() for c in p[0])]
            if (letters and len(re.findall("[A-Za-z]", text)) >= 2 and not only_names(text)
                    and sum(map(known_en, letters)) * 2 >= len(letters)):
                h = float(np.median([p[4] - p[2] for p in part]))
                y1, y2 = min(p[2] for p in part), max(p[4] for p in part)
                x2 = max(p[3] for p in part)
                out, emojis, strong = [], [], False
                for i, p in enumerate(part):
                    bold = len(p[0]) > 1 and thickness(arr, p) > normal * 1.35
                    token = p[0]
                    if bold and not strong:
                        token = "[" + token
                    strong = bold
                    nxt = part[i + 1] if i + 1 < len(part) else None
                    if strong and not (nxt and thickness(arr, nxt) > normal * 1.35 and len(nxt[0]) > 1):
                        token, strong = token + "]", False
                    out.append(token)
                    found = emoji_at(arr, p[3], nxt[1] if nxt else p[3] + h * 1.9, y1, y2, h)
                    if found:
                        out.append("§")
                        emojis.append(found[0])
                        x2 = max(x2, found[1])
                segments.append(dict(
                    text=fix_zero(" ".join(out)), emojis=emojis, first=part[0][3] - part[0][1], whole=whole and not w,
                    x1=min(p[1] for p in part), y1=y1, x2=x2, y2=y2, h=h))
            part = []
    segments = [s for s in segments if not on_picture(arr, s)]
    # соединяем строки одного абзаца, чтобы перевод был связным
    blocks = []
    for s in sorted(segments, key=lambda s: (s["y1"], s["x1"])):
        for b in blocks:
            if (s["whole"] and b["whole"] and (b["last"] > (right - left) * .6 or (s["text"][:1].islower() and b["last"] + left + s["first"] + b["h"] * 4
                         > max(o["x2"] for o in segments if abs(o["x1"] - b["x1"]) < b["h"]))) and abs(s["x1"] - b["x1"]) < b["h"]
                    and -3 < s["y1"] - b["y2"] < b["h"] * .8
                    and abs(s["h"] - b["h"]) < b["h"] * .3):
                b["text"] += " " + s["text"]
                b["emojis"] = b["emojis"] + s["emojis"]
                b["x2"], b["y2"] = max(b["x2"], s["x2"]), s["y2"]
                b["lines"] += 1
                b["last"] = s["x2"] - left
                break
        else:
            blocks.append(dict(s, lines=1, last=s["x2"] - left))
    for b in blocks:  # номера эмодзи, чтобы переводчик их не потерял
        for i in range(len(b["emojis"])):
            b["text"] = b["text"].replace("§", "{%d}" % i, 1)
    return blocks


# ---------- цвета и свободное место ----------
def protected(arr, b):
    """Яркие цветные пятна (ссылки, упоминания) рядом с блоком: [(x1, y1, x2, y2)]."""
    H, W = arr.shape[:2]
    x1, y1 = max(b["rect"][0], 0), max(b["rect"][1], 0)
    a = arr[y1:min(y1 + b["maxh"] + 4, H), x1:min(x1 + b["maxw"] + 4, W)].astype(int)
    if a.size == 0:
        return []
    diff = np.abs(a - np.array(b["bg"])).sum(axis=2)
    mask = ((np.ptp(a, axis=2) > 45) & (diff > 40)) | ((a[:, :, 2] - a[:, :, 0] > 24) & (diff > 30))
    mask = cv2.dilate(mask.astype(np.uint8), np.ones((3, 9), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    return [(int(x), int(y), int(x + w), int(y + h)) for x, y, w, h, area in stats[1:n]
            if w > 14 and h > 7]

def fit_around(arr, b):
    x, y, w, h = b["rect"]
    b["holes"] = protected(arr, b)
    for hx1, hy1, hx2, hy2 in b["holes"]:
        if hy1 < h - 3 and hy2 > 3:  # на той же строке: заканчиваемся перед пятном
            if hx1 > w * .4:
                b["maxw"] = min(b["maxw"], hx1 - 2)
                w = min(w, hx1 - 2)
        elif hy1 >= h - 3:  # ниже: не растём на него
            b["maxh"] = min(b["maxh"], max(hy1 - 1, h))
    b["rect"] = (x, y, w, h)
    return b

def no_overlap(blocks):
    """3. Перевод одной строки не наезжает на следующую."""
    for a in blocks:
        ax, ay, aw, ah = a["rect"]
        for b in blocks:
            bx, by, bw, bh = b["rect"]
            if by > ay + ah * .6 and bx < ax + a["maxw"] and bx + bw > ax:
                a["maxh"] = min(a["maxh"], max(by - ay, ah))
    return blocks

OCR_LANG = {"kk": "ru", "ru": "ru", "de": "de", "fr": "fr", "zh-CN": "zh-Hans-CN", "ko": "ko", "ar": "ar-SA"}
SCRIPT = {"kk": "[а-яёА-ЯЁәғқңөұүһіӘҒҚҢӨҰҮҺІ]", "ru": "[а-яёА-ЯЁ]", "de": "[A-Za-zÄÖÜäöüß]", "fr": "[A-Za-zÀ-ÿœ]",
          "zh-CN": "[\u4e00-\u9fff]", "ko": "[\uac00-\ud7a3]", "ar": "[\u0600-\u06ff]"}

def written_in(words, lang):
    """Действительно ли этот кусок на выбранном языке (а не мусор или английский)."""
    letters = [bare(w) for w in words if re.search(SCRIPT[lang], w)]
    if not letters or len(letters) * 2 < len(words):
        return False
    if lang in ("zh-CN", "ko", "ar", "kk"):  # свой алфавит: достаточно букв
        return True
    known = sum(zipf_frequency(w, lang) > 2.2 and (lang == "ru" or zipf_frequency(w, lang)
                >= zipf_frequency(w, "en")) for w in letters)
    return known * 2 >= len(letters)

def foreign_blocks(img, lang):
    """Распознавание для перевода не с английского."""
    global UPSCALE
    arr = np.asarray(img)
    left, right = chat_columns(arr)
    column = img.crop((left, 0, right, img.height))
    UPSCALE = min(2.0, LIMIT / max(column.size))
    big = column.resize((int(column.width * UPSCALE), int(column.height * UPSCALE)), Image.LANCZOS)
    result = winocr.recognize_pil_sync(big, OCR_LANG[lang])
    STATUS["строк"] = len(result["lines"])
    blocks = []
    for line in boxes(result, left):
        whole_line = " ".join(w[0] for w in line)
        if HEADER.search(whole_line) or DATE.search(whole_line):
            continue
        words = [w for w in line if not colored(arr, w) and not re.match(r"(https?://|@|#|www\.)", w[0])]
        if not words or not written_in([w[0] for w in words], lang):
            continue
        words.sort(key=lambda w: w[1], reverse=lang == "ar")
        text = ("" if lang == "zh-CN" else " ").join(w[0] for w in words)
        s = dict(text=text, x1=min(w[1] for w in words), y1=min(w[2] for w in words),
                 x2=max(w[3] for w in words), y2=max(w[4] for w in words),
                 h=float(np.median([w[4] - w[2] for w in words])))
        last = blocks[-1] if blocks else None
        if (last and abs(s["x1"] - last["x1"]) < s["h"] and -3 < s["y1"] - last["y2"] < s["h"] * .8
                and last["x2"] - left > (right - left) * .6):  # перенос строки
            last["text"] += " " + text
            last["x2"], last["y2"] = max(last["x2"], s["x2"]), s["y2"]
        else:
            blocks.append(s)
    return blocks

def style(arr, b):
    H, W = arr.shape[:2]
    x1, y1 = max(int(b["x1"]) - 3, 0), max(int(b["y1"]) - 3, 0)
    x2, y2 = min(int(b["x2"]) + 3, W), min(int(b["y2"]) + 3, H)
    area = arr[y1:y2, x1:x2].reshape(-1, 3).astype(int)
    colors, counts = np.unique(area, axis=0, return_counts=True)
    bg = colors[counts.argmax()]
    dist = np.abs(area - bg).sum(axis=1)
    fg = np.median(area[dist >= np.percentile(dist, 92)], axis=0)
    # расширяем блок вправо, пока там пустой фон (для длинного русского)
    right = x2
    while right + 8 < W - 16 and np.abs(arr[y1:y2, right:right + 8].astype(int) - bg).sum(axis=2).max() < 24:
        right += 8
    low = y2
    while (low + 4 <= min(H, y2 * 2 - y1)
           and np.abs(arr[low:low + 4, x1:right].astype(int) - bg).sum(axis=2).max() < 24):
        low += 4
    b.update(rect=(x1, y1, x2 - x1, y2 - y1), maxw=right - x1, maxh=low - y1,
             bg=tuple(int(v) for v in bg), fg=tuple(int(v) for v in fg))
    return b


# ---------- наблюдение за окном ----------
class Watcher(QtCore.QThread):
    update = QtCore.pyqtSignal(object, object)  # область, блоки

    def ocr(self, img):
        arr, start = np.asarray(img), time.perf_counter()
        found = no_overlap([fit_around(arr, style(arr, b)) for b in (english_blocks(img) if CONFIG["source"] == "en"
                                                              else foreign_blocks(img, CONFIG["source"]))])
        STATUS["мс_ocr"] = int((time.perf_counter() - start) * 1000)
        for b in found:
            request(b["text"])
        STATUS["блоков"] = len(found)
        if STATUS["ошибка"].startswith("экран"):
            STATUS["ошибка"] = ""
        return found

    def run(self):
        track, worker = Tracker(), ThreadPoolExecutor(1)
        moved = read = scrolled = 0
        pair = None
        hidden = False
        prev, last_area, job, dirty, shown, sent = None, None, None, True, None, 0
        with mss.mss() as sct:
            while True:
                time.sleep(0.003)
                win = discord_window()
                if not win:
                    self.update.emit(None, [])
                    shown = None
                    time.sleep(0.2)
                    continue
                x, y, w, h, s = win
                area = (x + int(LEFT * s), y + int(TOP * s),
                        w - int((LEFT + RIGHT) * s), h - int((TOP + BOTTOM) * s))
                if area[2] < 100 or area[3] < 100:
                    continue
                start = time.perf_counter()
                if SHARE[0]:
                    img = capture.grab(last_hwnd, area[0] - x, area[1] - y, area[2], area[3])
                    if img is None:
                        STATUS["ошибка"] = "экран: окно Discord не снимается, выключи «Видно на демке»"
                        self.update.emit(None, [])
                        time.sleep(0.5)
                        continue
                else:
                    shot = sct.grab(dict(left=area[0], top=area[1], width=area[2], height=area[3]))
                    img = Image.frombytes("RGB", shot.size, shot.rgb)
                gray = small(np.asarray(img.convert("L")))
                if area[2:] != (last_area or area)[2:] or prev is None:
                    track.clear()
                    job, dirty = None, True
                elif (cv2.absdiff(gray, prev) > 25).mean() > 0.001:
                    before = (track.total, track.lost_at)
                    track.frame(prev, gray)  # координаты: сразу, без OCR
                    if (track.total, track.lost_at) != before:
                        scrolled = time.time()  # текст на экране сдвинулся
                    moved = time.time()
                    dirty = True
                prev, last_area = gray, area
                if pair != (CONFIG["source"], CONFIG["target"]):  # сменили языки
                    pair, job, dirty = (CONFIG["source"], CONFIG["target"]), None, True
                    track.clear()
                STATUS["мс_экран"] = int((time.perf_counter() - start) * 1000)
                if job and job[0].done():
                    future, ocr_gray, total, lost_at = job
                    try:
                        track.add(future.result(), ocr_gray, gray, total, lost_at)
                    except Exception as e:
                        STATUS["ошибка"] = "экран: " + (type(e).__name__ + " " + str(e))[:120]
                        log_once("ошибка распознавания", STATUS["ошибка"])
                    job = None
                if job is None and dirty and (time.time() - moved > 0.08 or time.time() - read > 0.6):
                    read = time.time()
                    job, dirty = (worker.submit(self.ocr, img), gray, track.total, track.lost_at), False
                scrolling = time.time() - max(scrolled, wheel.wheel_time(area)) < 0.12
                if hidden and not scrolling:
                    track.settle(gray)  # остановились: ставим всё известное на место
                hidden = scrolling
                rgb, blocks = np.asarray(img), []
                for b in [] if scrolling else track.visible():
                    request(b["text"])  # после смены языка переводим заново
                    bx, by, bw, bh = b["rect"]
                    patch = rgb[max(by, 0):max(by + bh, 0), bx:bx + bw]
                    if patch.size:
                        b["bg"] = tuple(int(v) for v in np.median(patch[::2, ::2].reshape(-1, 3), axis=0))
                    blocks.append({k: v for k, v in b.items() if k != "ref"})
                state = (area, tuple((b["text"], b["rect"], b["bg"], b["text"] in cache) for b in blocks))
                if state != shown or time.time() - sent > 0.4:
                    shown, sent = state, time.time()
                    self.update.emit(area, blocks)


# ---------- прозрачный слой поверх Discord ----------
def draw_around(p, x, y, picture, b):
    """Рисует надпись, не задевая ссылки, упоминания и панель."""
    p.save()
    free = QtGui.QRegion(0, 0, 8000, 8000)
    for hx1, hy1, hx2, hy2 in b.get("holes", []):
        free -= QtGui.QRegion(x + hx1, y + hy1, hx2 - hx1, hy2 - hy1)
    p.setClipRegion(free, QtCore.Qt.ClipOperation.IntersectClip)
    p.drawPicture(x, y, picture)
    p.restore()

class Overlay(QtWidgets.QWidget):
    typed = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        F = QtCore.Qt.WindowType
        self.setWindowFlags(F.FramelessWindowHint | F.WindowStaysOnTopHint | F.Tool
                            | F.WindowTransparentForInput | F.WindowDoesNotAcceptFocus)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.blocks, self.enabled, self.keys, self.panel = [], True, {}, None
        self.area, self.placed, self.drawn = None, None, {}
        self.visible_on_capture = False
        here = os.path.dirname(os.path.abspath(__file__))
        QtGui.QFontDatabase.addApplicationFont(os.path.join(here, "NotoSans.ttf"))
        fams = QtGui.QFontDatabase.families()
        self.family = next((f for f in ("Noto Sans", "Segoe UI") if f in fams), "Arial")
        self.show()
        # не попадать на снимки экрана, чтобы не распознавать самих себя
        if not u32.SetWindowDisplayAffinity(int(self.winId()), 0x11):
            sys.exit("Нужна Windows 10 (версия 2004) или новее.")
        self.hide()
        timer = QtCore.QTimer(self)
        timer.timeout.connect(self.hotkeys)
        timer.start(50)

    def hotkeys(self):
        if self.isVisible() and not discord_window():
            self.hide()  # страховка: Discord больше не на экране
        for name in ("toggle", "quit"):
            vk = CONFIG[name][0]
            down = bool(u32.GetAsyncKeyState(vk) & 0x8000)
            if down and not self.keys.get(vk) and self.panel and not self.panel.waiting:
                if name == "quit":
                    QtWidgets.QApplication.quit()
                else:
                    self.panel.switch.toggle()
            self.keys[vk] = down

    def refresh(self, area, blocks):
        self.area, self.blocks = area, blocks
        self.apply()

    def set_visible_capture(self, on):
        self.visible_on_capture = SHARE[0] = on
        u32.SetWindowDisplayAffinity(int(self.winId()), 0 if on else 0x11)

    def set_target(self, _):
        cache.clear()
        self.drawn.clear()
        self.update()

    def set_enabled(self, on):
        self.enabled = ENABLED[0] = on
        if not on:  # очередь на отправку очищаем
            while not todo.empty():
                todo.get()
            pending.clear()
        self.apply()  # показываем сразу из памяти

    def apply(self):
        if not self.area:
            self.hide()
            return
        self.scale = (u32.GetDpiForWindow(last_hwnd) or 96) / 96
        if not self.isVisible() or self.placed != self.area:
            self.placed = self.area
            self.setGeometry(*self.area)
            self.show()
            u32.SetWindowPos(wintypes.HWND(int(self.winId())), wintypes.HWND(-1), *self.area, 0x50)
        self.repaint()  # без очереди: координаты всегда свежие

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        if not self.enabled:
            return
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        ready = sum(1 for b in self.blocks if b["text"] in cache)
        badge = QtCore.QRect(self.width() - 190, 8, 180, 26)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(88, 101, 242))
        p.drawRoundedRect(badge, 8, 8)
        p.setPen(QtGui.QColor("white"))
        p.drawText(badge, QtCore.Qt.AlignmentFlag.AlignCenter, f"{tr('work')}: {ready}")
        STATUS["показано"] = ready
        if self.panel and self.panel.isVisible():
            hole = self.panel.geometry().translated(-self.x(), -self.y())
            p.setClipRegion(QtGui.QRegion(self.rect()) - QtGui.QRegion(hole))
        for b in self.blocks:
            text = cache.get(b["text"])
            if not text or text.lower() == b["text"].lower():
                continue
            x, y, w, h = b["rect"]
            key = (b["text"], text, w, h, b.get("maxw"), b.get("maxh"), tuple(b.get("holes", [])), b["bg"], b["fg"], self.scale)
            if key in self.drawn:
                draw_around(p, x, y, self.drawn[key], b)
                continue
            # стандартные размеры Discord с учётом масштаба экрана
            scale = self.scale
            size = round(min((12, 14, 16, 20, 24), key=lambda v: abs(v * scale - b["h"] * 1.15)) * scale * 1.08)
            smallest = max(9, round(size * .72))
            picture = QtGui.QPicture()
            q = QtGui.QPainter(picture)
            images = []
            for i, e in enumerate(b.get("emojis", [])):
                eh, ew = e.shape[:2]
                images.append((ew, eh, QtGui.QImage(e.tobytes(), ew, eh, ew * 3,
                                                    QtGui.QImage.Format.Format_RGB888).copy()))
                if "{%d}" % i not in text:
                    text += " {%d}" % i
            body = html.escape(text, quote=False)
            body = re.sub(r"\[([^\[\]]*)\]", r"<b>\1</b>", body)
            for i, (ew, eh, _) in enumerate(images):
                body = body.replace("{%d}" % i, f'<img src="e{i}" width="{ew}" height="{eh}">')
            body = f'<div style="color:{QtGui.QColor(*b["fg"]).name()}">{body}</div>'
            font = QtGui.QFont(self.family)
            font.setWeight(QtGui.QFont.Weight.Medium)
            font.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
            font.setKerning(True)
            while True:  # уменьшаем шрифт, пока перевод не поместится
                font.setPixelSize(size)
                doc = QtGui.QTextDocument()
                doc.setDocumentMargin(0)
                doc.setDefaultFont(font)
                for i, (_, _, image) in enumerate(images):
                    doc.addResource(QtGui.QTextDocument.ResourceType.ImageResource.value,
                                    QtCore.QUrl(f"e{i}"), image)
                doc.setHtml(body)
                doc.setTextWidth(b["maxw"] - 3)
                need = doc.size()
                if need.height() <= b.get("maxh", h) + 4 or size <= smallest:
                    break
                size -= 1
            if CONFIG["target"] == "ar":
                doc.setTextWidth(min(b["maxw"] - 3, doc.idealWidth() + 1))
            bw = int(max(w, doc.idealWidth() + 4))
            bh = int(max(h, need.height()))
            q.fillRect(QtCore.QRect(0, 0, bw, bh), QtGui.QColor(*b["bg"]))
            q.save()
            q.translate(3, max((bh - need.height()) / 2, 0))
            doc.drawContents(q)
            q.restore()
            q.end()
            if len(self.drawn) > 400:
                self.drawn.clear()
            self.drawn[key] = picture
            draw_around(p, x, y, picture, b)

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    ctypes.windll.kernel32.CreateMutexW(None, False, "DiscordTranslatorRu")
    if ctypes.windll.kernel32.GetLastError() == 183:  # уже запущен
        sys.exit()
    app.setQuitOnLastWindowClosed(False)
    overlay = Overlay()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DiscordTranslatorRu")
    icon = QtGui.QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.png"))
    app.setWindowIcon(icon)
    panel = overlay.panel = Panel(overlay, STATUS)
    u32.SetWindowDisplayAffinity(int(panel.winId()), 0x11)
    tray = QtWidgets.QSystemTrayIcon(icon)
    tray.setToolTip(tr("title"))
    tray.activated.connect(lambda reason: panel.toggle()
                           if reason == QtWidgets.QSystemTrayIcon.ActivationReason.Trigger else None)
    menu = QtWidgets.QMenu()
    opener = menu.addAction("", panel.open_smooth)
    leave = menu.addAction("", app.quit)
    menu.aboutToShow.connect(lambda: (opener.setText(tr("open")), leave.setText(tr("exit"))))
    tray.setContextMenu(menu)
    tray.show()
    QtCore.QTimer.singleShot(300, panel.open_smooth)
    composer = Composer(discord_window, translate_typed, STATUS)
    composer.failed.connect(lambda m: tray.showMessage(tr("title"), m))
    signal = overlay.typed
    signal.connect(composer.start)
    wheel.on_mark[0] = signal.emit
    wheel.start()
    welcome = Welcome()
    QtCore.QTimer.singleShot(700, welcome.open)
    watcher = Watcher()
    watcher.update.connect(overlay.refresh)
    for _ in range(1):
        threading.Thread(target=translate_worker, daemon=True).start()
    watcher.start()
    print("Работает. Открой Discord. Панель — значок возле часов.")
    sys.exit(app.exec())
