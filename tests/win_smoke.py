"""Windows 실제 동작 점검. 반드시 로그인된 데스크톱 세션에서 실행 (run_tests.ps1 참고).
결과: tests/out/result.txt, 스크린샷: tests/out/*.png"""
import os
import subprocess
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)

import cv2  # noqa: E402
from PIL import ImageGrab  # noqa: E402

from core import win32  # noqa: E402
from core.engine import Engine, imwrite  # noqa: E402
from core.script import new_action, new_image  # noqa: E402

win32.set_dpi_aware()
res = open(os.path.join(OUT, "result.txt"), "w", encoding="utf-8", buffering=1)
EVENTS = os.path.join(OUT, "events.txt")
fails = 0


def report(ok, name, detail=""):
    global fails
    fails += 0 if ok else 1
    res.write(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}\n")


def info(msg):
    res.write(f"INFO  {msg}\n")


def events():
    with open(EVENTS, encoding="utf-8") as f:
        return f.read().splitlines()


def wait_event(pred, timeout=2.0):
    end = time.time() + timeout
    while time.time() < end:
        ev = events()
        if any(pred(e) for e in ev):
            return True
        time.sleep(0.05)
    return False


def new_events_since(n):
    return events()[n:]


def step(name, fn):
    try:
        fn()
    except Exception:
        report(False, name, traceback.format_exc().replace("\n", " | "))


info(f"python {sys.version.split()[0]}  admin={win32.is_admin()}  arch={os.environ.get('PROCESSOR_ARCHITECTURE')}")
target = subprocess.Popen([sys.executable, os.path.join(HERE, "target_win32.py"), EVENTS])
h = None
for _ in range(50):
    h = win32.find_window("AutoSight Test Target")
    if h:
        break
    time.sleep(0.2)
report(bool(h), "대상 창 찾기", f"hwnd={h} class={win32.get_class(h) if h else ''}")
time.sleep(1)
w32 = win32


def is_red(img, x, y):
    b, g, r = [int(v) for v in img[y, x]]
    return r > 200 and g < 60 and b < 60


def t_capture():
    for inactive in (True, False):
        img = w32.capture(h, inactive)
        name = "비활성" if inactive else "활성"
        report(img is not None and img.shape[:2] == (400, 600), f"캡처({name}) 크기",
               "" if img is None else str(img.shape))
        if img is not None:
            imwrite(os.path.join(OUT, f"capture_{'inactive' if inactive else 'active'}.png"), img)
            report(is_red(img, 205, 155) and not is_red(img, 100, 100), f"캡처({name}) 픽셀/좌표",
                   f"(205,155)={img[155, 205].tolist()}")


def count():
    return len(events())


def t_post_mouse():
    n = count()
    w32.post_click(h, 240, 175, "left", 1)
    ok = wait_event(lambda e: e == "down left 240 175")
    report(ok, "비활성 왼쪽 클릭", str(new_events_since(n)[-3:]))
    n = count()
    w32.post_click(h, 100, 300, "right", 1)
    report(wait_event(lambda e: e == "down right 100 300"), "비활성 오른쪽 클릭", str(new_events_since(n)[-3:]))
    n = count()
    w32.post_click(h, 50, 60, "left", 2)
    report(wait_event(lambda e: e == "double 50 60"), "비활성 더블클릭", str(new_events_since(n)[-4:]))
    n = count()
    w32.post_drag(h, 10, 10, 110, 60, 300)
    report(wait_event(lambda e: e.startswith("drag 1")), "비활성 드래그", str(new_events_since(n)[-2:]))
    n = count()
    w32.post_scroll(h, 300, 200, -2)
    report(wait_event(lambda e: e.startswith("wheel -")), "비활성 휠", str(new_events_since(n)[-2:]))


def t_post_keys():
    n = count()
    w32.post_key(h, 0x41)
    report(wait_event(lambda e: e.startswith("key 65")), "비활성 키(A)", str(new_events_since(n)[-3:]))
    n = count()
    w32.post_key(h, 0x70)  # F1
    report(wait_event(lambda e: e.startswith("key 112")), "비활성 키(F1)", str(new_events_since(n)[-3:]))
    n = count()
    w32.post_text(h, "x한")
    report(wait_event(lambda e: "'한'" in e), "비활성 문자열(한글)", str(new_events_since(n)[-4:]))


