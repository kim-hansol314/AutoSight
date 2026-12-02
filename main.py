"""AutoSight — 이미지 인식 매크로 (Windows 10/11)."""
import configparser
import os
import queue
import sys
import time
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

if sys.platform != "win32":
    sys.exit("AutoSight는 Windows 전용입니다.")

import cv2
from PIL import Image, ImageTk

from core import auth, win32
from core.engine import SPEEDS, Engine, imread, imwrite, match
from core.script import (ACTION_LABELS, APP_DIR, ScriptStore, describe_action, new_action,
                         new_image)

CONFIG_PATH = os.path.join(APP_DIR, "default.ini")

VK_NAMES = {8: "Backspace", 9: "Tab", 13: "Enter", 19: "Pause", 20: "CapsLock", 27: "Esc", 32: "Space",
            33: "PageUp", 34: "PageDown", 35: "End", 36: "Home", 37: "←", 38: "↑", 39: "→", 40: "↓",
            44: "PrintScreen", 45: "Insert", 46: "Delete", 106: "Num*", 107: "Num+", 109: "Num-",
            110: "Num.", 111: "Num/", 144: "NumLock", 145: "ScrollLock", 186: ";", 187: "=", 188: ",",
            189: "-", 190: ".", 191: "/", 192: "`", 219: "[", 220: "\\", 221: "]", 222: "'"}


def vk_name(vk):
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x60 <= vk <= 0x69:
        return f"Num{vk - 0x60}"
    return VK_NAMES.get(vk, f"VK{vk}")


HELP = {
    "target": "인식 대상 창 설정\n\n'설정'을 누른 뒤 매크로를 돌릴 창의 가운데(테두리 말고)를 클릭하세요.\n"
              "마우스를 올린 창이 빨간색으로 표시되고, 위쪽 안내창에 창 제목이 나옵니다. ESC로 취소합니다.\n"
              "지정이 끝나면 대상 창이 초록색으로 깜빡입니다. '확인' 버튼으로 언제든 다시 볼 수 있습니다.\n\n창 숨기기: 실행 중 대상 창을 화면 밖으로 옮겨 숨깁니다.\n"
              "(최소화가 아니므로 비활성 인식이 계속 됩니다) 중지하면 원래 위치로 돌아옵니다.\n\n"
              "제목 일부 일치: 창 제목이 조금씩 바뀌는 프로그램일 때 켜세요.\n\n"
              "창 크기 (내부): 대상 창 안쪽(제목줄·테두리 제외) 크기를 강제로 맞춥니다.\n"
              "이미지와 좌표는 창 크기가 같아야 정확하므로, 캡처할 때와 같은 크기로 고정해 두는 것을 권장합니다.\n"
              "'현재 크기'로 지금 크기를 읽고, '적용'으로 바로 맞춥니다. 체크하면 START 할 때마다 자동으로 맞춥니다.",
    "images": "이미지 목록\n\n'추가'를 누르면 대상 창을 캡처한 화면이 뜹니다. 찾을 부분을 드래그해서 선택하세요.\n\n"
              "목록 위쪽 이미지가 우선순위가 높습니다. 매 인식 주기마다 위에서부터 검색합니다.\n"
              "이미지를 우클릭하면 세부 설정(정확도, 인식 영역, 대기시간 등)을 할 수 있습니다.\n"
              "체크(✔)를 해제하면 그 이미지는 검색하지 않습니다.",
    "actions": "액션 목록\n\n선택한 이미지를 찾았을 때 위에서부터 순서대로 실행됩니다.\n"
               "액션을 우클릭(또는 더블클릭)하면 수정할 수 있습니다.\n\n"
               "좌표 기준 '찾은위치'는 찾은 이미지의 중심 기준 상대 좌표,\n"
               "'대상 창 내부 좌표'는 대상 창 안쪽(제목줄·테두리 제외) 왼쪽 위가 0,0인 좌표입니다.\n"
               "모니터 전체 화면 기준이 아니므로 창을 옮겨도 같은 위치를 누릅니다.\n"
               "액션 설정 창의 '화면에서 좌표 선택'으로 대상 창 화면을 직접 클릭해 정할 수 있습니다.\n\n"
               "[못 찾았을 때] 탭: 이 이미지를 정해진 시간(기본 1000ms) 동안 계속 못 찾으면 실행됩니다.\n"
               "계속 못 찾으면 그 시간마다 반복 실행되고, 다시 찾으면 시간이 초기화됩니다.\n"
               "판정 시간과 실행 후 동작은 빨간 글씨(✎)를 누르거나 이미지 세부 설정에서 바꿉니다.\n"
               "이 경우 '찾은 이미지 중심 기준'은 마지막으로 찾았던 위치 기준이므로 '대상 창 내부 좌표'를 권장합니다.\n"
               "※ 위쪽 이미지를 찾아서 '처음부터 다시'가 되면 아래 이미지는 그 주기에 검사되지 않으므로 실패로 치지 않습니다.",
    "mode": "인식 방식\n  비활성: 창이 다른 창에 가려져도 인식 (최소화는 안 됨)\n"
            "  활성: 실제 화면에 보이는 그대로 인식 (창이 화면에 보여야 함)\n\n"
            "입력 방식\n  비활성: 창에 메시지로 직접 입력 — 마우스/키보드를 계속 쓸 수 있음.\n"
            "        일부 프로그램(게임 등)은 받지 않을 수 있습니다.\n"
            "  활성: 실제 마우스/키보드 입력 — 대상 창이 앞으로 나오고 커서가 움직입니다.\n\n"
            "인식 속도: 멀티 실행 시 렉이 생기면 '느리게'로 바꾸세요.",
}


# ====================================================================== 설정
class Settings:
    DEFAULTS = {"script": "", "start_vk": "118", "stop_vk": "119", "speed": "보통",
                "capture": "비활성", "input": "비활성", "geometry": ""}

    def __init__(self):
        self.cp = configparser.ConfigParser()
        self.cp.read_dict({"main": self.DEFAULTS})
        self.cp.read(CONFIG_PATH, encoding="utf-8")

    def __getitem__(self, k):
        return self.cp["main"][k]

    def __setitem__(self, k, v):
        self.cp["main"][k] = str(v)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            self.cp.write(f)


# ====================================================================== 대화상자들
def help_button(parent, key):
    return ttk.Button(parent, text="?", width=2, command=lambda: messagebox.showinfo("도움말", HELP[key], parent=parent))


class RegionSelector(tk.Toplevel):
    """캡처 이미지를 띄우고 드래그로 사각형 선택. self.result = (x, y, w, h) 원본 좌표."""

    def __init__(self, master, img_bgr, title="찾을 영역을 드래그하세요", initial=None):
        super().__init__(master)
        self.title(title + "  (Enter: 확인 / Esc: 취소)")
        self.result = None
        h, w = img_bgr.shape[:2]
        sw, sh = self.winfo_screenwidth() * 0.9, self.winfo_screenheight() * 0.85
        self.scale = min(1.0, sw / w, sh / h)
        disp = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
        if self.scale < 1:
            disp = disp.resize((int(w * self.scale), int(h * self.scale)), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(disp)
        self.cv = tk.Canvas(self, width=disp.width, height=disp.height, cursor="crosshair", highlightthickness=0)
        self.cv.pack()
        self.cv.create_image(0, 0, image=self.photo, anchor="nw")
        self.info = ttk.Label(self, text="드래그해서 선택")
        self.info.pack(fill="x")
        self.rect = None
        self.start = None
        if initial:
            x, y, rw, rh = [v * self.scale for v in initial]
            self.rect = self.cv.create_rectangle(x, y, x + rw, y + rh, outline="red", width=2)
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._drag)
        self.cv.bind("<ButtonRelease-1>", self._release)
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.attributes("-topmost", True)
        self.grab_set()
        self.focus_force()

    def _press(self, e):
        self.start = (e.x, e.y)
        if self.rect:
            self.cv.delete(self.rect)
        self.rect = self.cv.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=2)

    def _drag(self, e):
        if self.start:
            self.cv.coords(self.rect, *self.start, e.x, e.y)
            x, y, w, h = self._coords()
            self.info.config(text=f"x={x} y={y}  {w}×{h}")

    def _release(self, e):
        self._drag(e)

    def _coords(self):
        x1, y1, x2, y2 = self.cv.coords(self.rect)
        x1, x2 = sorted((x1, x2))
        y1, y2 = sorted((y1, y2))
        s = self.scale
        return int(x1 / s), int(y1 / s), max(1, int((x2 - x1) / s)), max(1, int((y2 - y1) / s))

    def _ok(self):
        if self.rect:
            x, y, w, h = self._coords()
            if w >= 4 and h >= 4:
                self.result = (x, y, w, h)
        self.destroy()


