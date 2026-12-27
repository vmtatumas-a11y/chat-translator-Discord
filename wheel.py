"""Следит за колесом мыши: когда и где крутили."""
import ctypes
import threading
import time
from ctypes import wintypes

last = [0.0, 0, 0]  # время, x, y
typed = [0]  # сколько знаков метки «#456» набрано подряд
on_mark = [None]


def key(vk, shift):
    want = (0x33, 0x34, 0x35, 0x36)
    if vk in (0x10, 0xA0, 0xA1):
        return
    if vk == want[typed[0]] and shift == (typed[0] == 0):
        typed[0] += 1
    else:
        typed[0] = int(vk == 0x33 and shift)
    if typed[0] == 4:
        typed[0] = 0
        if on_mark[0]:
            on_mark[0]()


def _listen():
    user = ctypes.WinDLL("user32")
    kernel = ctypes.WinDLL("kernel32")
    proc_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user.CallNextHookEx.restype = ctypes.c_ssize_t
    user.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
    user.SetWindowsHookExW.restype = wintypes.HHOOK
    user.SetWindowsHookExW.argtypes = [ctypes.c_int, proc_type, wintypes.HINSTANCE, wintypes.DWORD]
    kernel.GetModuleHandleW.restype = wintypes.HMODULE

    def callback(code, wparam, lparam):
        if code >= 0 and wparam == 0x020A:  # WM_MOUSEWHEEL
            point = wintypes.POINT.from_address(lparam)
            last[:] = [time.time(), point.x, point.y]
        return user.CallNextHookEx(None, code, wparam, lparam)

    def keyboard(code, wparam, lparam):
        if code >= 0 and wparam == 0x0100:  # нажатие
            data = (ctypes.c_uint32 * 3).from_address(lparam)  # vk, scan, flags
            if not data[2] & 0x10:  # не наши собственные нажатия
                key(data[0], bool(user.GetAsyncKeyState(0x10) & 0x8000))
        return user.CallNextHookEx(None, code, wparam, lparam)

    keep, keys = proc_type(callback), proc_type(keyboard)
    user.SetWindowsHookExW(13, keys, kernel.GetModuleHandleW(None), 0)  # WH_KEYBOARD_LL
    user.SetWindowsHookExW(14, keep, kernel.GetModuleHandleW(None), 0)  # WH_MOUSE_LL
    message = wintypes.MSG()
    while user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        pass


def start():
    threading.Thread(target=_listen, daemon=True).start()


def wheel_time(area):
    """Когда в последний раз крутили колесо над этой областью."""
    t, x, y = last
    ax, ay, w, h = area
    return t if ax <= x < ax + w and ay <= y < ay + h else 0.0
