"""passcode 관리 도구 — GitHub 사이트에 들어가지 않고 Gist를 바로 수정합니다.

  python3 tools/passcode.py add 홍길동                  새 passcode 발급 + Gist에 추가
  python3 tools/passcode.py add 홍길동 abcd1234efgh     직접 정한 passcode(영문·숫자 12자리)로 추가
  python3 tools/passcode.py pc 홍길동 PC-711A-7DA4      그 사람에게 PC 등록 (PC 등록 버전용, 여러 대 가능)
  python3 tools/passcode.py unpc 홍길동 PC-711A-7DA4    그 사람의 PC 등록 해제 (PC를 바꿀 때)
  python3 tools/passcode.py remove 홍길동               그 사람 삭제 → 다음 실행부터 차단
  python3 tools/passcode.py list                        등록된 사람·PC 목록
  python3 tools/passcode.py token                       GitHub 토큰 다시 입력

- Gist 주소는 core/auth_config.py의 CODES_URL에서 읽습니다.
- GitHub 토큰(gist 권한)은 이 컴퓨터의 ~/.config/autosight/github_token 에만 저장됩니다. exe에는 들어가지 않습니다.
- 바뀐 내용이 앱에 반영되기까지 GitHub 캐시 때문에 최대 5분 정도 걸릴 수 있습니다.
"""
import getpass
import hashlib
import json
import os
import re
import secrets
import ssl
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core.auth_config import CODES_URL  # noqa: E402