class PointPicker(tk.Toplevel):
    """대상 창 캡처 위에서 클릭으로 좌표 선택 (대상 창 내부 좌표). count=2면 시작점→끝점."""

    def __init__(self, master, img_bgr, count=1, found=None, initial=None, title="클릭할 위치를 선택하세요"):
        super().__init__(master)
        self.title(title + "  (Esc: 취소)")
        self.count, self.points, self.result = count, [], None
        h, w = img_bgr.shape[:2]
        sw, sh = self.winfo_screenwidth() * 0.9, self.winfo_screenheight() * 0.8
        self.scale = min(1.0, sw / w, sh / h)
        disp = Image.fromarray(cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB))
        if self.scale < 1:
            disp = disp.resize((int(w * self.scale), int(h * self.scale)), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(disp)
        self.cv = tk.Canvas(self, width=disp.width, height=disp.height, cursor="crosshair", highlightthickness=0)
        self.cv.pack()
        self.cv.create_image(0, 0, image=self.photo, anchor="nw")
        sc = self.scale
        if found:  # 찾은 이미지 위치 (파란 상자 + 중심)
            fx, fy, fw, fh, cx, cy = found
            self.cv.create_rectangle(fx * sc, fy * sc, (fx + fw) * sc, (fy + fh) * sc, outline="#0a84ff", width=2)
            self._cross(cx, cy, "#0a84ff")
        if initial:
            self._cross(*initial, "#ff9f0a")
        self.hline = self.cv.create_line(0, 0, 0, 0, fill="#ff3b30", dash=(3, 3))
        self.vline = self.cv.create_line(0, 0, 0, 0, fill="#ff3b30", dash=(3, 3))
        guide = "시작점을 클릭한 뒤 끝점을 클릭하세요" if count == 2 else "원하는 위치를 클릭하세요"
        legend = "  파랑=찾은 이미지 중심" if found else ""
        legend += "  주황=현재 값" if initial else ""
        self.info = ttk.Label(self, text=f"{guide}  — 좌표는 대상 창 내부 기준 (왼쪽 위 = 0,0){legend}")
        self.info.pack(fill="x", padx=6, pady=3)
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<Button-1>", self._click)
        self.bind("<Escape>", lambda e: self.destroy())
        self.attributes("-topmost", True)
        self.grab_set()
        self.focus_force()

    def _cross(self, x, y, color):
        x, y = x * self.scale, y * self.scale
        self.cv.create_line(x - 10, y, x + 11, y, fill=color, width=2)
        self.cv.create_line(x, y - 10, x, y + 11, fill=color, width=2)

    def _xy(self, e):
        return int(e.x / self.scale), int(e.y / self.scale)

    def _motion(self, e):
        W, H = int(self.cv["width"]), int(self.cv["height"])
        self.cv.coords(self.hline, 0, e.y, W, e.y)
        self.cv.coords(self.vline, e.x, 0, e.x, H)
        x, y = self._xy(e)
        self.title(f"x={x}, y={y}  (대상 창 내부 좌표)  — Esc: 취소")

    def _click(self, e):
        x, y = self._xy(e)
        self.points.append((x, y))
        self._cross(x, y, "#ff3b30")
        if len(self.points) == 2:
            (x1, y1), (x2, y2) = self.points
            self.cv.create_line(x1 * self.scale, y1 * self.scale, x2 * self.scale, y2 * self.scale,
                                fill="#ff3b30", width=2, arrow="last")
        if len(self.points) >= self.count:
            self.result = self.points
            self.after(250, self.destroy)


class FormDialog(tk.Toplevel):
    """fields: [(key, label, kind, extra)] kind: int/float/str/bool/choice/key/image"""

    def __init__(self, master, title, data, fields, extra_buttons=()):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.data = dict(data)
        self.result = None
        self.vars = {}
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill="both", expand=True)
        for r, (key, label, kind, extra) in enumerate(fields):
            ttk.Label(frm, text=label).grid(row=r, column=0, sticky="w", pady=3, padx=(0, 8))
            val = self.data.get(key)
            if kind == "bool":
                v = tk.BooleanVar(value=bool(val))
                ttk.Checkbutton(frm, variable=v).grid(row=r, column=1, sticky="w")
            elif kind == "choice":  # extra: [(value, label)]
                labels = [l for _, l in extra]
                v = tk.StringVar(value=dict(extra).get(val, labels[0]))
                ttk.Combobox(frm, textvariable=v, values=labels, state="readonly", width=22).grid(row=r, column=1, sticky="w")
            elif kind == "key":
                v = tk.StringVar(value=self.data.get("keyname", ""))
                b = ttk.Button(frm, textvariable=v, width=22)
                b.configure(command=lambda v=v: self._capture_key(v))
                b.grid(row=r, column=1, sticky="w")
            elif kind == "multiline":
                txt = tk.Text(frm, width=34, height=6, wrap="word", font=("맑은 고딕", 10), undo=True)
                txt.insert("1.0", val or "")
                txt.grid(row=r, column=1, sticky="w")
                txt.focus_set()
                v = txt
            elif kind == "float":
                v = tk.DoubleVar(value=val)
                row = ttk.Frame(frm)
                row.grid(row=r, column=1, sticky="w")
                lbl = ttk.Label(row, width=5)
                ttk.Scale(row, from_=0.5, to=1.0, variable=v, length=160,
                          command=lambda _=None, v=v, l=lbl: l.config(text=f"{v.get():.2f}")).pack(side="left")
                lbl.pack(side="left")
                lbl.config(text=f"{val:.2f}")
            else:
                v = tk.StringVar(value="" if val is None else str(val))
                ttk.Entry(frm, textvariable=v, width=25).grid(row=r, column=1, sticky="w")
            self.vars[key] = (v, kind, extra)
        bf = ttk.Frame(frm)
        bf.grid(row=len(fields), column=0, columnspan=2, pady=(10, 0), sticky="e")
        for text, cmd in extra_buttons:
            ttk.Button(bf, text=text, command=lambda c=cmd: c(self)).pack(side="left", padx=2)
        ttk.Button(bf, text="확인", command=self._ok).pack(side="left", padx=2)
        ttk.Button(bf, text="취소", command=self.destroy).pack(side="left", padx=2)
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()

    def set_value(self, key, value):
        v, kind, extra = self.vars[key]
        if kind == "choice":
            v.set(dict(extra)[value])
        else:
            v.set(str(value))

    def _capture_key(self, var):
        var.set("키를 누르세요…")

        def on_key(e):
            self.unbind("<KeyPress>")
            self.data["vk"] = e.keycode
            self.data["keyname"] = vk_name(e.keycode)
            var.set(self.data["keyname"])
            return "break"

        self.focus_force()
        self.bind("<KeyPress>", on_key)

    def collect(self):
        out = dict(self.data)
        for key, (v, kind, extra) in self.vars.items():
            if kind == "key":
                continue
            if kind == "multiline":
                out[key] = v.get("1.0", "end-1c")
                continue
            raw = v.get()
            if kind == "int":
                out[key] = int(str(raw).strip() or 0)
            elif kind == "float":
                out[key] = round(float(raw), 2)
            elif kind == "choice":
                out[key] = {l: val for val, l in extra}[raw]
            else:
                out[key] = raw
        return out

    def _ok(self):
        try:
            self.result = self.collect()
        except ValueError:
            messagebox.showerror("입력 오류", "숫자 칸에 숫자를 입력하세요.", parent=self)
            return
        self.destroy()


