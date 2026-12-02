"""Windows API (ctypes) — 창 찾기, 화면 캡처(활성/비활성), 입력(활성/비활성), 단축키."""
import ctypes
import ctypes.wintypes as wt
import hashlib
import random
import threading
import time

import numpy as np

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32")

HWND, HDC, HBITMAP, HGDIOBJ = wt.HWND, wt.HDC, wt.HBITMAP, wt.HGDIOBJ
WPARAM, LPARAM = ctypes.c_size_t, ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t


def _proto(dll, name, restype, *argtypes):
    f = getattr(dll, name)
    f.restype = restype
    f.argtypes = argtypes
    return f


# ---------- DPI ----------
def set_dpi_aware():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


# ---------- 함수 원형 (64비트 핸들 잘림 방지) ----------
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, HWND, LPARAM)
EnumWindows = _proto(user32, "EnumWindows", wt.BOOL, WNDENUMPROC, LPARAM)
IsWindow = _proto(user32, "IsWindow", wt.BOOL, HWND)
IsWindowVisible = _proto(user32, "IsWindowVisible", wt.BOOL, HWND)
IsIconic = _proto(user32, "IsIconic", wt.BOOL, HWND)
GetWindowTextW = _proto(user32, "GetWindowTextW", ctypes.c_int, HWND, wt.LPWSTR, ctypes.c_int)
GetWindowTextLengthW = _proto(user32, "GetWindowTextLengthW", ctypes.c_int, HWND)
GetClassNameW = _proto(user32, "GetClassNameW", ctypes.c_int, HWND, wt.LPWSTR, ctypes.c_int)
WindowFromPoint = _proto(user32, "WindowFromPoint", HWND, wt.POINT)
GetAncestor = _proto(user32, "GetAncestor", HWND, HWND, wt.UINT)
ChildWindowFromPointEx = _proto(user32, "ChildWindowFromPointEx", HWND, HWND, wt.POINT, wt.UINT)
MapWindowPoints = _proto(user32, "MapWindowPoints", ctypes.c_int, HWND, HWND, ctypes.POINTER(wt.POINT), wt.UINT)
GetClientRect = _proto(user32, "GetClientRect", wt.BOOL, HWND, ctypes.POINTER(wt.RECT))
GetWindowRect = _proto(user32, "GetWindowRect", wt.BOOL, HWND, ctypes.POINTER(wt.RECT))
ClientToScreen = _proto(user32, "ClientToScreen", wt.BOOL, HWND, ctypes.POINTER(wt.POINT))
GetCursorPos = _proto(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
SetCursorPos = _proto(user32, "SetCursorPos", wt.BOOL, ctypes.c_int, ctypes.c_int)
GetAsyncKeyState = _proto(user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
GetForegroundWindow = _proto(user32, "GetForegroundWindow", HWND)
SetForegroundWindow = _proto(user32, "SetForegroundWindow", wt.BOOL, HWND)
ShowWindow = _proto(user32, "ShowWindow", wt.BOOL, HWND, ctypes.c_int)
SetWindowPos = _proto(user32, "SetWindowPos", wt.BOOL, HWND, HWND, ctypes.c_int, ctypes.c_int,
                      ctypes.c_int, ctypes.c_int, wt.UINT)
PostMessageW = _proto(user32, "PostMessageW", wt.BOOL, HWND, wt.UINT, WPARAM, LPARAM)
MapVirtualKeyW = _proto(user32, "MapVirtualKeyW", wt.UINT, wt.UINT, wt.UINT)
GetSystemMetrics = _proto(user32, "GetSystemMetrics", ctypes.c_int, ctypes.c_int)
GetDC = _proto(user32, "GetDC", HDC, HWND)
ReleaseDC = _proto(user32, "ReleaseDC", ctypes.c_int, HWND, HDC)
PrintWindow = _proto(user32, "PrintWindow", wt.BOOL, HWND, HDC, wt.UINT)
RegisterHotKey = _proto(user32, "RegisterHotKey", wt.BOOL, HWND, ctypes.c_int, wt.UINT, wt.UINT)
UnregisterHotKey = _proto(user32, "UnregisterHotKey", wt.BOOL, HWND, ctypes.c_int)
PeekMessageW = _proto(user32, "PeekMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), HWND, wt.UINT, wt.UINT, wt.UINT)
GetMessageW = _proto(user32, "GetMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), HWND, wt.UINT, wt.UINT)
PostThreadMessageW = _proto(user32, "PostThreadMessageW", wt.BOOL, wt.DWORD, wt.UINT, WPARAM, LPARAM)
MessageBeep = _proto(user32, "MessageBeep", wt.BOOL, wt.UINT)

CreateCompatibleDC = _proto(gdi32, "CreateCompatibleDC", HDC, HDC)
CreateCompatibleBitmap = _proto(gdi32, "CreateCompatibleBitmap", HBITMAP, HDC, ctypes.c_int, ctypes.c_int)
SelectObject = _proto(gdi32, "SelectObject", HGDIOBJ, HDC, HGDIOBJ)
DeleteObject = _proto(gdi32, "DeleteObject", wt.BOOL, HGDIOBJ)
DeleteDC = _proto(gdi32, "DeleteDC", wt.BOOL, HDC)
BitBlt = _proto(gdi32, "BitBlt", wt.BOOL, HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                HDC, ctypes.c_int, ctypes.c_int, wt.DWORD)


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG),
                ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


GetDIBits = _proto(gdi32, "GetDIBits", ctypes.c_int, HDC, HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
                   ctypes.POINTER(BITMAPINFOHEADER), wt.UINT)

CreateMutexW = _proto(kernel32, "CreateMutexW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.LPCWSTR)
GetCurrentThreadId = _proto(kernel32, "GetCurrentThreadId", wt.DWORD)


# ---------- 상수 ----------
GA_ROOT = 2
CWP_SKIP = 0x1 | 0x2 | 0x4  # SKIPINVISIBLE | SKIPDISABLED | SKIPTRANSPARENT
SRCCOPY, CAPTUREBLT = 0x00CC0020, 0x40000000
PW_CLIENTONLY, PW_RENDERFULLCONTENT = 1, 2
WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK = 0x200, 0x201, 0x202, 0x203
WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDBLCLK = 0x204, 0x205, 0x206
WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDBLCLK = 0x207, 0x208, 0x209
WM_MOUSEWHEEL = 0x20A
WM_KEYDOWN, WM_KEYUP, WM_CHAR, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x102, 0x104, 0x105
WM_HOTKEY, WM_QUIT, WM_APP = 0x312, 0x12, 0x8000
MK_LBUTTON, MK_RBUTTON, MK_MBUTTON = 0x1, 0x2, 0x10
VK_LBUTTON, VK_ESCAPE = 0x01, 0x1B
VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0x6F, 0x90}
SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x1, 0x4, 0x10

BUTTON_MSG = {
    "left": (WM_LBUTTONDOWN, WM_LBUTTONUP, WM_LBUTTONDBLCLK, MK_LBUTTON),
    "right": (WM_RBUTTONDOWN, WM_RBUTTONUP, WM_RBUTTONDBLCLK, MK_RBUTTON),
    "middle": (WM_MBUTTONDOWN, WM_MBUTTONUP, WM_MBUTTONDBLCLK, MK_MBUTTON),
}


# ---------- 기타 ----------
def is_admin():
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


_mutex = None


def single_instance(folder):
    """같은 폴더에서 중복 실행 방지 (폴더를 복사하면 멀티 실행 가능)."""
    global _mutex
    key = hashlib.md5(folder.lower().encode("utf-8")).hexdigest()
    _mutex = CreateMutexW(None, False, f"Local\\AutoSight_{key}")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def beep():
    MessageBeep(0xFFFFFFFF)


# ---------- 창 ----------
def get_title(hwnd):
    n = GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def get_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    GetClassNameW(hwnd, buf, 256)
    return buf.value


def list_windows():
    out = []

    def cb(h, _):
        if IsWindowVisible(h):
            t = get_title(h)
            if t:
                out.append((h, t, get_class(h)))
        return True

    EnumWindows(WNDENUMPROC(cb), 0)
    return out


def find_window(title, cls="", match="exact"):
    if not title:
        return None
    wins = list_windows()
    for h, t, c in wins:
        if t == title and (not cls or c == cls):
            return h
    if match == "contains":
        for h, t, c in wins:
            if title in t and (not cls or c == cls):
                return h
    return None


def window_at_cursor():
    pt = wt.POINT()
    GetCursorPos(ctypes.byref(pt))
    h = WindowFromPoint(pt)
    return GetAncestor(h, GA_ROOT) if h else None


GetWindowLongPtrW = _proto(user32, "GetWindowLongPtrW", ctypes.c_ssize_t, HWND, ctypes.c_int)
SetWindowLongPtrW = _proto(user32, "SetWindowLongPtrW", ctypes.c_ssize_t, HWND, ctypes.c_int, ctypes.c_ssize_t)
try:
    DwmGetWindowAttribute = _proto(ctypes.WinDLL("dwmapi"), "DwmGetWindowAttribute", ctypes.c_long,
                                   HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD)
except OSError:
    DwmGetWindowAttribute = None


def root_of(hwnd):
    return GetAncestor(hwnd, GA_ROOT) if hwnd else None


def make_click_through(hwnd):
    """강조 표시용 창: 클릭이 통과하고, 포커스를 뺏지 않고, 작업표시줄에 안 보이게."""
    GWL_EXSTYLE = -20
    ex = GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | 0x80000 | 0x20 | 0x80 | 0x08000000)


def window_rect(hwnd):
    """창의 실제 보이는 영역 (Windows 10/11의 투명 테두리 제외). (x, y, w, h)"""
    r = wt.RECT()
    if not (DwmGetWindowAttribute and DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0):
        GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def is_window(hwnd):
    return bool(hwnd) and bool(IsWindow(hwnd))


def is_minimized(hwnd):
    return bool(IsIconic(hwnd))


def lbutton_down():
    return bool(GetAsyncKeyState(VK_LBUTTON) & 0x8000)


def esc_down():
    return bool(GetAsyncKeyState(VK_ESCAPE) & 0x8000)


def client_size(hwnd):
    r = wt.RECT()
    GetClientRect(hwnd, ctypes.byref(r))
    return r.right - r.left, r.bottom - r.top


def client_to_screen(hwnd, x, y):
    pt = wt.POINT(int(x), int(y))
    ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y


IsZoomed = _proto(user32, "IsZoomed", wt.BOOL, HWND)


def set_client_size(hwnd, w, h):
    """대상 창 내부(클라이언트) 크기를 w×h로 맞춤. 실제 결과 크기를 반환."""
    if IsIconic(hwnd) or IsZoomed(hwnd):
        ShowWindow(hwnd, 9)  # SW_RESTORE (최대화/최소화 해제)
        time.sleep(0.2)
    for _ in range(3):  # 메뉴줄이 줄바꿈되는 창 등은 한 번에 안 맞을 수 있어 보정 반복
        cw, ch = client_size(hwnd)
        if (cw, ch) == (w, h):
            break
        r = wt.RECT()
        GetWindowRect(hwnd, ctypes.byref(r))
        SetWindowPos(hwnd, None, 0, 0, (r.right - r.left) + (w - cw), (r.bottom - r.top) + (h - ch),
                     0x2 | SWP_NOZORDER | SWP_NOACTIVATE)  # SWP_NOMOVE
        time.sleep(0.15)
    return client_size(hwnd)


_hidden = {}


def hide_window(hwnd):
    """창을 화면 밖으로 이동 (최소화가 아니므로 비활성 인식 가능)."""
    if hwnd in _hidden:
        return
    r = wt.RECT()
    GetWindowRect(hwnd, ctypes.byref(r))
    _hidden[hwnd] = (r.left, r.top)
    vx = GetSystemMetrics(76) + GetSystemMetrics(78)  # SM_XVIRTUALSCREEN + SM_CXVIRTUALSCREEN
    SetWindowPos(hwnd, None, vx + 200, r.top, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


def show_window(hwnd):
    pos = _hidden.pop(hwnd, None)
    if pos and is_window(hwnd):
        SetWindowPos(hwnd, None, pos[0], pos[1], 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


# ---------- 캡처 ----------
def capture(hwnd, inactive=True):
    """대상 창의 클라이언트 영역을 BGR numpy 배열로 반환. 실패 시 None."""
    if not is_window(hwnd) or IsIconic(hwnd):
        return None
    w, h = client_size(hwnd)
    if w <= 0 or h <= 0:
        return None
    src_dc = GetDC(hwnd if inactive else None)
    mem_dc = CreateCompatibleDC(src_dc)
    bmp = CreateCompatibleBitmap(src_dc, w, h)
    old = SelectObject(mem_dc, bmp)
    try:
        if inactive:
            ok = PrintWindow(hwnd, mem_dc, PW_CLIENTONLY | PW_RENDERFULLCONTENT)
        else:
            sx, sy = client_to_screen(hwnd, 0, 0)
            ok = BitBlt(mem_dc, 0, 0, w, h, src_dc, sx, sy, SRCCOPY | CAPTUREBLT)
        if not ok:
            return None
        bih = BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bih.biWidth, bih.biHeight = w, -h
        bih.biPlanes, bih.biBitCount = 1, 32
        buf = ctypes.create_string_buffer(w * h * 4)
        if not GetDIBits(mem_dc, bmp, 0, h, buf, ctypes.byref(bih), 0):
            return None
        return np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)[:, :, :3].copy()
    finally:
        SelectObject(mem_dc, old)
        DeleteObject(bmp)
        DeleteDC(mem_dc)
        ReleaseDC(hwnd if inactive else None, src_dc)


# ---------- 비활성 입력 (PostMessage) ----------
def _lparam(x, y):
    return ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF)


def _child_at(hwnd, x, y):
    """클라이언트 좌표의 가장 안쪽 자식 창과 그 창 기준 좌표."""
    target, pt = hwnd, wt.POINT(int(x), int(y))
    for _ in range(16):
        child = ChildWindowFromPointEx(target, pt, CWP_SKIP)
        if not child or child == target:
            break
        MapWindowPoints(target, child, ctypes.byref(pt), 1)
        target = child
    return target, pt.x, pt.y


def post_click(hwnd, x, y, button="left", clicks=1):
    down, up, dbl, mk = BUTTON_MSG[button]
    t, cx, cy = _child_at(hwnd, x, y)
    lp = _lparam(cx, cy)
    PostMessageW(t, WM_MOUSEMOVE, 0, lp)
    PostMessageW(t, down, mk, lp)
    time.sleep(0.03)
    PostMessageW(t, up, 0, lp)
    if clicks == 2:
        time.sleep(0.03)
        PostMessageW(t, dbl, mk, lp)
        time.sleep(0.03)
        PostMessageW(t, up, 0, lp)


def post_drag(hwnd, x1, y1, x2, y2, duration_ms=300):
    t, cx, cy = _child_at(hwnd, x1, y1)
    dx, dy = x2 - x1, y2 - y1
    PostMessageW(t, WM_MOUSEMOVE, 0, _lparam(cx, cy))
    PostMessageW(t, WM_LBUTTONDOWN, MK_LBUTTON, _lparam(cx, cy))
    steps = max(5, duration_ms // 15)
    for i in range(1, steps + 1):
        time.sleep(duration_ms / 1000 / steps)
        PostMessageW(t, WM_MOUSEMOVE, MK_LBUTTON, _lparam(cx + dx * i / steps, cy + dy * i / steps))
    PostMessageW(t, WM_LBUTTONUP, 0, _lparam(cx + dx, cy + dy))


def post_scroll(hwnd, x, y, amount):
    t, _, _ = _child_at(hwnd, x, y)
    sx, sy = client_to_screen(hwnd, x, y)
    wp = ((int(amount) * 120) & 0xFFFF) << 16
    PostMessageW(t, WM_MOUSEWHEEL, wp, _lparam(sx, sy))


def _key_lparam(vk, up, alt=False):
    scan = MapVirtualKeyW(vk, 0)
    lp = 1 | (scan << 16)
    if vk in EXTENDED_VKS:
        lp |= 1 << 24
    if alt:
        lp |= 1 << 29
    if up:
        lp |= 0xC0000000
    return ctypes.c_ssize_t(lp if lp < 2 ** 63 else lp - 2 ** 64).value


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hwndActive", HWND), ("hwndFocus", HWND),
                ("hwndCapture", HWND), ("hwndMenuOwner", HWND), ("hwndMoveSize", HWND),
                ("hwndCaret", HWND), ("rcCaret", wt.RECT)]


GetWindowThreadProcessId = _proto(user32, "GetWindowThreadProcessId", wt.DWORD, HWND, ctypes.POINTER(wt.DWORD))
GetGUIThreadInfo = _proto(user32, "GetGUIThreadInfo", wt.BOOL, wt.DWORD, ctypes.POINTER(GUITHREADINFO))
IsChild = _proto(user32, "IsChild", wt.BOOL, HWND, HWND)


def _key_target(hwnd):
    """키 입력은 대상 창 안에서 포커스를 가진 자식 컨트롤(입력칸 등)로 보낸다."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    tid = GetWindowThreadProcessId(hwnd, None)
    if tid and GetGUIThreadInfo(tid, ctypes.byref(info)) and info.hwndFocus:
        if info.hwndFocus == hwnd or IsChild(hwnd, info.hwndFocus):
            return info.hwndFocus
    return hwnd


def post_key(hwnd, vk, ctrl=False, shift=False, alt=False, hold_ms=50):
    hwnd = _key_target(hwnd)
    mods = [m for m, on in ((VK_CONTROL, ctrl), (VK_SHIFT, shift), (VK_MENU, alt)) if on]
    kd, ku = (WM_SYSKEYDOWN, WM_SYSKEYUP) if alt else (WM_KEYDOWN, WM_KEYUP)
    for m in mods:
        PostMessageW(hwnd, kd, m, _key_lparam(m, False, alt))
    PostMessageW(hwnd, kd, vk, _key_lparam(vk, False, alt))
    time.sleep(hold_ms / 1000)
    PostMessageW(hwnd, ku, vk, _key_lparam(vk, True, alt))
    for m in reversed(mods):
        PostMessageW(hwnd, ku, m, _key_lparam(m, True, alt))


SPECIAL_CHARS = {"\n": 0x0D, "\t": 0x09}  # 줄바꿈 → Enter, 탭 → Tab 키


def post_text(hwnd, text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for ch in text:
        if ch in SPECIAL_CHARS:
            post_key(hwnd, SPECIAL_CHARS[ch], hold_ms=20)
        else:
            PostMessageW(_key_target(hwnd), WM_CHAR, ord(ch), 1)
        time.sleep(0.01)


# ---------- 활성 입력 (SendInput) ----------
class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


SendInput = _proto(user32, "SendInput", wt.UINT, wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
MOUSE_FLAGS = {"left": (0x2, 0x4), "right": (0x8, 0x10), "middle": (0x20, 0x40)}
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags, data=0):
    i = INPUT(type=0)
    i.u.mi = MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0)
    return i


def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=1)
    if vk and vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    i.u.ki = KEYBDINPUT(vk, scan or (MapVirtualKeyW(vk, 0) if vk else 0), flags, 0, 0)
    return i


def activate(hwnd):
    if GetForegroundWindow() == hwnd:
        return
    if IsIconic(hwnd):
        ShowWindow(hwnd, 9)  # SW_RESTORE
    _send(_key(VK_MENU), _key(VK_MENU, flags=KEYEVENTF_KEYUP))  # 포커스 제한 우회용 Alt 탭
    SetForegroundWindow(hwnd)
    time.sleep(0.05)


def send_click(hwnd, x, y, button="left", clicks=1):
    activate(hwnd)
    SetCursorPos(*client_to_screen(hwnd, x, y))
    time.sleep(0.02)
    d, u = MOUSE_FLAGS[button]
    for _ in range(clicks):
        _send(_mouse(d))
        time.sleep(0.03)
        _send(_mouse(u))
        time.sleep(0.05)


def send_drag(hwnd, x1, y1, x2, y2, duration_ms=300):
    activate(hwnd)
    sx, sy = client_to_screen(hwnd, x1, y1)
    ex, ey = client_to_screen(hwnd, x2, y2)
    SetCursorPos(sx, sy)
    _send(_mouse(0x2))
    steps = max(5, duration_ms // 15)
    for i in range(1, steps + 1):
        time.sleep(duration_ms / 1000 / steps)
        SetCursorPos(int(sx + (ex - sx) * i / steps), int(sy + (ey - sy) * i / steps))
    _send(_mouse(0x4))


def send_scroll(hwnd, x, y, amount):
    activate(hwnd)
    SetCursorPos(*client_to_screen(hwnd, x, y))
    _send(_mouse(0x800, int(amount) * 120))


def send_key(hwnd, vk, ctrl=False, shift=False, alt=False, hold_ms=50):
    activate(hwnd)
    mods = [m for m, on in ((VK_CONTROL, ctrl), (VK_SHIFT, shift), (VK_MENU, alt)) if on]
    for m in mods:
        _send(_key(m))
    _send(_key(vk))
    time.sleep(hold_ms / 1000)
    _send(_key(vk, flags=KEYEVENTF_KEYUP))
    for m in reversed(mods):
        _send(_key(m, flags=KEYEVENTF_KEYUP))


def send_text(hwnd, text):
    activate(hwnd)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for ch in text:
        if ch in SPECIAL_CHARS:
            vk = SPECIAL_CHARS[ch]
            _send(_key(vk), _key(vk, flags=KEYEVENTF_KEYUP))
            time.sleep(0.01)
            continue
        code = ord(ch)
        _send(_key(0, code, KEYEVENTF_UNICODE), _key(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        time.sleep(0.01)


class Input:
    """입력 방식(비활성/활성)에 따라 PostMessage 또는 SendInput 사용."""

    def __init__(self, inactive=True):
        self.inactive = inactive

    def click(self, hwnd, x, y, button, clicks):
        (post_click if self.inactive else send_click)(hwnd, x, y, button, clicks)

    def drag(self, hwnd, x1, y1, x2, y2, ms):
        (post_drag if self.inactive else send_drag)(hwnd, x1, y1, x2, y2, ms)

    def scroll(self, hwnd, x, y, amount):
        (post_scroll if self.inactive else send_scroll)(hwnd, x, y, amount)

    def key(self, hwnd, vk, ctrl, shift, alt, hold):
        (post_key if self.inactive else send_key)(hwnd, vk, ctrl, shift, alt, hold)

    def text(self, hwnd, text):
        (post_text if self.inactive else send_text)(hwnd, text)


# ---------- 전역 단축키 ----------
class HotkeyManager:
    """RegisterHotKey 기반 전역 단축키. callback(name)은 별도 스레드에서 호출됨."""

    def __init__(self, callback):
        self.callback = callback
        self.keys = {}
        self.tid = None
        self.errors = []
        self.registered = []
        self._ready = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()
        self._ready.wait(2)

    def set(self, keys):
        """keys: {"start": vk, "stop": vk}"""
        self.keys = dict(keys)
        if self.tid:
            PostThreadMessageW(self.tid, WM_APP + 1, 0, 0)

    def close(self):
        if self.tid:
            PostThreadMessageW(self.tid, WM_QUIT, 0, 0)

    def _register(self, ids):
        for i in list(ids):
            UnregisterHotKey(None, i)
        ids.clear()
        self.errors = []
        self.registered = []
        for i, (name, vk) in enumerate(self.keys.items(), start=1):
            if vk and RegisterHotKey(None, i, 0x4000, vk):  # MOD_NOREPEAT
                ids[i] = name
                self.registered.append(name)
            elif vk:
                self.errors.append(name)

    def _loop(self):
        self.tid = GetCurrentThreadId()
        msg = wt.MSG()
        ids = {}
        # 메시지 큐를 먼저 만들어야 PostThreadMessage(등록 요청)가 사라지지 않음
        PeekMessageW(ctypes.byref(msg), None, WM_APP, WM_APP, 0)
        self._ready.set()
        while GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_APP + 1:
                self._register(ids)
            elif msg.message == WM_HOTKEY and msg.wParam in ids:
                try:
                    self.callback(ids[msg.wParam])
                except Exception:
                    pass
        for i in ids:
            UnregisterHotKey(None, i)


def jitter(v, amount):
    return v + random.randint(-amount, amount) if amount else v