def t_covered():
    np_ = subprocess.Popen(["notepad.exe"])
    time.sleep(2)
    nh = w32.GetForegroundWindow()
    w32.SetWindowPos(nh, None, 60, 60, 700, 500, 0x4)
    time.sleep(0.8)
    img = w32.capture(h, True)
    report(img is not None and is_red(img, 205, 155), "가려진 창 비활성 캡처")
    act = w32.capture(h, False)
    info(f"가려진 창 활성 캡처는 무늬가 안 보여야 정상: 빨강={act is not None and is_red(act, 205, 155)}")
    n = count()
    w32.post_click(h, 240, 175, "left", 1)
    report(wait_event(lambda e: e == "down left 240 175"), "가려진 창에 비활성 클릭", str(new_events_since(n)[-2:]))
    # 메모장 문자열 입력 (실제 프로그램)
    w32.post_text(nh, "AutoSight 테스트")
    time.sleep(0.5)
    ImageGrab.grab().save(os.path.join(OUT, "notepad.png"))
    info("메모장 입력 결과 → out/notepad.png 확인")
    np_.kill()
    subprocess.run(["taskkill", "/IM", "notepad.exe", "/F"], capture_output=True)


def t_send():
    n = count()
    w32.send_click(h, 240, 175, "left", 1)
    report(wait_event(lambda e: e == "down left 240 175"), "활성 클릭", str(new_events_since(n)[-3:]))
    report(w32.GetForegroundWindow() == h, "활성 입력 시 창이 앞으로")
    n = count()
    w32.send_key(h, 0x42)
    report(wait_event(lambda e: e.startswith("key 66")), "활성 키(B)", str(new_events_since(n)[-3:]))
    n = count()
    w32.send_text(h, "가")
    report(wait_event(lambda e: "'가'" in e), "활성 문자열(한글)", str(new_events_since(n)[-3:]))


def t_engine():
    tmp = os.path.join(OUT, "engine")
    os.makedirs(tmp, exist_ok=True)
    img = w32.capture(h, True)
    imwrite(os.path.join(tmp, "p.png"), img[150:200, 200:280])
    im = new_image("무늬", "p.png")
    im["actions"] = [dict(new_action("click"), x=10, y=5), dict(new_action("key"), vk=0x43),
                     dict(new_action("toggle"), target="무늬", enable=False)]
    script = {"target": {"title": "AutoSight Test Target", "cls": "", "match": "exact"},
              "hide_window": False, "images": [im]}
    logs, done = [], threading.Event()
    n = count()
    e = Engine(w32, script, tmp, {"capture": "비활성", "input": "비활성", "speed": "빠르게"},
               logs.append, done.set)
    e.start()
    time.sleep(2)
    e.stop()
    done.wait(3)
    ev = new_events_since(n)
    report("down left 250 180" in ev and any(x.startswith("key 67") for x in ev),
           "엔진 전체 흐름 (인식→클릭→키)", f"log={logs} ev={ev[-4:]}")


def t_hide():
    w32.hide_window(h)
    time.sleep(0.5)
    img = w32.capture(h, True)
    report(img is not None and is_red(img, 205, 155), "창 숨김 상태에서 비활성 캡처")
    w32.show_window(h)


def t_hotkey():
    got = []
    hk = w32.HotkeyManager(got.append)
    hk.set({"start": 0x76, "stop": 0x77})
    time.sleep(0.5)
    report(sorted(hk.registered) == ["start", "stop"], "단축키 F7/F8 등록", f"ok={hk.registered} err={hk.errors}")
    w32._send(w32._key(0x76), w32._key(0x76, flags=w32.KEYEVENTF_KEYUP))
    time.sleep(0.5)
    report("start" in got, "F7 눌림 감지", str(got))
    hk.close()


def t_gui():
    app = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(HERE), "main.py")])
    for _ in range(40):
        g = w32.find_window("AutoSight", match="contains")
        if g and "Test Target" not in w32.get_title(g):
            break
        time.sleep(0.25)
    time.sleep(2)
    report(app.poll() is None, "메인 프로그램 실행", f"exit={app.poll()}")
    ImageGrab.grab().save(os.path.join(OUT, "gui.png"))
    app.kill()


if h:
    for name, fn in [("캡처", t_capture), ("비활성 마우스", t_post_mouse), ("비활성 키", t_post_keys),
                     ("가려진 창", t_covered), ("활성 입력", t_send), ("엔진", t_engine),
                     ("창 숨기기", t_hide), ("단축키", t_hotkey), ("GUI", t_gui)]:
        step(name, fn)
target.kill()
res.write(f"DONE fails={fails}\n")