POS_CHOICE = [("found", "찾은 이미지 중심 기준"), ("fixed", "대상 창 내부 좌표")]
ACTION_FIELDS = {
    "click": [("button", "버튼", "choice", [("left", "왼쪽"), ("right", "오른쪽"), ("middle", "가운데")]),
              ("clicks", "클릭", "choice", [(1, "한 번"), (2, "더블클릭")]),
              ("pos", "좌표 기준", "choice", POS_CHOICE), ("x", "X", "int", None), ("y", "Y", "int", None),
              ("jitter", "랜덤 오차(px)", "int", None)],
    "drag": [("pos", "시작 좌표 기준", "choice", POS_CHOICE), ("x", "시작 X", "int", None), ("y", "시작 Y", "int", None),
             ("x2", "이동 X(+/-)", "int", None), ("y2", "이동 Y(+/-)", "int", None), ("duration", "이동 시간(ms)", "int", None)],
    "key": [("vk", "키", "key", None), ("ctrl", "Ctrl", "bool", None), ("shift", "Shift", "bool", None),
            ("alt", "Alt", "bool", None), ("hold", "누르는 시간(ms)", "int", None)],
    "text": [("text", "문자열\n(Enter=줄바꿈)", "multiline", None)],
    "scroll": [("pos", "좌표 기준", "choice", POS_CHOICE), ("x", "X", "int", None), ("y", "Y", "int", None),
               ("amount", "휠(+위 / -아래)", "int", None)],
    "delay": [("ms", "대기(ms)", "int", None), ("rand", "랜덤 추가(ms)", "int", None)],
    "toggle": [("target", "이미지 이름", "image", None), ("enable", "켜기(체크)/끄기", "bool", None)],
    "beep": [],
    "stop": [],
}
COMMON_FIELDS = [("repeat", "반복 횟수", "int", None), ("after", "실행 후 대기(ms)", "int", None)]
FAIL_FIELDS = [("fail_wait", "못 찾음 판정 시간(ms)", "int", None),
               ("fail_after", "못 찾음 액션 후", "choice", [("continue", "다음 이미지 계속 검색"),
                                                         ("restart", "처음 이미지부터 다시 검색")])]


class Highlighter(tk.Toplevel):
    """창 위에 반투명 색을 덮어 강조 (클릭은 통과)."""

    def __init__(self, master):
        super().__init__(master)
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.35)
        self.withdraw()
        self.update_idletasks()
        self.hwnd = win32.root_of(self.winfo_id())
        win32.make_click_through(self.hwnd)

    def show(self, rect, color):
        x, y, w, h = rect
        self.configure(bg=color)
        self.geometry(f"{max(w, 1)}x{max(h, 1)}+{x}+{y}")
        self.deiconify()
        self.lift()

    def hide(self):
        self.withdraw()


