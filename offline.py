"""Перевод прямо на этом компьютере: M2M-100 418M (Meta, лицензия MIT). Тексты чатов никуда не отправляются."""
import os
import re
import shutil
import sys
import threading
import time
import urllib.request

# одна общая копия модели для Discord и Telegram
MODEL = os.path.join(os.environ.get("LOCALAPPDATA", "."), "TranslatorModels", "m2m100-418m")
BUNDLED = os.path.join(os.path.dirname(sys.executable), "model")
if os.path.exists(os.path.join(BUNDLED, "model.bin")):
    MODEL = BUNDLED
REPOS = ("EduardoVinicius/anycaptions-m2m100", "CreativeSkipper/MynaLuna-Translator")
FILES = ("config.json", "shared_vocabulary.json", "sentencepiece.bpe.model", "model.bin")
CODES = {code: f"__{code.split('-')[0]}__" for code in ("en", "ru", "de", "fr", "zh-CN", "ko", "ar", "kk")}
engine, state = [], {"loading": False, "failed": 0.0}


def ready():
    return all(os.path.exists(os.path.join(MODEL, f)) for f in FILES)


def get(url, path, show):
    """Скачивает файл, продолжая с места обрыва."""
    part = path + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = {"User-Agent": "Mozilla/5.0", "Range": f"bytes={have}-"}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        if r.status != 206:
            have = 0
        total = have + int(r.headers.get("Content-Length") or 0)
        shown = -1
        with open(part, "ab" if have else "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
                have += len(chunk)
                percent = have * 100 // total if total else 0
                if show and percent // 5 != shown:
                    shown = percent // 5
                    print(f"  {os.path.basename(path)}: {percent}%", flush=True)
    if total and have < total:
        raise OSError("загрузка оборвалась")
    os.replace(part, path)


def download(show=False):
    # прежняя большая модель больше не нужна
    shutil.rmtree(os.path.join(os.path.dirname(MODEL), "nllb-1.3b"), ignore_errors=True)
    os.makedirs(MODEL, exist_ok=True)
    for name in FILES:
        path = os.path.join(MODEL, name)
        if os.path.exists(path):
            continue
        error = None
        for repo in REPOS:
            try:
                get(f"https://huggingface.co/{repo}/resolve/main/{name}", path, show)
                error = None
                break
            except OSError as e:
                error = e
        if error:
            raise error


def ensure():
    if ready():
        return
    if not state["loading"] and time.time() - state["failed"] > 120:
        state["loading"] = True

        def work():
            try:
                download()
            except Exception:
                state["failed"] = time.time()
            state["loading"] = False
        threading.Thread(target=work, daemon=True).start()
    raise RuntimeError("модель ещё скачивается (около 0,5 ГБ) или скачивание не удалось")


def translate(texts, src="en", dst="ru"):
    if src == dst:
        return list(texts)
    ensure()
    if not engine:
        import ctranslate2
        import sentencepiece
        engine.append(ctranslate2.Translator(MODEL, device="cpu", compute_type="int8"))
        engine.append(sentencepiece.SentencePieceProcessor(
            model_file=os.path.join(MODEL, "sentencepiece.bpe.model")))
    translator, pieces = engine
    # по предложениям: так модель ничего не пропускает
    split = [[s for s in re.split(r"(?<=[.!?。！？])\s+", t.strip()) if s] for t in texts]
    flat = [s for group in split for s in group]
    if not flat:
        return list(texts)
    results = translator.translate_batch(
        [[CODES[src]] + pieces.encode(s, out_type=str) + ["</s>"] for s in flat],
        target_prefix=[[CODES[dst]]] * len(flat), beam_size=2, max_batch_size=16,
        repetition_penalty=1.1)
    done = iter(pieces.decode(r.hypotheses[0][1:]) for r in results)
    return [" ".join(next(done) for _ in group) for group in split]


if __name__ == "__main__":
    print("Модель перевода (около 0,5 ГБ, скачивается один раз)...")
    download(show=True)
    print(translate(["Hello, how are you?"])[0])
