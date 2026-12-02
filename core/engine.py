"""이미지 인식 + 액션 실행 엔진 (백그라운드 스레드)."""
import os
import random
import threading
import time

import cv2
import numpy as np

SPEEDS = {"아주빠르게": 0.02, "빠르게": 0.08, "보통": 0.2, "느리게": 0.5, "아주느리게": 1.0}


def imread(path):
    """한글 경로 지원 이미지 읽기."""
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None


def imwrite(path, img):
    ok, buf = cv2.imencode(".png", img)
    if ok:
        buf.tofile(path)
    return ok


def match(screen, template, region=None, grayscale=False):
    """(점수, 중심x, 중심y, 좌상단x, 좌상단y) — 좌표는 screen 기준."""
    ox = oy = 0
    if region:
        x, y, w, h = region
        H, W = screen.shape[:2]
        x, y = max(0, x), max(0, y)
        screen = screen[y:min(H, y + h), x:min(W, x + w)]
        ox, oy = x, y
    th, tw = template.shape[:2]
    if screen.shape[0] < th or screen.shape[1] < tw:
        return 0.0, 0, 0, 0, 0
    if grayscale:
        screen = cv2.cvtColor(screen, cv2.COLOR_BGR2GRAY)
        template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)
    res = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, score, _, loc = cv2.minMaxLoc(res)
    if not np.isfinite(score):  # 단색 이미지 등
        score = 1.0 if np.array_equal(screen[:th, :tw], template) else 0.0
    lx, ly = loc[0] + ox, loc[1] + oy
    return float(score), lx + tw // 2, ly + th // 2, lx, ly