# ====================================================================== 메인 창
class App(tk.Tk):
    def __init__(self, passcode=False):
        self.passcode = passcode
        super().__init__()
        self.title("AutoSight" + ("" if win32.is_admin() else "  (관리자 권한 아님)"))
        self.minsize(820, 560)
        self.cfg = Settings()
        if self.cfg["geometry"]:
            self.geometry(self.cfg["geometry"])
        self.store = ScriptStore()
        self.name = None
        self.script = None
        self.engine = None
        self.logq = queue.Queue()
        self.preview_photo = None

        self._build()
        self.cmdq = queue.Queue()  # 단축키 스레드 → UI 스레드
        self.hotkeys = win32.HotkeyManager(self.cmdq.put)
        self._apply_hotkeys()
        names = self.store.list() or [self.store.create("기본")]
        self.load_script(self.cfg["script"] if self.cfg["script"] in names else names[0])
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(100, self._pump_log)

    # ---------------------------------------------------------------- UI 구성
    def _build(self):
        style = ttk.Style(self)
        style.configure("Start.TButton", font=("맑은 고딕", 12, "bold"), foreground="#1a7f37")
        style.configure("Stop.TButton", font=("맑은 고딕", 12, "bold"), foreground="#cf222e")

        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Label(top, text="스크립트").pack(side="left")
        self.script_var = tk.StringVar()
        self.script_cb = ttk.Combobox(top, textvariable=self.script_var, state="readonly", width=22)
        self.script_cb.pack(side="left", padx=4)
        self.script_cb.bind("<<ComboboxSelected>>", lambda e: self.load_script(self.script_var.get()))
        mb = ttk.Menubutton(top, text="관리")
        m = tk.Menu(mb, tearoff=0)
        m.add_command(label="새 스크립트", command=self.new_script)
        m.add_command(label="복사", command=self.copy_script)
        m.add_command(label="이름 변경", command=self.rename_script)
        m.add_command(label="삭제", command=self.delete_script)
        m.add_separator()
        m.add_command(label="스크립트 폴더 열기", command=lambda: os.startfile(self.store.path(self.name)))
        if self.passcode:
            m.add_separator()
            m.add_command(label="이 PC에서 passcode 기억 지우기", command=self.forget_passcode)
        mb["menu"] = m
        mb.pack(side="left")

        help_button(top, "mode").pack(side="right")
        self.speed_var = tk.StringVar(value=self.cfg["speed"])
        cb = ttk.Combobox(top, textvariable=self.speed_var, values=list(SPEEDS), state="readonly", width=8)
        cb.pack(side="right", padx=(2, 6))
        cb.bind("<<ComboboxSelected>>", lambda e: self._save_cfg("speed", self.speed_var))
        ttk.Label(top, text="인식속도").pack(side="right")
        self.input_var = tk.StringVar(value=self.cfg["input"])
        cb = ttk.Combobox(top, textvariable=self.input_var, values=["비활성", "활성"], state="readonly", width=6)
        cb.pack(side="right", padx=(2, 6))
        cb.bind("<<ComboboxSelected>>", lambda e: self._save_cfg("input", self.input_var))
        ttk.Label(top, text="입력").pack(side="right")
        self.capture_var = tk.StringVar(value=self.cfg["capture"])
        cb = ttk.Combobox(top, textvariable=self.capture_var, values=["비활성", "활성"], state="readonly", width=6)
        cb.pack(side="right", padx=(2, 6))
        cb.bind("<<ComboboxSelected>>", lambda e: self._save_cfg("capture", self.capture_var))
        ttk.Label(top, text="인식").pack(side="right")

        tgt = ttk.LabelFrame(self, text="인식 대상 창", padding=(8, 4))
        tgt.pack(fill="x", padx=8)
        self.target_lbl = ttk.Label(tgt, text="(설정 안 됨)", width=50)
        self.target_lbl.pack(side="left")
        ttk.Button(tgt, text="설정", command=self.pick_window).pack(side="left", padx=4)
        ttk.Button(tgt, text="확인", command=self.check_target).pack(side="left")
        self.hide_var = tk.BooleanVar()
        ttk.Checkbutton(tgt, text="창 숨기기", variable=self.hide_var,
                        command=lambda: self._set_script("hide_window", self.hide_var.get())).pack(side="left", padx=6)
        self.contains_var = tk.BooleanVar()
        ttk.Checkbutton(tgt, text="제목 일부 일치", variable=self.contains_var,
                        command=self._set_match).pack(side="left")
        help_button(tgt, "target").pack(side="right")

        sz = ttk.Frame(self, padding=(16, 2))
        sz.pack(fill="x", padx=8)
        ttk.Label(sz, text="창 크기 (내부)").pack(side="left")
        self.size_w = tk.StringVar()
        self.size_h = tk.StringVar()
        ttk.Entry(sz, textvariable=self.size_w, width=6, justify="right").pack(side="left", padx=(6, 2))
        ttk.Label(sz, text="×").pack(side="left")
        ttk.Entry(sz, textvariable=self.size_h, width=6, justify="right").pack(side="left", padx=2)
        ttk.Button(sz, text="현재 크기", command=self.read_window_size).pack(side="left", padx=(6, 2))
        ttk.Button(sz, text="적용", command=self.apply_window_size).pack(side="left")
        self.size_auto = tk.BooleanVar()
        ttk.Checkbutton(sz, text="START 시 자동으로 이 크기로 맞춤", variable=self.size_auto,
                        command=self._save_size).pack(side="left", padx=8)
        self.size_lbl = ttk.Label(sz, text="", foreground="#666")
        self.size_lbl.pack(side="left")

        mid = ttk.PanedWindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, padx=8, pady=6)

        # 이미지 목록
        left = ttk.LabelFrame(mid, text="이미지 (위쪽이 우선)", padding=4)
        mid.add(left, weight=1)
        bar = ttk.Frame(left)
        bar.pack(fill="x")
        ttk.Button(bar, text="추가", command=self.add_image).pack(side="left")
        ttk.Button(bar, text="▲", width=3, command=lambda: self.move_image(-1)).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="▼", width=3, command=lambda: self.move_image(1)).pack(side="left")
        ttk.Button(bar, text="테스트", command=self.test_image).pack(side="left", padx=6)
        ttk.Button(bar, text="삭제", command=self.delete_image).pack(side="left")
        help_button(bar, "images").pack(side="right")
        self.img_tree = ttk.Treeview(left, columns=("on", "name", "acc", "act"), show="headings", selectmode="browse")
        for c, t, w in (("on", "사용", 40), ("name", "이름", 150), ("acc", "정확도", 60), ("act", "액션", 50)):
            self.img_tree.heading(c, text=t)
            self.img_tree.column(c, width=w, anchor="center" if c != "name" else "w", stretch=c == "name")
        self.img_tree.pack(fill="both", expand=True, pady=4)
        self.img_tree.bind("<<TreeviewSelect>>", lambda e: self._refresh_actions())
        self.img_tree.bind("<Button-3>", self._image_menu)
        self.img_tree.bind("<Double-1>", lambda e: self.edit_image())
        self.img_tree.bind("<Button-1>", self._toggle_click, add="+")

        # 미리보기 + 액션
        right = ttk.Frame(mid)
        mid.add(right, weight=1)
        pv = ttk.LabelFrame(right, text="미리보기", padding=4)
        pv.pack(fill="x")
        self.preview = ttk.Label(pv, anchor="center")
        self.preview.pack(fill="x", ipady=4)
        act = ttk.LabelFrame(right, text="액션", padding=4)
        act.pack(fill="both", expand=True, pady=(6, 0))
        self.act_key = tk.StringVar(value="actions")
        mode = ttk.Frame(act)
        mode.pack(fill="x", pady=(0, 4))
        for val, label in (("actions", "찾았을 때"), ("fail_actions", "못 찾았을 때")):
            ttk.Radiobutton(mode, text=label, value=val, variable=self.act_key,
                            command=self._refresh_actions).pack(side="left", padx=(0, 10))
        self.fail_lbl = ttk.Label(mode, text="", foreground="#c0392b", cursor="hand2")
        self.fail_lbl.pack(side="left")
        self.fail_lbl.bind("<Button-1>", lambda e: self.edit_fail_settings())
        bar = ttk.Frame(act)
        bar.pack(fill="x")
        amb = ttk.Menubutton(bar, text="추가")
        am = tk.Menu(amb, tearoff=0)
        for k, label in ACTION_LABELS.items():
            am.add_command(label=label, command=lambda k=k: self.add_action(k))
        amb["menu"] = am
        amb.pack(side="left")
        ttk.Button(bar, text="▲", width=3, command=lambda: self.move_action(-1)).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="▼", width=3, command=lambda: self.move_action(1)).pack(side="left")
        ttk.Button(bar, text="삭제", command=self.delete_action).pack(side="left", padx=6)
        help_button(bar, "actions").pack(side="right")
        self.act_tree = ttk.Treeview(act, columns=("n", "desc"), show="headings", selectmode="browse")
        self.act_tree.heading("n", text="#")
        self.act_tree.heading("desc", text="동작")
        self.act_tree.column("n", width=30, anchor="center", stretch=False)
        self.act_tree.pack(fill="both", expand=True, pady=4)
        self.act_tree.bind("<Double-1>", lambda e: self.edit_action())
        self.act_tree.bind("<Button-3>", self._action_menu)

        # 하단: START/STOP + 로그
        bot = ttk.Frame(self, padding=(8, 0, 8, 8))
        bot.pack(fill="x")
        self.start_btn = ttk.Button(bot, text="START", style="Start.TButton", command=self.start)
        self.start_btn.pack(side="left", ipadx=10, ipady=4)
        self.start_key_btn = ttk.Button(bot, width=6, command=lambda: self.change_hotkey("start_vk"))
        self.start_key_btn.pack(side="left", padx=(2, 10))
        self.stop_btn = ttk.Button(bot, text="STOP", style="Stop.TButton", command=self.stop, state="disabled")
        self.stop_btn.pack(side="left", ipadx=10, ipady=4)
        self.stop_key_btn = ttk.Button(bot, width=6, command=lambda: self.change_hotkey("stop_vk"))
        self.stop_key_btn.pack(side="left", padx=2)
        self.status = ttk.Label(bot, text="대기", foreground="#666")
        self.status.pack(side="left", padx=12)
        self.log_box = tk.Text(self, height=7, state="disabled", bg="#1e1e1e", fg="#d4d4d4",
                               font=("Consolas", 9), relief="flat")
        self.log_box.pack(fill="x", padx=8, pady=(0, 8))

    # ---------------------------------------------------------------- 공통
    def log(self, msg):
        self.logq.put(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def _pump_log(self):
        while not self.cmdq.empty():
            cmd = self.cmdq.get()
            {"start": self.start, "stop": self.stop, "finished": self._on_engine_finish}[cmd]()
        lines = []
        while not self.logq.empty():
            lines.append(self.logq.get())
        if lines:
            self.log_box.config(state="normal")
            self.log_box.insert("end", "\n".join(lines) + "\n")
            n = int(self.log_box.index("end").split(".")[0])
            if n > 500:
                self.log_box.delete("1.0", f"{n - 500}.0")
            self.log_box.see("end")
            self.log_box.config(state="disabled")
        self.after(100, self._pump_log)

    def _save_cfg(self, key, var):
        self.cfg[key] = var.get()

    def save(self):
        self.store.save(self.name, self.script)

    def _set_script(self, key, value):
        self.script[key] = value
        self.save()

    def _set_match(self):
        self.script["target"]["match"] = "contains" if self.contains_var.get() else "exact"
        self.save()

    def _running(self):
        if self.engine and self.engine.is_alive():
            messagebox.showwarning("실행 중", "먼저 STOP 하세요.")
            return True
        return False

    def target_hwnd(self, quiet=False):
        t = self.script["target"]
        h = win32.find_window(t["title"], t.get("cls", ""), t.get("match", "exact"))
        if not h and not quiet:
            messagebox.showwarning("대상 창", "대상 창을 찾을 수 없습니다. '설정'으로 창을 지정하세요.")
        return h

    def grab(self):
        h = self.target_hwnd()
        if not h:
            return None, None
        img = win32.capture(h, self.capture_var.get() == "비활성")
        if img is None:
            messagebox.showwarning("캡처 실패", "대상 창을 캡처하지 못했습니다.\n최소화 상태인지 확인하거나 인식 방식을 바꿔 보세요.")
        return h, img

    # ---------------------------------------------------------------- 스크립트
    def load_script(self, name):
        if self.engine and self.engine.is_alive():
            self.script_var.set(self.name)
            return
        self.name = name
        self.script = self.store.load(name)
        self.cfg["script"] = name
        self.script_cb["values"] = self.store.list()
        self.script_var.set(name)
        self.hide_var.set(self.script.get("hide_window", False))
        self.contains_var.set(self.script["target"].get("match") == "contains")
        ws = self.script["window_size"]
        self.size_w.set(ws["w"] or "")
        self.size_h.set(ws["h"] or "")
        self.size_auto.set(ws["auto"])
        self._refresh_target()
        self._refresh_images()

    def new_script(self):
        if self._running():
            return
        n = simpledialog.askstring("새 스크립트", "이름:", parent=self)
        if n:
            self.load_script(self.store.create(n))

    def copy_script(self):
        if self._running():
            return
        n = simpledialog.askstring("스크립트 복사", "새 이름:", initialvalue=self.name + " 복사", parent=self)
        if n:
            self.load_script(self.store.copy(self.name, n))

    def rename_script(self):
        if self._running():
            return
        n = simpledialog.askstring("이름 변경", "새 이름:", initialvalue=self.name, parent=self)
        if n and n != self.name:
            self.load_script(self.store.rename(self.name, n))

    def delete_script(self):
        if self._running():
            return
        if not messagebox.askyesno("삭제", f"'{self.name}' 스크립트와 이미지를 모두 삭제할까요?"):
            return
        self.store.delete(self.name)
        names = self.store.list() or [self.store.create("기본")]
        self.load_script(names[0])

    # ---------------------------------------------------------------- 대상 창
    def _refresh_target(self):
        t = self.script["target"]
        self.target_lbl.config(text=f"{t['title']}  [{t['cls']}]" if t["title"] else "(설정 안 됨)")

    def _size_values(self):
        try:
            w, h = int(self.size_w.get()), int(self.size_h.get())
        except ValueError:
            return None
        return (w, h) if w >= 50 and h >= 50 else None

    def _save_size(self):
        v = self._size_values()
        if self.size_auto.get() and not v:
            self.size_auto.set(False)
            messagebox.showwarning("창 크기", "가로·세로 크기(50 이상)를 먼저 입력하세요.")
        w, h = v or (0, 0)
        self.script["window_size"] = {"w": w, "h": h, "auto": self.size_auto.get()}
        self.save()

    def read_window_size(self):
        h = self.target_hwnd()
        if not h:
            return
        w, hh = win32.client_size(h)
        self.size_w.set(w)
        self.size_h.set(hh)
        self.size_lbl.config(text=f"현재 {w}×{hh}")

    def apply_window_size(self):
        v = self._size_values()
        if not v:
            return messagebox.showwarning("창 크기", "가로·세로 크기(50 이상)를 숫자로 입력하세요.")
        h = self.target_hwnd()
        if not h:
            return
        self._save_size()
        got = win32.set_client_size(h, *v)
        self.size_lbl.config(text=f"현재 {got[0]}×{got[1]}")
        if got != v:
            self.log(f"[경고] 창 크기 조정 결과 {got[0]}×{got[1]} — 이 프로그램은 크기 변경을 제한할 수 있습니다.")
        else:
            self.log(f"대상 창 크기 → {v[0]}×{v[1]}")
        self.flash_window(h)

    def pick_window(self):
        if self._running():
            return
        self.withdraw()
        tip = tk.Toplevel()
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        msg = tk.Label(tip, text="  대상 창의 가운데를 클릭하세요  (ESC: 취소)  ", padx=12, pady=8,
                       bg="#fff3b0", font=("맑은 고딕", 10), justify="left")
        msg.pack()
        tip.geometry(f"+{self.winfo_screenwidth() // 2 - 200}+40")
        hl = Highlighter(self)
        tip.update_idletasks()
        win32.make_click_through(win32.root_of(tip.winfo_id()))
        own = {hl.hwnd, win32.root_of(tip.winfo_id()), self._own_root()}
        state = {"down": False, "hover": None}

        def finish(hwnd):
            hl.destroy()
            tip.destroy()
            self.deiconify()
            if hwnd:
                title, cls = win32.get_title(hwnd), win32.get_class(hwnd)
                if not title:
                    messagebox.showwarning("대상 창", "제목이 없는 창은 지정할 수 없습니다. 다른 위치를 클릭해 보세요.")
                    return
                self.script["target"].update(title=title, cls=cls)
                self.save()
                self._refresh_target()
                self.log(f"대상 창 설정: {title}")
                self.flash_window(hwnd)

        def poll():
            if win32.esc_down():
                return finish(None)
            h = win32.window_at_cursor()
            if h in own:
                h = None
            if h != state["hover"]:  # 마우스 아래 창이 바뀌면 강조 위치/색 갱신
                state["hover"] = h
                if h:
                    title = win32.get_title(h)
                    hl.show(win32.window_rect(h), "#ff3b30" if title else "#8e8e93")
                    msg.config(text=f"  대상 창의 가운데를 클릭하세요  (ESC: 취소)\n  ▶ {title or '(제목 없음 — 지정 불가)'}"
                                    f"  [{win32.get_class(h)}]")
                else:
                    hl.hide()
            if win32.lbutton_down():
                state["down"] = True
            elif state["down"]:
                return finish(h)
            self.after(30, poll)

        self.after(300, poll)

    def flash_window(self, hwnd, color="#34c759", times=3):
        """지정된 대상 창을 색으로 몇 번 깜빡여 보여줌."""
        if not win32.is_window(hwnd) or win32.is_minimized(hwnd):
            return
        hl = Highlighter(self)
        rect = win32.window_rect(hwnd)

        def blink(n):
            if n >= times * 2:
                return hl.destroy()
            hl.show(rect, color) if n % 2 == 0 else hl.hide()
            self.after(300 if n % 2 == 0 else 150, blink, n + 1)

        blink(0)

    def check_target(self):
        h = self.target_hwnd()
        if not h:
            return
        if win32.is_minimized(h):
            return messagebox.showinfo("대상 창", "대상 창이 최소화되어 있습니다.")
        self.flash_window(h)

    def _own_root(self):
        return win32.GetAncestor(self.winfo_id(), win32.GA_ROOT)

    # ---------------------------------------------------------------- 이미지
    def sel_image(self):
        s = self.img_tree.selection()
        if not s:
            return None
        return next((i for i in self.script["images"] if i["id"] == s[0]), None)

    def _refresh_images(self, select=None):
        cur = select or (self.img_tree.selection() or [None])[0]
        self.img_tree.delete(*self.img_tree.get_children())
        for img in self.script["images"]:
            n = str(len(img["actions"])) + (f" / ✗{len(img['fail_actions'])}" if img["fail_actions"] else "")
            self.img_tree.insert("", "end", iid=img["id"], values=(
                "✔" if img["enabled"] else "", img["name"], f"{img['threshold']:.2f}", n))
        if cur and self.img_tree.exists(cur):
            self.img_tree.selection_set(cur)
            self.img_tree.see(cur)
        self._refresh_actions()

    def _toggle_click(self, e):
        if self.img_tree.identify_column(e.x) == "#1":
            row = self.img_tree.identify_row(e.y)
            img = next((i for i in self.script["images"] if i["id"] == row), None)
            if img:
                img["enabled"] = not img["enabled"]
                self.save()
                self._refresh_images(row)

    def add_image(self):
        h, shot = self.grab()
        if shot is None:
            return
        dlg = RegionSelector(self, shot)
        self.wait_window(dlg)
        if not dlg.result:
            return
        x, y, w, hh = dlg.result
        n = len(self.script["images"]) + 1
        name = simpledialog.askstring("이미지 이름", "이름:", initialvalue=f"이미지{n}", parent=self)
        if not name:
            return
        img = new_image(name, "")
        img["file"] = f"{img['id']}.png"
        imwrite(os.path.join(self.store.image_dir(self.name), img["file"]), shot[y:y + hh, x:x + w])
        self.script["images"].append(img)
        self.save()
        self._refresh_images(img["id"])
        self.log(f"이미지 추가: {name} ({w}×{hh})")

    def recapture_image(self):
        img = self.sel_image()
        if not img:
            return
        _, shot = self.grab()
        if shot is None:
            return
        dlg = RegionSelector(self, shot)
        self.wait_window(dlg)
        if dlg.result:
            x, y, w, h = dlg.result
            imwrite(os.path.join(self.store.image_dir(self.name), img["file"]), shot[y:y + h, x:x + w])
            self._refresh_actions()

    def set_region(self, img=None):
        img = img or self.sel_image()
        if not img:
            return
        _, shot = self.grab()
        if shot is None:
            return
        dlg = RegionSelector(self, shot, "인식할 영역(범위)을 드래그하세요", img["region"])
        self.wait_window(dlg)
        if dlg.result:
            img["region"] = list(dlg.result)
            self.save()
            self.log(f"'{img['name']}' 인식 영역: {img['region']}")

    def clear_region(self, img=None):
        img = img or self.sel_image()
        if img:
            img["region"] = None
            self.save()
            self.log(f"'{img['name']}' 인식 영역: 창 전체")

    def edit_image(self):
        img = self.sel_image()
        if not img:
            return
        fields = [("name", "이름", "str", None),
                  ("threshold", "정확도 (높을수록 엄격)", "float", None),
                  ("grayscale", "흑백으로 비교", "bool", None),
                  ("after", "찾은 후", "choice", [("restart", "처음 이미지부터 다시 검색"),
                                                  ("continue", "다음 이미지 계속 검색")]),
                  ("cooldown", "재인식 대기(ms)", "int", None),
                  ("max_runs", "최대 실행 횟수(0=무제한)", "int", None)] + FAIL_FIELDS
        region = "창 전체" if not img["region"] else "x={} y={} {}×{}".format(*img["region"])
        dlg = FormDialog(self, f"이미지 설정 — 인식 영역: {region}", img, fields, extra_buttons=[
            ("영역 지정", lambda d: (d.destroy(), self.set_region(img))),
            ("영역 해제", lambda d: (self.clear_region(img), d.title("이미지 설정 — 인식 영역: 창 전체"))),
            ("테스트", lambda d: self.test_image(d.collect()))])
        self.wait_window(dlg)
        if dlg.result:
            old = img["name"]
            img.update(dlg.result)
            if old != img["name"]:  # 다른 이미지의 켜기/끄기 액션 이름도 갱신
                for other in self.script["images"]:
                    for a in other["actions"] + other["fail_actions"]:
                        if a["type"] == "toggle" and a["target"] == old:
                            a["target"] = img["name"]
            self.save()
            self._refresh_images(img["id"])

    def move_image(self, d):
        img = self.sel_image()
        if not img:
            return
        L = self.script["images"]
        i = L.index(img)
        j = i + d
        if 0 <= j < len(L):
            L[i], L[j] = L[j], L[i]
            self.save()
            self._refresh_images(img["id"])

    def delete_image(self):
        img = self.sel_image()
        if not img or not messagebox.askyesno("삭제", f"'{img['name']}' 이미지를 삭제할까요?"):
            return
        self.script["images"].remove(img)
        try:
            os.remove(os.path.join(self.store.image_dir(self.name), img["file"]))
        except OSError:
            pass
        self.save()
        self._refresh_images()

    def test_image(self, img=None):
        img = img or self.sel_image()
        if not img:
            return
        tmpl = imread(os.path.join(self.store.image_dir(self.name), img["file"]))
        if tmpl is None:
            return messagebox.showerror("테스트", "이미지 파일이 없습니다.")
        _, shot = self.grab()
        if shot is None:
            return
        score, cx, cy, lx, ly = match(shot, tmpl, img["region"], img["grayscale"])
        ok = score >= img["threshold"]
        vis = shot.copy()
        th, tw = tmpl.shape[:2]
        if img["region"]:
            x, y, w, h = img["region"]
            cv2.rectangle(vis, (x, y), (x + w, y + h), (255, 160, 0), 2)
        cv2.rectangle(vis, (lx, ly), (lx + tw, ly + th), (0, 200, 0) if ok else (0, 0, 255), 3)
        cv2.drawMarker(vis, (cx, cy), (0, 255, 255), cv2.MARKER_CROSS, 16, 2)
        msg = f"{'찾음' if ok else '못 찾음'} — 일치도 {score:.3f} / 기준 {img['threshold']:.2f}  위치 {cx},{cy}"
        self.log(f"테스트 '{img['name']}': {msg}")
        win = RegionSelector(self, vis, msg)
        win.cv.unbind("<ButtonPress-1>")

    def _image_menu(self, e):
        row = self.img_tree.identify_row(e.y)
        if not row:
            return
        self.img_tree.selection_set(row)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="세부 설정…", command=self.edit_image)
        m.add_command(label="인식 영역 지정…", command=self.set_region)
        m.add_command(label="인식 영역 해제(창 전체)", command=self.clear_region)
        m.add_command(label="이미지 다시 캡처…", command=self.recapture_image)
        m.add_command(label="테스트", command=self.test_image)
        m.add_separator()
        m.add_command(label="삭제", command=self.delete_image)
        m.tk_popup(e.x_root, e.y_root)

    # ---------------------------------------------------------------- 액션
    def _refresh_actions(self, select_index=None):
        self.act_tree.delete(*self.act_tree.get_children())
        img = self.sel_image()
        fail = self.act_key.get() == "fail_actions"
        self.fail_lbl.config(text=f"{img['fail_wait']}ms 지나면 실행 ✎" if fail and img else "")
        if not img:
            self.preview.config(image="", text="이미지를 선택하세요")
            return
        for i, a in enumerate(img[self.act_key.get()]):
            self.act_tree.insert("", "end", iid=str(i), values=(i + 1, describe_action(a)))
        if select_index is not None and self.act_tree.exists(str(select_index)):
            self.act_tree.selection_set(str(select_index))
        t = imread(os.path.join(self.store.image_dir(self.name), img["file"]))
        if t is None:
            self.preview.config(image="", text="(파일 없음)")
            return
        p = Image.fromarray(cv2.cvtColor(t, cv2.COLOR_BGR2RGB))
        p.thumbnail((360, 160))
        self.preview_photo = ImageTk.PhotoImage(p)
        self.preview.config(image=self.preview_photo, text="")

    def edit_fail_settings(self):
        img = self.sel_image()
        if not img:
            return
        dlg = FormDialog(self, f"'{img['name']}' 못 찾았을 때", img, FAIL_FIELDS)
        self.wait_window(dlg)
        if dlg.result:
            img.update(dlg.result)
            self.save()
            self._refresh_actions()

    def sel_action(self):
        img = self.sel_image()
        s = self.act_tree.selection()
        if not img or not s:
            return img, None
        return img, int(s[0])

    def _action_dialog(self, a):
        fields = list(ACTION_FIELDS[a["type"]])
        names = [(i["name"], i["name"]) for i in self.script["images"]] or [("", "(없음)")]
        fields = [(k, l, "choice", names) if kind == "image" else (k, l, kind, x) for k, l, kind, x in fields]
        if a["type"] not in ("stop",):
            fields += COMMON_FIELDS
        extra = [("화면에서 좌표 선택", self._pick_point)] if a["type"] in ("click", "drag", "scroll") else []
        dlg = FormDialog(self, ACTION_LABELS[a["type"]], a, fields, extra_buttons=extra)
        self.wait_window(dlg)
        return dlg.result

    def _pick_point(self, dlg):
        """대상 창 화면을 띄워 클릭한 위치로 X/Y(드래그는 끝점까지)를 채움."""
        try:
            cur = dlg.collect()
        except ValueError:
            cur = dict(dlg.data)
        _, shot = self.grab()
        if shot is None:
            return
        img = self.sel_image()
        found = None
        if img:
            tmpl = imread(os.path.join(self.store.image_dir(self.name), img["file"]))
            if tmpl is not None:
                score, cx, cy, lx, ly = match(shot, tmpl, img["region"], img["grayscale"])
                if score >= img["threshold"]:
                    found = (lx, ly, tmpl.shape[1], tmpl.shape[0], cx, cy)
        if cur.get("pos") == "found" and not found:
            if not messagebox.askyesno("좌표 선택", "선택한 이미지를 지금 화면에서 찾지 못해서 '찾은 이미지 중심 기준'으로는 "
                                                "정할 수 없습니다.\n'대상 창 내부 좌표'로 바꿔서 선택할까요?", parent=dlg):
                return
            dlg.set_value("pos", "fixed")
            cur["pos"] = "fixed"
        base = (found[4], found[5]) if cur.get("pos") == "found" else (0, 0)
        initial = (base[0] + cur.get("x", 0), base[1] + cur.get("y", 0))
        count = 2 if cur["type"] == "drag" else 1
        picker = PointPicker(self, shot, count, found, initial,
                             "드래그 시작점과 끝점을 차례로 클릭하세요" if count == 2 else "클릭할 위치를 선택하세요")
        self.wait_window(picker)
        dlg.grab_set()
        dlg.focus_force()
        if not picker.result:
            return
        (x, y) = picker.result[0]
        dlg.set_value("x", x - base[0])
        dlg.set_value("y", y - base[1])
        if count == 2:
            x2, y2 = picker.result[1]
            dlg.set_value("x2", x2 - x)
            dlg.set_value("y2", y2 - y)
        self.log(f"좌표 선택: 대상 창 내부 ({x},{y})" + (f" → ({x2},{y2})" if count == 2 else ""))

    def add_action(self, kind):
        img = self.sel_image()
        if not img:
            return messagebox.showinfo("액션", "먼저 이미지를 선택하세요.")
        a = new_action(kind)
        if self.act_key.get() == "fail_actions" and "pos" in a:
            a["pos"] = "fixed"  # 못 찾았을 때는 찾은 위치가 없으므로 창 내부 좌표가 기본
        if ACTION_FIELDS[kind]:
            a = self._action_dialog(a)
            if not a:
                return
        _, idx = self.sel_action()
        pos = len(img[self.act_key.get()]) if idx is None else idx + 1
        img[self.act_key.get()].insert(pos, a)
        self.save()
        self._refresh_images(img["id"])
        self._refresh_actions(pos)

    def edit_action(self):
        img, idx = self.sel_action()
        if idx is None:
            return
        r = self._action_dialog(img[self.act_key.get()][idx])
        if r:
            img[self.act_key.get()][idx] = r
            self.save()
            self._refresh_actions(idx)

    def dup_action(self):
        img, idx = self.sel_action()
        if idx is not None:
            img[self.act_key.get()].insert(idx + 1, dict(img[self.act_key.get()][idx]))
            self.save()
            self._refresh_images(img["id"])
            self._refresh_actions(idx + 1)

    def move_action(self, d):
        img, idx = self.sel_action()
        if idx is None:
            return
        L = img[self.act_key.get()]
        j = idx + d
        if 0 <= j < len(L):
            L[idx], L[j] = L[j], L[idx]
            self.save()
            self._refresh_actions(j)

    def delete_action(self):
        img, idx = self.sel_action()
        if idx is not None:
            del img[self.act_key.get()][idx]
            self.save()
            self._refresh_images(img["id"])
            self._refresh_actions(min(idx, len(img[self.act_key.get()]) - 1))

    def _action_menu(self, e):
        row = self.act_tree.identify_row(e.y)
        if not row:
            return
        self.act_tree.selection_set(row)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="수정…", command=self.edit_action)
        m.add_command(label="복제", command=self.dup_action)
        m.add_command(label="삭제", command=self.delete_action)
        m.tk_popup(e.x_root, e.y_root)

    # ---------------------------------------------------------------- 단축키
    def _apply_hotkeys(self):
        s, t = int(self.cfg["start_vk"]), int(self.cfg["stop_vk"])
        self.start_key_btn.config(text=vk_name(s))
        self.stop_key_btn.config(text=vk_name(t))
        self.hotkeys.set({"start": s, "stop": t})
        self.after(300, lambda: self.hotkeys.errors and self.log(
            "[경고] 단축키 등록 실패 (다른 프로그램이 사용 중): " + ", ".join(self.hotkeys.errors)))

    def change_hotkey(self, key):
        if self._running():
            return
        dlg = tk.Toplevel(self)
        dlg.title("단축키 변경")
        dlg.transient(self)
        ttk.Label(dlg, text=f"{'시작' if key == 'start_vk' else '중지'} 단축키로 쓸 키를 누르세요\n(Esc: 취소)",
                  padding=20, justify="center").pack()

        def on_key(e):
            if e.keycode != 27:
                other = "stop_vk" if key == "start_vk" else "start_vk"
                if str(e.keycode) == self.cfg[other]:
                    messagebox.showwarning("단축키", "시작/중지 키가 같을 수 없습니다.", parent=dlg)
                    return
                self.cfg[key] = e.keycode
                self._apply_hotkeys()
            dlg.destroy()

        dlg.bind("<KeyPress>", on_key)
        dlg.grab_set()
        dlg.focus_force()

    def forget_passcode(self):
        if messagebox.askyesno("passcode", "이 PC에 기억된 passcode를 지울까요?\n다음 실행부터 다시 입력해야 합니다."):
            auth.forget()
            self.log("기억된 passcode를 지웠습니다.")

    # ---------------------------------------------------------------- 실행
    def start(self):
        if self.engine and self.engine.is_alive():
            return
        if not self.script["target"]["title"]:
            return messagebox.showwarning("시작", "인식 대상 창을 먼저 설정하세요.")
        if not any(i["enabled"] for i in self.script["images"]):
            return messagebox.showwarning("시작", "사용 중인 이미지가 없습니다.")
        if self.size_auto.get():
            self._save_size()
        settings = {"capture": self.capture_var.get(), "input": self.input_var.get(), "speed": self.speed_var.get()}
        self.engine = Engine(win32, self.script, self.store.image_dir(self.name), settings, self.log,
                             lambda: self.cmdq.put("finished"))
        self.engine.start()
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.status.config(text="● 실행 중", foreground="#1a7f37")
        self.log(f"시작 — 인식:{settings['capture']} 입력:{settings['input']} 속도:{settings['speed']}")

    def stop(self):
        if self.engine and self.engine.is_alive():
            self.engine.stop()
            self.status.config(text="중지 중…", foreground="#cf222e")

    def _on_engine_finish(self):
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")
        self.status.config(text="대기", foreground="#666")

    def _close(self):
        if self.engine and self.engine.is_alive():
            self.engine.stop()
            self.engine.join(3)
        self.hotkeys.close()
        self.cfg["geometry"] = self.geometry()
        self.destroy()