SALT = "AutoSight/passcode/v1:"  # core/auth.py와 같아야 함
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 0/O, 1/I 제외
TOKEN_PATH = os.path.expanduser("~/.config/autosight/github_token")
PC_RE = re.compile(r"^PC-[0-9A-F]{4}-[0-9A-F]{4}$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def fail(msg):
    sys.exit(f"[오류] {msg}")


# ------------------------------------------------------------------ GitHub
def gist_info():
    m = re.match(r"https://gist\.githubusercontent\.com/[^/]+/([0-9a-f]+)/raw/(?:[0-9a-f]{40}/)?(.+)$", CODES_URL)
    if not m:
        fail("core/auth_config.py의 CODES_URL이 Gist Raw 주소가 아닙니다.")
    return m.group(1), m.group(2)


def token(ask=False):
    if not ask:
        t = os.environ.get("AUTOSIGHT_GH_TOKEN")
        if t:
            return t.strip()
        if os.path.exists(TOKEN_PATH):
            return open(TOKEN_PATH).read().strip()
    print("GitHub 토큰을 붙여넣으세요 (gist 권한만 있는 토큰, 화면에 보이지 않음):")
    t = getpass.getpass("> ").strip()
    if not t:
        fail("토큰이 비어 있습니다.")
    os.makedirs(os.path.dirname(TOKEN_PATH), mode=0o700, exist_ok=True)
    with open(os.open(TOKEN_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(t + "\n")
    return t


def _ctx():
    ctx = ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except Exception:  # noqa
        pass
    return ctx


def api(method, path, body=None):
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "AutoSight-admin"})
    try:
        with urllib.request.urlopen(req, timeout=15, context=_ctx()) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            fail(f"GitHub 권한 오류({e.code}). 토큰이 만료됐거나 gist 쓰기 권한이 없습니다. "
                 "'python3 tools/passcode.py token'으로 다시 입력하세요.")
        if e.code == 404:
            fail("Gist를 찾을 수 없습니다. 토큰의 계정이 Gist 주인과 같은지, gist 권한이 있는지 확인하세요.")
        fail(f"GitHub 오류 {e.code}: {e.read()[:200]!r}")
    except urllib.error.URLError as e:
        fail(f"인터넷 연결 오류: {e.reason}")


def load():
    gid, fname = gist_info()
    g = api("GET", f"/gists/{gid}")
    f = g["files"].get(fname)
    if f is None:
        fail(f"Gist에 '{fname}' 파일이 없습니다.")
    return f.get("content") or ""


def store(text):
    gid, fname = gist_info()
    api("PATCH", f"/gists/{gid}", {"files": {fname: {"content": text}}})


# ------------------------------------------------------------------ 목록 파일
class Entry:
    def __init__(self, h, pcs, name):
        self.h, self.pcs, self.name = h, pcs, name

    def line(self):
        pcs = ",".join(self.pcs)
        return f"{self.h}  {pcs + '  ' if pcs else ''}# {self.name}"


def parse(text):
    """줄 목록: Entry 또는 그대로 둘 문자열(빈 줄·주석)."""
    rows = []
    for line in text.splitlines():
        body, _, memo = line.partition("#")
        tokens = body.split()
        if tokens and HASH_RE.match(tokens[0].lower()):
            pcs = [p.strip().upper() for t in tokens[1:] for p in t.split(",") if p.strip()]
            rows.append(Entry(tokens[0].lower(), list(dict.fromkeys(pcs)), memo.strip()))
        else:
            rows.append(line)
    return rows


def dump(rows):
    return "\n".join(r.line() if isinstance(r, Entry) else r for r in rows).strip("\n") + "\n"


def find(rows, name):
    found = [r for r in rows if isinstance(r, Entry) and r.name == name]
    if not found:
        fail(f"'{name}' 이(가) 목록에 없습니다. 'list'로 이름을 확인하세요.")
    return found[0]


def make_code(raw=None):
    if raw is not None:  # 입력 창과 같은 규칙: 영문·숫자만, 대문자, 4-4-4
        raw = "".join(c for c in raw.upper() if c.isascii() and c.isalnum())
        if len(raw) != 12:
            fail("passcode는 영문·숫자 12자리여야 합니다 (하이픈 제외).")
    else:
        raw = "".join(secrets.choice(ALPHABET) for _ in range(12))
    code = "-".join(raw[k:k + 4] for k in range(0, 12, 4))
    return code, hashlib.sha256((SALT + code).encode("utf-8")).hexdigest()


def norm_pc(pc):
    pc = pc.strip().upper()
    if not PC_RE.match(pc):
        fail(f"PC 번호 형식이 아닙니다: {pc}  (예: PC-711A-7DA4)")
    return pc


# ------------------------------------------------------------------ 명령
def cmd_list(rows):
    entries = [r for r in rows if isinstance(r, Entry)]
    if not entries:
        print("(등록된 사람이 없습니다)")
    for r in entries:
        print(f"- {r.name or '(이름 없음)'}: " + (", ".join(r.pcs) if r.pcs else "PC 미등록"))
    print(f"총 {len(entries)}명")


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, rest = args[0], args[1:]
    if cmd == "token":
        token(ask=True)
        load()
        print("토큰을 저장했고 Gist 접근을 확인했습니다.")
        return
    if cmd == "list":
        return cmd_list(parse(load()))
    if cmd not in ("add", "pc", "unpc", "remove"):
        fail(f"모르는 명령: {cmd}  ('python3 tools/passcode.py help' 참고)")
    if not rest:
        fail(f"이름을 입력하세요. 예: python3 tools/passcode.py {cmd} 홍길동")
    name = rest[0].replace("#", "").strip()
    rows = parse(load())
    if cmd == "add":
        if any(isinstance(r, Entry) and r.name == name for r in rows):
            fail(f"'{name}' 은(는) 이미 있습니다. 다른 이름을 쓰거나 먼저 remove 하세요.")
        code, h = make_code(rest[1] if len(rest) > 1 else None)
        if any(isinstance(r, Entry) and r.h == h for r in rows):
            fail("같은 passcode가 이미 등록되어 있습니다.")
        rows.append(Entry(h, [], name))
        store(dump(rows))
        print(f"추가했습니다: {name}")
        print(f"passcode (본인에게만 전달): {code}")
    elif cmd in ("pc", "unpc"):
        if len(rest) < 2:
            fail(f"PC 번호를 입력하세요. 예: python3 tools/passcode.py {cmd} 홍길동 PC-711A-7DA4")
        e, pc = find(rows, name), norm_pc(rest[1])
        if cmd == "pc":
            if pc in e.pcs:
                return print(f"이미 등록되어 있습니다: {name} → {', '.join(e.pcs)}")
            e.pcs.append(pc)
        else:
            if pc not in e.pcs:
                fail(f"{name}에게 {pc}는 등록되어 있지 않습니다. (등록: {', '.join(e.pcs) or '없음'})")
            e.pcs.remove(pc)
        store(dump(rows))
        print(f"PC {'등록' if cmd == 'pc' else '해제'}: {name} → {', '.join(e.pcs) or 'PC 미등록'}")
    elif cmd == "remove":
        e = find(rows, name)
        rows.remove(e)
        if not any(isinstance(r, Entry) for r in rows):
            fail("마지막 한 명은 지울 수 없습니다 (목록이 비면 모든 사용자가 실행할 수 없게 됩니다).")
        store(dump(rows))
        print(f"삭제했습니다: {name} (다음 실행부터 차단)")
    print("※ 앱에 반영되기까지 최대 5분 정도 걸릴 수 있습니다.")


if __name__ == "__main__":
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
