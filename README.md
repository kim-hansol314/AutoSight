# AutoSight — 이미지 인식 매크로 (Windows 10/11)

## 설치 / 빌드
1. Windows에 Python 3.10 이상 설치 (설치 시 "Add python.exe to PATH" 체크)
2. 이 폴더 전체를 Windows PC로 복사
3. `build.bat` 실행 → `dist\` 에 세 가지 생성 (관리자 권한 요청 포함)
   - `AutoSight.exe`: passcode 필요
   - `AutoSight_pclock.exe`: passcode + 등록된 PC에서만 실행 (passcode 공유 방지)
   - `AutoSight_nopass.exe`: passcode 없음 (배포하지 마세요)
   - 빌드 없이 바로 실행: `run.bat` (관리자 권한 cmd에서 실행 권장)

## 사용법
1. **설정** 버튼 → 매크로를 돌릴 창의 가운데 클릭 (ESC 취소)
2. 이미지 **추가** → 캡처 화면에서 찾을 부분 드래그 → Enter
3. 액션 **추가** → 클릭 / 드래그 / 키 입력 / 문자열 / 휠 / 대기 / 이미지 켜기·끄기 / 알림음 / 중지
4. 이미지·액션을 **우클릭**하면 세부 설정 (정확도, 인식 영역, 재인식 대기, 최대 횟수 등)
5. **START**(F7) / **STOP**(F8) — 키 이름 버튼을 누르면 단축키 변경

## 동작 방식
- 인식 주기마다 대상 창을 캡처 → 목록 **위쪽부터** 이미지 검색
- 찾으면 그 이미지의 액션을 순서대로 실행 → "처음부터 다시"(기본) 또는 "다음 이미지 계속"
- 액션 목록의 **못 찾았을 때** 탭: 그 이미지를 정해진 시간(기본 1000ms) 동안 연속으로 못 찾으면 실행 (계속 못 찾으면 그 간격으로 반복)

## 옵션 (오른쪽 위)
| 항목 | 비활성 | 활성 |
|---|---|---|
| 인식 | 창이 가려져도 인식 (최소화는 불가) | 화면에 보이는 그대로 인식 |
| 입력 | 창에 직접 메시지 전송, 마우스 자유 | 실제 마우스/키보드, 창이 앞으로 나옴 |

- 인식속도: 아주빠르게 ~ 아주느리게. 멀티 실행 시 렉이 생기면 느리게.
- 창 숨기기: 실행 중 대상 창을 화면 밖으로 이동 (중지하면 복귀)
- 비활성 입력이 안 먹는 프로그램(일부 게임 등)은 입력을 '활성'으로.

## 스크립트
- `scripts\<이름>\script.json` + `images\*.png` — 이 폴더만 압축해서 공유하면 됨
- 멀티 실행: AutoSight 폴더를 통째로 복사해서 각각 실행 (같은 폴더는 중복 실행 차단)

## 자동 테스트 (Windows)
관리자 PowerShell에서 `powershell -ExecutionPolicy Bypass -File tests\run_tests.ps1`
→ 테스트 창을 띄워 캡처·클릭·키·문자열·엔진·단축키·창 숨기기를 점검하고 `tests\out\result.txt`에 결과를 남깁니다.

## passcode (실행 잠금)
`AutoSight.exe`는 실행할 때 passcode를 입력해야 합니다. (`AutoSight_nopass.exe`는 passcode 없이 바로 실행 — 배포하지 마세요) passcode 목록은 GitHub Gist에 **해시값으로** 올려두고, 실행할 때마다 온라인으로 확인합니다.
인터넷이 안 되거나 목록을 읽지 못하면 실행되지 않습니다.

**처음 한 번 설정**
1. https://gist.github.com 에서 새 Gist 만들기 → 파일 이름 `autosight_passcodes.txt` → **Create secret gist**
2. 만든 Gist에서 **Raw** 버튼 → 주소창의 주소를 복사 후, 주소 중간의 긴 커밋 번호 부분을 빼서 아래 형태로 만듭니다.
   `https://gist.githubusercontent.com/<아이디>/<gist번호>/raw/autosight_passcodes.txt`
   (커밋 번호가 들어간 주소는 수정 전 내용에 고정되므로 꼭 빼야 합니다)
3. `core/auth_config.py`의 `CODES_URL`에 넣고 `build.bat`로 빌드

**passcode 발급 / 차단 — Mac 터미널에서 (GitHub 사이트에 들어갈 필요 없음)**
```
python3 tools/passcode.py add 홍길동                 # 새 passcode 발급 + Gist에 추가
python3 tools/passcode.py pc 홍길동 PC-711A-7DA4     # PC 등록 (PC 등록 버전용)
python3 tools/passcode.py unpc 홍길동 PC-711A-7DA4   # PC 등록 해제
python3 tools/passcode.py remove 홍길동              # 삭제 → 다음 실행부터 차단
python3 tools/passcode.py list                       # 목록 보기
python3 tools/passcode.py token                      # GitHub 토큰 다시 입력
```
- GitHub 토큰(gist 권한)은 `~/.config/autosight/github_token`에만 저장되고 exe에는 들어가지 않습니다.
- 바뀐 내용이 앱에 반영되기까지 GitHub 캐시 때문에 최대 5분 정도 걸릴 수 있습니다.
- "이 PC에서 기억하기"를 체크하면 다음부터 입력은 생략되지만 온라인 확인은 매번 합니다.
  기억된 값은 Windows 암호화(DPAPI)로 `%APPDATA%\AutoSight\passcode.bin`에 저장되어 다른 PC로 복사해도 쓸 수 없습니다.
  지우기: 관리 메뉴 → "이 PC에서 passcode 기억 지우기"

**PC 등록 버전 (`AutoSight_pclock.exe`) — 같은 passcode를 여러 명이 쓰지 못하게**
- passcode가 맞아도, Gist의 그 줄에 이 PC의 번호가 없으면 실행되지 않고 PC 번호(`PC-XXXX-XXXX`)가 표시됩니다.
- 사용자가 '복사' 버튼으로 PC 번호를 보내주면, 관리자가 Gist의 그 사람 줄에 붙입니다:
  `해시  PC-3F9A-B21C  # 홍길동` (여러 대 허용: `PC-3F9A-B21C,PC-7D20-11E4`)
- 사용자는 '다시 확인'을 누르면 실행됩니다 (Gist 반영까지 최대 5분). PC를 바꾸면 번호를 바꿔 넣으면 됩니다.
- PC 번호는 Windows 설치마다 고유한 값에서 만들어지므로 Windows를 다시 설치하면 바뀝니다.
- 같은 Gist를 일반 버전과 함께 씁니다. 일반 버전(`AutoSight.exe`)은 PC 번호를 무시합니다.