# ====================================================================== passcode
class PasscodeGate(tk.Tk):
    """실행 전 passcode 확인. 온라인 목록을 못 읽으면 실행하지 않는다."""

    def __init__(self, pc_lock=False):
        super().__init__()
        self.title("AutoSight — passcode")
        self.resizable(False, False)
        self.ok = False
        self.hashes = None   # {해시: 등록된 PC 번호 set}
        self.pc_lock = pc_lock
        self.pc = auth.machine_id() if pc_lock else ""
        self.pending = None  # 맞는 passcode지만 이 PC가 등록 안 된 경우의 해시
        frm = ttk.Frame(self, padding=16)
        frm.pack()
        self.msg = ttk.Label(frm, text="온라인 확인 중…", width=40)
        self.msg.pack(anchor="w")
        self.body = ttk.Frame(frm)
        # XXXX-XXXX-XXXX: 세 칸, 4글자 채우면 다음 칸으로, 영문은 대문자로, 하이픈은 자동
        row = ttk.Frame(self.body)
        row.pack(pady=(10, 6))
        self.parts, self.entries, self._busy = [], [], False
        for i in range(3):
            if i:
                ttk.Label(row, text="-", font=("Consolas", 16)).pack(side="left", padx=4)
            v = tk.StringVar(self)
            e = ttk.Entry(row, textvariable=v, width=5, justify="center", font=("Consolas", 16))
            e.pack(side="left")
            v.trace_add("write", lambda *_, i=i: self._on_change(i))
            e.bind("<BackSpace>", lambda ev, i=i: self._on_backspace(i))
            e.bind("<Return>", lambda ev: self.submit())
            self.parts.append(v)
            self.entries.append(e)
        self.entry = self.entries[0]
        self.remember = tk.BooleanVar(self, value=True)
        ttk.Checkbutton(self.body, text="이 PC에서 기억하기",
                        variable=self.remember).pack(anchor="w")
        self.err = ttk.Label(self.body, text="", foreground="#c0392b")
        self.err.pack(anchor="w", pady=(4, 0))
        bf = ttk.Frame(self.body)
        bf.pack(anchor="e", pady=(8, 0))
        self.ok_btn = ttk.Button(bf, text="확인", command=self.submit)
        self.ok_btn.pack(side="left", padx=2)
        ttk.Button(bf, text="종료", command=self.destroy).pack(side="left", padx=2)
        # PC 등록 안내 (PC 등록 버전)
        self.pcbox = ttk.Frame(frm)
        r2 = ttk.Frame(self.pcbox)
        r2.pack(pady=(10, 6))
        self.pc_var = tk.StringVar(self, value=self.pc)
        ttk.Entry(r2, textvariable=self.pc_var, state="readonly", width=14, justify="center",
                  font=("Consolas", 16)).pack(side="left")
        ttk.Button(r2, text="복사", command=self.copy_pc).pack(side="left", padx=6)
        self.pc_note = ttk.Label(self.pcbox, text="", foreground="#1a7f37")
        self.pc_note.pack(anchor="w")
        b2 = ttk.Frame(self.pcbox)
        b2.pack(anchor="e", pady=(8, 0))
        ttk.Button(b2, text="다시 확인", command=self.check_online).pack(side="left", padx=2)
        ttk.Button(b2, text="종료", command=self.destroy).pack(side="left", padx=2)
        self.bind("<Escape>", lambda e: self.destroy())
        self.eval("tk::PlaceWindow . center")
        self.after(50, self.check_online)

    def check_online(self):
        self.msg.config(text="온라인 확인 중…")
        self.update()
        try:
            self.hashes = auth.fetch_codes()
        except Exception as e:  # noqa
            if messagebox.askretrycancel("AutoSight", f"passcode를 온라인에서 확인하지 못했습니다.\n"
                                                      f"인터넷 연결을 확인하세요.\n\n({e})", parent=self):
                return self.after(50, self.check_online)
            return self.destroy()
        saved = auth.load_saved()
        for h in (self.pending, saved):
            if h and h in self.hashes:
                return self._accept(h, remember=False)
        self.pending = None
        if saved:
            auth.forget()
            self.msg.config(text="기억된 passcode가 더 이상 유효하지 않습니다.\n새 passcode를 입력하세요.")
        else:
            self.msg.config(text="passcode를 입력하세요.")
        self.pcbox.pack_forget()
        self.body.pack(fill="x")
        self.entry.focus_force()
        self.lift()

    def _on_change(self, i):
        """입력 정리: 영문·숫자만, 대문자로. 4글자가 넘으면(붙여넣기 등) 다음 칸으로 넘김."""
        if self._busy:
            return
        self._busy = True
        try:
            raw = "".join(c for c in self.parts[i].get().upper() if c.isascii() and c.isalnum())
            chunks = [raw[k:k + 4] for k in range(0, len(raw), 4)] or [""]
            last = i
            for k, ch in enumerate(chunks[:3 - i]):
                self.parts[i + k].set(ch)
                last = i + k
            if len(self.parts[last].get()) == 4 and last < 2:
                last += 1
            if last != i or len(raw) > 4:
                self.entries[last].focus_set()
            self.entries[last].icursor("end")
            self.err.config(text="")
        finally:
            self._busy = False

    def _on_backspace(self, i):
        """빈 칸에서 백스페이스 → 앞 칸의 마지막 글자 지우기."""
        if i > 0 and not self.parts[i].get():
            prev = self.parts[i - 1]
            prev.set(prev.get()[:-1])
            self.entries[i - 1].focus_set()
            self.entries[i - 1].icursor("end")
            return "break"

    def _accept(self, h, remember):
        """맞는 passcode. PC 등록 버전이면 이 PC가 그 passcode에 등록됐는지도 확인."""
        if remember:
            try:
                auth.save(h)
            except Exception:  # noqa
                pass
        if self.pc_lock and self.pc not in self.hashes[h]:
            self.pending = h
            self.body.pack_forget()
            self.msg.config(text="이 PC는 이 passcode로 등록되지 않았습니다.\n"
                                 "아래 PC 번호를 관리자에게 보내주세요.\n등록되면 '다시 확인'을 누르세요.")
            again = self.pcbox.winfo_ismapped()
            self.pc_note.config(text="아직 등록되지 않았습니다. (Gist 수정 후 반영까지 최대 5분)" if again else "",
                                foreground="#c0392b")
            self.pcbox.pack(fill="x")
            self.lift()
            return
        self.ok = True
        self.destroy()

    def copy_pc(self):
        self.clipboard_clear()
        self.clipboard_append(self.pc)
        self.pc_note.config(text="복사했습니다.", foreground="#1a7f37")

    def code(self):
        return "-".join(v.get() for v in self.parts)

    def set_code(self, text):
        for v in self.parts:
            v.set("")
        self.parts[0].set(text)

    def submit(self):
        if self.hashes is None or str(self.ok_btn["state"]) == "disabled":
            return
        if len(self.code()) < 14:
            self.err.config(text="12자리를 모두 입력하세요.")
            return
        h = auth.hash_code(self.code())
        if h in self.hashes:
            return self._accept(h, self.remember.get())
        self.set_code("")
        self.entries[0].focus_set()
        self.err.config(text="passcode가 올바르지 않습니다.")
        self.ok_btn.config(state="disabled")  # 연속 대입 방지
        self.after(1000, lambda: self.ok_btn.config(state="normal"))


def main(require_passcode=True, pc_lock=False):
    """main.py → passcode 필요(AutoSight.exe), main_pclock.py → passcode + PC 등록(AutoSight_pclock.exe),
    main_nopass.py → passcode 없음(AutoSight_nopass.exe)."""
    win32.set_dpi_aware()
    if not win32.single_instance(APP_DIR):
        tk.Tk().withdraw()
        messagebox.showerror("AutoSight", "이 폴더의 AutoSight가 이미 실행 중입니다.\n"
                                          "멀티 실행은 폴더를 복사해서 각각 실행하세요.")
        return
    if require_passcode:
        gate = PasscodeGate(pc_lock)
        gate.mainloop()
        if not gate.ok:
            return
    App(passcode=require_passcode).mainloop()


if __name__ == "__main__":
    main()
