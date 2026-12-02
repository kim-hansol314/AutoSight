"""테스트용 대상 창 (순수 Win32). 메시지의 좌표를 그대로 쓰는 일반 프로그램처럼 동작하며 입력을 파일에 기록."""
import ctypes
import ctypes.wintypes as wt
import sys

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
kernel32 = ctypes.WinDLL("kernel32")
LRESULT, WPARAM, LPARAM = ctypes.c_ssize_t, ctypes.c_size_t, ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, WPARAM, LPARAM)
user32.DefWindowProcW.restype = LRESULT
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, WPARAM, LPARAM]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.BeginPaint.restype = wt.HDC
user32.FillRect.argtypes = [wt.HDC, ctypes.POINTER(wt.RECT), wt.HBRUSH]
gdi32.CreateSolidBrush.restype = wt.HBRUSH
kernel32.GetModuleHandleW.restype = wt.HMODULE


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT), ("fRestore", wt.BOOL),
                ("fIncUpdate", wt.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]

log = open(sys.argv[1], "w", encoding="utf-8", buffering=1)
RECTS = [((0, 0, 600, 400), 0xFFFFFF), ((200, 150, 280, 200), 0x0000FF),
         ((210, 160, 230, 180), 0xFF0000), ((250, 170, 270, 190), 0x00FF00)]  # COLORREF = 0x00BBGGRR
BTN = {0x201: ("down", "left"), 0x204: ("down", "right"), 0x207: ("down", "middle")}


def xy(lp):
    x, y = lp & 0xFFFF, (lp >> 16) & 0xFFFF
    return x - 0x10000 if x > 0x7FFF else x, y - 0x10000 if y > 0x7FFF else y


def wndproc(h, msg, wp, lp):
    if msg in BTN:
        log.write("{} {} {} {}\n".format(*BTN[msg], *xy(lp)))
    elif msg == 0x203:
        log.write("double {} {}\n".format(*xy(lp)))
    elif msg == 0x200 and wp & 1:
        log.write("drag {} {}\n".format(*xy(lp)))
    elif msg == 0x20A:
        d = (wp >> 16) & 0xFFFF
        log.write(f"wheel {d - 0x10000 if d > 0x7FFF else d}\n")
    elif msg in (0x100, 0x104):
        log.write(f"key {wp} '' 0\n")
    elif msg == 0x102:
        log.write(f"char {chr(wp)!r}\n")
    elif msg == 0x0F:
        ps = PAINTSTRUCT()
        hdc = user32.BeginPaint(h, ctypes.byref(ps))
        for (l, t, r, b), color in RECTS:
            br = gdi32.CreateSolidBrush(color)
            user32.FillRect(hdc, ctypes.byref(wt.RECT(l, t, r, b)), br)
            gdi32.DeleteObject(br)
        user32.EndPaint(h, ctypes.byref(ps))
        return 0
    elif msg == 0x02:
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(h, msg, wp, lp)


proc = WNDPROC(wndproc)
hinst = kernel32.GetModuleHandleW(None)
wc = WNDCLASSW(style=0x8 | 0x3, lpfnWndProc=proc, hInstance=hinst, lpszClassName="ASTestTarget",
               hCursor=user32.LoadCursorW(None, 32512))
user32.RegisterClassW(ctypes.byref(wc))
style = 0x00CF0000  # WS_OVERLAPPEDWINDOW
r = wt.RECT(0, 0, 600, 400)
user32.AdjustWindowRect(ctypes.byref(r), style, False)
hwnd = user32.CreateWindowExW(0, "ASTestTarget", "AutoSight Test Target", style | 0x10000000, 80, 80,
                              r.right - r.left, r.bottom - r.top, None, None, hinst, None)
msg = wt.MSG()
while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
    user32.TranslateMessage(ctypes.byref(msg))
    user32.DispatchMessageW(ctypes.byref(msg))