class Engine(threading.Thread):
    """
    동작 방식: 인식 주기마다 대상 창을 캡처하고, 목록 순서대로(위가 우선) 이미지를 찾는다.
    찾으면 그 이미지의 액션을 실행하고, '처음부터'면 다시 맨 위 이미지부터 검색한다.
    """

    def __init__(self, backend, script, image_dir, settings, log, on_finish):
        super().__init__(daemon=True)
        self.b = backend
        self.script = script
        self.image_dir = image_dir
        self.capture_inactive = settings["capture"] == "비활성"
        self.input = backend.Input(settings["input"] == "비활성")
        self.interval = SPEEDS.get(settings["speed"], 0.2)
        self.log = log
        self.on_finish = on_finish
        self.stop_event = threading.Event()
        self.hwnd = None

    def stop(self):
        self.stop_event.set()

    def sleep(self, sec):
        return self.stop_event.wait(sec)  # True면 중지됨

    def _load_templates(self):
        out = {}
        for img in self.script["images"]:
            t = imread(os.path.join(self.image_dir, img["file"]))
            if t is None:
                self.log(f"[경고] 이미지 파일 없음: {img['name']}")
                continue
            out[img["id"]] = t
        return out

    def _find_target(self):
        t = self.script["target"]
        return self.b.find_window(t["title"], t.get("cls", ""), t.get("match", "exact"))

    def run(self):
        try:
            self._run()
        except Exception as e:  # noqa
            self.log(f"[오류] {e!r}")
        finally:
            if self.hwnd and self.script.get("hide_window"):
                self.b.show_window(self.hwnd)
            self.on_finish()

    def _run(self):
        templates = self._load_templates()
        images = [i for i in self.script["images"] if i["id"] in templates]
        if not images:
            self.log("인식할 이미지가 없습니다.")
            return
        enabled = {i["id"]: i["enabled"] for i in images}
        by_name = {i["name"]: i["id"] for i in images}
        runs = {i["id"]: 0 for i in images}
        last = {i["id"]: 0.0 for i in images}
        miss_since = {i["id"]: None for i in images}  # 연속으로 못 찾기 시작한 시각
        last_pos = {}  # 마지막으로 찾은 중심 좌표 (실패 액션의 '찾은 이미지 기준'에 사용)
        warned = False

        while not self.stop_event.is_set():
            if not self.b.is_window(self.hwnd):
                self.hwnd = self._find_target()
                if not self.hwnd:
                    if not warned:
                        self.log("대상 창을 찾을 수 없습니다. 대기 중…")
                        warned = True
                    if self.sleep(1):
                        break
                    continue
                warned = False
                self.log(f"대상 창 연결: {self.b.get_title(self.hwnd)}")
                ws = self.script.get("window_size") or {}
                if ws.get("auto") and ws.get("w") and ws.get("h"):
                    got = self.b.set_client_size(self.hwnd, ws["w"], ws["h"])
                    self.log(f"창 크기 조정 → {got[0]}×{got[1]}" +
                             ("" if tuple(got) == (ws["w"], ws["h"]) else f" (요청 {ws['w']}×{ws['h']})"))
                if self.script.get("hide_window"):
                    self.b.hide_window(self.hwnd)

            screen = self.b.capture(self.hwnd, self.capture_inactive)
            if screen is None:
                if self.b.is_window(self.hwnd) and self.b.is_minimized(self.hwnd):
                    self.log("대상 창이 최소화되어 인식할 수 없습니다.")
                    if self.sleep(1):
                        break
                elif self.sleep(self.interval):
                    break
                continue

            now = time.monotonic()
            for img in images:
                iid = img["id"]
                if not enabled[iid]:
                    miss_since[iid] = None
                    continue
                if img["cooldown"] and (now - last[iid]) * 1000 < img["cooldown"]:
                    continue
                score, cx, cy, _, _ = match(screen, templates[iid], img["region"], img["grayscale"])
                if score < img["threshold"]:
                    if not img.get("fail_actions"):
                        continue
                    t0 = miss_since[iid]
                    if t0 is None:
                        miss_since[iid] = t0 = now
                    if (now - t0) * 1000 < img.get("fail_wait", 0):
                        continue
                    self.log(f"인식 실패: {img['name']} ({score:.2f}) → 실패 액션 실행")
                    fx, fy = last_pos.get(iid, (0, 0))
                    result = self._run_actions(img, fx, fy, enabled, by_name, "fail_actions")
                    miss_since[iid] = time.monotonic()  # 계속 못 찾으면 fail_wait 뒤 다시 실행
                    if result == "stop" or self.stop_event.is_set():
                        self.stop_event.set()
                        break
                    if img.get("fail_after") == "restart":
                        break
                    continue
                miss_since[iid] = None
                last_pos[iid] = (cx, cy)
                runs[iid] += 1
                last[iid] = time.monotonic()
                self.log(f"인식: {img['name']} ({score:.2f}) @ {cx},{cy}")
                result = self._run_actions(img, cx, cy, enabled, by_name)
                if img["max_runs"] and runs[iid] >= img["max_runs"]:
                    enabled[iid] = False
                    self.log(f"'{img['name']}' 최대 실행 횟수 도달 → 끔")
                if result == "stop" or self.stop_event.is_set():
                    self.stop_event.set()
                    break
                if img["after"] == "restart":
                    break
            if self.sleep(self.interval):
                break
        self.log("중지됨")

    def _pos(self, a, cx, cy):
        if a.get("pos") == "found":
            x, y = cx + a["x"], cy + a["y"]
        else:
            x, y = a["x"], a["y"]
        j = a.get("jitter", 0)
        return self.b.jitter(x, j), self.b.jitter(y, j)

    def _run_actions(self, img, cx, cy, enabled, by_name, key="actions"):
        h = self.hwnd
        for a in img[key]:
            for _ in range(max(1, a.get("repeat", 1))):
                if self.stop_event.is_set():
                    return "stop"
                t = a["type"]
                if t == "click":
                    x, y = self._pos(a, cx, cy)
                    self.input.click(h, x, y, a["button"], a["clicks"])
                elif t == "drag":
                    x, y = self._pos(a, cx, cy)
                    self.input.drag(h, x, y, x + a["x2"], y + a["y2"], a["duration"])
                elif t == "scroll":
                    x, y = self._pos(a, cx, cy)
                    self.input.scroll(h, x, y, a["amount"])
                elif t == "key":
                    self.input.key(h, a["vk"], a["ctrl"], a["shift"], a["alt"], a["hold"])
                elif t == "text":
                    self.input.text(h, a["text"])
                elif t == "delay":
                    ms = a["ms"] + (random.randint(0, a["rand"]) if a["rand"] else 0)
                    if self.sleep(ms / 1000):
                        return "stop"
                elif t == "toggle":
                    tid = by_name.get(a["target"])
                    if tid:
                        enabled[tid] = a["enable"]
                        self.log(f"'{a['target']}' {'켬' if a['enable'] else '끔'}")
                    else:
                        self.log(f"[경고] 이미지 '{a['target']}' 없음")
                elif t == "beep":
                    self.b.beep()
                elif t == "stop":
                    self.log("매크로 중지 액션 실행")
                    return "stop"
                if a.get("after") and self.sleep(a["after"] / 1000):
                    return "stop"
        return None
