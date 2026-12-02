"""실행 passcode 확인.

온라인(GitHub Gist)에 passcode의 해시 목록을 올려두고, 실행할 때마다 읽어와 비교한다.
- 목록 파일: 한 줄에 하나, `해시  # 메모` (빈 줄·# 주석 무시). 해시는 tools/passcode.py로 만든다.
- 기억하기: 입력한 passcode의 해시를 Windows DPAPI로 암호화해 %APPDATA%\\AutoSight\\passcode.bin에 저장
  (같은 PC의 같은 Windows 계정에서만 풀림). 기억해도 실행할 때마다 온라인 목록과 다시 비교한다.
- 온라인 목록을 읽지 못하면 실행하지 않는다.
- PC 등록 버전(AutoSight_pclock.exe): 해시 뒤에 적힌 PC 번호의 PC에서만 실행된다.
"""
import ctypes
import ctypes.wintypes as wt
import hashlib
import os
import ssl
import time
import urllib.request

from .auth_config import CODES_URL

SALT = "AutoSight/passcode/v1:"


def hash_code(code):
    return hashlib.sha256((SALT + code.strip()).encode("utf-8")).hexdigest()


def _ssl_context():
    """Windows 인증서 저장소에 루트 인증서가 없는 PC가 있어 certifi 번들을 함께 사용."""
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:  # noqa
        pass
    return ctx


def parse_codes(text):
    """목록 → {해시: {등록된 PC 번호들}}. 한 줄: `해시  [PC-XXXX-XXXX,PC-...]  # 메모`."""
    out = {}
    for line in text.splitlines():
        tokens = line.split("#", 1)[0].split()
        if not tokens:
            continue
        h = tokens[0].lower()
        if len(h) == 64 and all(c in "0123456789abcdef" for c in h):
            pcs = {p.strip().upper() for t in tokens[1:] for p in t.split(",") if p.strip()}
            out.setdefault(h, set()).update(pcs)
    return out


def fetch_codes(url=None, timeout=8):
    """온라인 목록 → {해시: PC 번호 set}. 실패하면 예외."""
    url = url or CODES_URL
    if not url:
        raise RuntimeError("passcode 목록 주소가 설정되지 않았습니다 (core/auth_config.py).")
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}t={int(time.time())}",  # 캐시 회피
                                 headers={"User-Agent": "AutoSight", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
        text = r.read().decode("utf-8", "replace")
    out = parse_codes(text)
    if not out:
        raise RuntimeError("온라인 passcode 목록이 비어 있거나 형식이 잘못되었습니다.")
    return out


def fetch_hashes(url=None, timeout=8):
    return set(fetch_codes(url, timeout))


def machine_id():
    """이 PC의 번호 (PC-XXXX-XXXX). Windows 설치마다 고유한 MachineGuid에서 만든다."""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                           winreg.KEY_READ | winreg.KEY_WOW64_64KEY)
        guid = winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:  # noqa
        import uuid
        guid = str(uuid.getnode())
    d = hashlib.sha256(("AutoSight/pc/v1:" + guid.lower()).encode()).hexdigest()[:8].upper()
    return f"PC-{d[:4]}-{d[4:]}"


# ------------------------------------------------------------- 기억하기 (DPAPI)
class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect):
    crypt32 = ctypes.WinDLL("crypt32")
    kernel32 = ctypes.WinDLL("kernel32")
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(_BLOB), wt.LPCWSTR if protect else ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(_BLOB)]
    fn.restype = wt.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    src = _BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    dst = _BLOB()
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(dst)):  # UI_FORBIDDEN
        raise OSError("DPAPI 실패")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        kernel32.LocalFree(dst.pbData)


def _store_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "AutoSight", "passcode.bin")


def load_saved():
    try:
        with open(_store_path(), "rb") as f:
            return _dpapi(f.read(), False).decode("ascii")
    except Exception:
        return None


def save(h):
    p = _store_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(_dpapi(h.encode("ascii"), True))


def forget():
    try:
        os.remove(_store_path())
    except OSError:
        pass
