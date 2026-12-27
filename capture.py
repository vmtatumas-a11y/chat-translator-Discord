"""Снимок только окна Discord (PrintWindow): наш слой на него не попадает."""
import ctypes
from ctypes import wintypes

from PIL import Image

user = ctypes.WinDLL("user32") if hasattr(ctypes, "WinDLL") else None
gdi = ctypes.WinDLL("gdi32") if user else None


def grab(hwnd, x, y, w, h):
    """Клиентская область окна, обрезанная до (x, y, w, h) внутри неё. None, если не вышло."""
    H = ctypes.c_void_p
    user.GetDC.restype = gdi.CreateCompatibleDC.restype = gdi.CreateCompatibleBitmap.restype = H
    gdi.SelectObject.restype = H
    user.GetDC.argtypes = [H]
    user.ReleaseDC.argtypes = [H, H]
    user.PrintWindow.argtypes = [H, H, wintypes.UINT]
    gdi.CreateCompatibleDC.argtypes = [H]
    gdi.CreateCompatibleBitmap.argtypes = [H, ctypes.c_int, ctypes.c_int]
    gdi.SelectObject.argtypes = [H, H]
    gdi.DeleteObject.argtypes = gdi.DeleteDC.argtypes = [H]
    gdi.GetDIBits.argtypes = [H, H, wintypes.UINT, wintypes.UINT, H, H, wintypes.UINT]
    rect = wintypes.RECT()
    user.GetClientRect(wintypes.HWND(hwnd), ctypes.byref(rect))
    width, height = rect.right, rect.bottom
    screen = user.GetDC(None)
    dc = gdi.CreateCompatibleDC(screen)
    bitmap = gdi.CreateCompatibleBitmap(screen, width, height)
    old = gdi.SelectObject(dc, bitmap)
    ok = user.PrintWindow(hwnd, dc, 3)  # только клиентская область, с отрисовкой Chromium
    gdi.SelectObject(dc, old)
    header = (ctypes.c_uint32 * 11)(40, width, ctypes.c_uint32(-height).value, 1 | 32 << 16)
    data = ctypes.create_string_buffer(width * height * 4)
    gdi.GetDIBits(dc, bitmap, 0, height, data, header, 0)
    gdi.DeleteObject(bitmap)
    gdi.DeleteDC(dc)
    user.ReleaseDC(None, screen)
    img = Image.frombuffer("RGB", (width, height), data, "raw", "BGRX", 0, 1).crop((x, y, x + w, y + h))
    return img if ok and img.getbbox() else None
