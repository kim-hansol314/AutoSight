"""스크립트(이미지 + 액션 목록) 데이터 모델과 저장/불러오기."""
import json
import os
import re
import shutil
import uuid

import sys

# exe로 빌드된 경우 exe가 있는 폴더, 아니면 소스 폴더 (폴더 복사로 멀티 실행 가능)
APP_DIR = (os.path.dirname(sys.executable) if getattr(sys, "frozen", False)
           else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS_DIR = os.path.join(APP_DIR, "scripts")

# 액션 종류별 기본값
ACTION_DEFAULTS = {
    "click":  {"button": "left", "clicks": 1, "pos": "found", "x": 0, "y": 0, "jitter": 0},
    "drag":   {"pos": "found", "x": 0, "y": 0, "x2": 100, "y2": 0, "duration": 300},
    "key":    {"vk": 13, "keyname": "Enter", "ctrl": False, "shift": False, "alt": False, "hold": 50},
    "text":   {"text": ""},
    "scroll": {"pos": "found", "x": 0, "y": 0, "amount": -3},
    "delay":  {"ms": 500, "rand": 0},
    "toggle": {"target": "", "enable": False},
    "beep":   {},
    "stop":   {},
}
ACTION_COMMON = {"repeat": 1, "after": 100}

ACTION_LABELS = {
    "click": "마우스 클릭", "drag": "마우스 드래그", "key": "키 입력", "text": "문자열 입력",
    "scroll": "마우스 휠", "delay": "대기", "toggle": "이미지 켜기/끄기", "beep": "알림음", "stop": "매크로 중지",
}


def new_action(kind):
    a = {"type": kind}
    a.update(ACTION_DEFAULTS[kind])
    a.update(ACTION_COMMON)
    return a


def describe_action(a):
    t = a["type"]
    pos = lambda: ("이미지중심" + (f"{a['x']:+d},{a['y']:+d}" if a["x"] or a["y"] else "")) \
        if a.get("pos") == "found" else f"창내부({a['x']},{a['y']})"
    if t == "click":
        btn = {"left": "왼쪽", "right": "오른쪽", "middle": "가운데"}[a["button"]]
        s = f"{btn} {'더블' if a['clicks'] == 2 else ''}클릭 @ {pos()}"
    elif t == "drag":
        s = f"드래그 {pos()} → ({a['x2']:+d},{a['y2']:+d})"
    elif t == "key":
        mods = "".join(m + "+" for m in ("Ctrl", "Shift", "Alt") if a.get(m.lower()))
        s = f"키 {mods}{a['keyname']}"
    elif t == "text":
        t = a["text"].replace("\n", "⏎").replace("\t", "⇥")
        s = f"입력 \"{t[:20]}{'…' if len(t) > 20 else ''}\""
    elif t == "scroll":
        s = f"휠 {a['amount']:+d} @ {pos()}"
    elif t == "delay":
        s = f"대기 {a['ms']}ms" + (f" (+0~{a['rand']})" if a["rand"] else "")
    elif t == "toggle":
        s = f"이미지 '{a['target']}' {'켜기' if a['enable'] else '끄기'}"
    else:
        s = ACTION_LABELS[t]
    if a.get("repeat", 1) > 1:
        s += f" ×{a['repeat']}"
    return s


def new_image(name, filename):
    return {
        "id": uuid.uuid4().hex[:8],
        "name": name,
        "file": filename,
        "enabled": True,
        "threshold": 0.85,
        "grayscale": False,
        "region": None,          # [x, y, w, h] (대상 창 내부 좌표) 또는 None=전체
        "cooldown": 0,           # ms, 한 번 실행 후 다시 인식하기까지 대기
        "max_runs": 0,           # 0=무제한
        "after": "restart",      # restart=처음 이미지부터 다시 검색 / continue=다음 이미지 계속 검색
        "actions": [new_action("click")],
        # 인식 실패 시: 연속으로 fail_wait(ms) 동안 못 찾으면 fail_actions 실행 (계속 못 찾으면 그 간격으로 반복)
        "fail_actions": [],
        "fail_wait": 1000,
        "fail_after": "continue",  # continue=다음 이미지 계속 검색 / restart=처음 이미지부터 다시 검색
    }


def empty_script():
    return {
        "version": 1,
        "target": {"title": "", "cls": "", "match": "exact"},
        "hide_window": False,
        "window_size": {"w": 0, "h": 0, "auto": False},  # 대상 창 내부 크기 강제 조정
        "images": [],
    }


def safe_name(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "새 스크립트"


class ScriptStore:
    """scripts/<이름>/script.json + scripts/<이름>/images/*.png"""

    def __init__(self, root=SCRIPTS_DIR):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def list(self):
        return sorted(d for d in os.listdir(self.root)
                      if os.path.isfile(os.path.join(self.root, d, "script.json")))

    def path(self, name):
        return os.path.join(self.root, name)

    def image_dir(self, name):
        p = os.path.join(self.root, name, "images")
        os.makedirs(p, exist_ok=True)
        return p

    def load(self, name):
        with open(os.path.join(self.path(name), "script.json"), encoding="utf-8") as f:
            data = json.load(f)
        base = empty_script()
        base.update(data)
        for img in base["images"]:
            tmpl = new_image("", "")
            tmpl.update(img)
            img.clear()
            img.update(tmpl)
            for key in ("actions", "fail_actions"):
                fixed = []
                for a in img[key]:
                    full = new_action(a["type"]) if a.get("type") in ACTION_DEFAULTS else new_action("delay")
                    full.update(a)
                    fixed.append(full)
                img[key] = fixed
        return base

    def save(self, name, data):
        os.makedirs(self.path(name), exist_ok=True)
        tmp = os.path.join(self.path(name), "script.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, os.path.join(self.path(name), "script.json"))

    def create(self, name):
        name = self._unique(safe_name(name))
        self.save(name, empty_script())
        return name

    def copy(self, src, dst):
        dst = self._unique(safe_name(dst))
        shutil.copytree(self.path(src), self.path(dst))
        return dst

    def rename(self, src, dst):
        dst = self._unique(safe_name(dst))
        os.rename(self.path(src), self.path(dst))
        return dst

    def delete(self, name):
        shutil.rmtree(self.path(name), ignore_errors=True)

    def _unique(self, name):
        cand, i = name, 2
        while os.path.exists(self.path(cand)):
            cand = f"{name} ({i})"
            i += 1
        return cand

