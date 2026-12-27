"""Привязка перевода к тексту при прокрутке (серые кадры uint8, ширина вдвое меньше)."""
import cv2
import numpy as np

PAD = 14      # контекст сверху и снизу, чтобы различать одинаковые сообщения
GOOD = 0.85   # порог совпадения


def small(gray):
    return cv2.resize(gray, (gray.shape[1] // 2, gray.shape[0]), interpolation=cv2.INTER_AREA)


def fit(prev, new, d):
    """Доля контуров текста, совпавших после сдвига на d."""
    n = len(new) - abs(d)
    if n < len(new) // 5:
        return 0.0
    a, b = prev[max(0, -d):max(0, -d) + n], new[max(0, d):max(0, d) + n]
    ea, eb = cv2.Sobel(a, cv2.CV_16S, 0, 1), cv2.Sobel(b, cv2.CV_16S, 0, 1)
    mask = (np.abs(ea) > 60) | (np.abs(eb) > 60)
    if mask.sum() < 200:
        return 0.0
    return float((np.abs(ea[mask] - eb[mask]) < 60).mean())


def shift(prev, new):
    """Смещение по вертикали в пикселях или None, если уверенности нет."""
    if prev.shape != new.shape:
        return None
    a, b = prev[:, :int(prev.shape[1] * .7)], new[:, :int(new.shape[1] * .7)]
    a, b = a[:, ::2], b[:, ::2]  # по горизонтали ещё вдвое грубее: быстрее, строки те же
    h, w = a.shape
    window = cv2.createHanningWindow((w, h), cv2.CV_32F)
    (_, dy), _ = cv2.phaseCorrelate(a.astype(np.float32), b.astype(np.float32), window)
    for d in (0, int(round(dy))):
        if fit(a, b, d) > .9:  # уверенный ответ: дальше не ищем
            return d
    found = {0, int(round(dy))}
    # большие прыжки фазовая корреляция видит плохо: добавляем голоса полос
    for top in range(h // 10, h - 60, max(h // 6, 1)):
        strip = a[top:top + 40]
        if strip.std() > 8:
            res = cv2.matchTemplate(b, strip, cv2.TM_CCOEFF_NORMED)
            _, score, _, loc = cv2.minMaxLoc(res)
            if score > .9:
                found.add(loc[1] - top)
    scored = sorted(((fit(a, b, d), -abs(d), d) for d in found), reverse=True)
    return scored[0][2] if scored[0][0] > .6 else None


def cut(gray, rect):
    x, y, w, h = rect
    top = max(y - PAD, 0)
    return gray[top:y + h + PAD, x // 2:(x + w) // 2].copy(), y - top


def locate(gray, block, y, reach):
    """Ищет блок около строки y (reach=None: по всей высоте). Возвращает новую y или None."""
    ref, off = block["ref"]
    x = block["rect"][0] // 2
    top = 0 if reach is None else max(y - off - reach, 0)
    bottom = len(gray) if reach is None else max(y - off + reach + len(ref), 0)
    area = gray[top:bottom, x:x + ref.shape[1]]
    if area.shape[0] < ref.shape[0] or area.shape[1] < ref.shape[1] or ref.std() < 4:
        return None
    res = np.nan_to_num(cv2.matchTemplate(area, ref, cv2.TM_CCOEFF_NORMED)[:, 0], posinf=0)
    best = res.max()
    if best < GOOD:
        return None
    peaks = np.where(res >= best - .02)[0]
    if reach is None and np.ptp(peaks) > 4:
        return None  # таких мест несколько: лучше не угадывать
    return int(min(peaks + top + off, key=lambda p: abs(p - y)))


class Tracker:
    def __init__(self):
        self.clear()

    def clear(self):
        self.blocks, self.total, self.lost_at = [], 0, 0

    def frame(self, prev, gray):
        """Вызывается на каждый изменившийся кадр. Не зависит от OCR."""
        d = shift(prev, gray)
        if d is None:
            self.lost_at += 1
        else:
            self.total += d
        for b in self.blocks:
            y = b["rect"][1] + (d or 0)
            found = locate(gray, b, y, None if d is None else 6)
            if found is None and d is not None:
                found = locate(gray, b, y, 60)
            h = b["rect"][3]
            if found is None:
                b["visible"] = False
                if 0 <= y and y + h <= len(gray):
                    b["miss"] += 1
            else:
                y, b["visible"], b["miss"] = found, True, 0
            b["rect"] = (b["rect"][0], y, b["rect"][2], h)  # сдвиг применяется один раз
        self.blocks = [b for b in self.blocks if b["miss"] < 30][-250:]

    def add(self, found, ocr_gray, gray, total, lost_at):
        """Результат OCR кадра ocr_gray переносится на текущий кадр gray."""
        for b in found:
            b["ref"] = cut(ocr_gray, b["rect"])
            x, y, w, h = b["rect"]
            moved = self.total - total
            now = locate(gray, b, y + moved, 40 if lost_at == self.lost_at else None)
            if now is None:
                continue  # кадр устарел, этого текста там уже нет
            b.update(rect=(x, now, w, h), visible=True, miss=0)
            same = [o for o in self.blocks if abs(o["rect"][0] - x) < h
                    and abs(o["rect"][1] - now) < max(h, o["rect"][3]) * .7]
            old = next((o for o in same if o["text"] == b["text"] and o["visible"]), None)
            if old:
                old["bg"], old["fg"] = b["bg"], b["fg"]  # координаты не трогаем
                continue
            self.blocks = [o for o in self.blocks if all(o is not x for x in same)]
            self.blocks.append(b)

    def settle(self, gray):
        """После прокрутки ищет потерянные блоки по всему кадру."""
        for b in self.blocks:
            x, y, w, h = b["rect"]
            found = locate(gray, b, y, 6)
            if found is None:
                found = locate(gray, b, y, None)
            b["visible"] = found is not None
            if found is not None:
                b["rect"], b["miss"] = (x, found, w, h), 0

    def visible(self):
        return [b for b in self.blocks if b["visible"]]
