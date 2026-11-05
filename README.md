# AI 오피스

Windows PC 에서 돌리는 **AI 직원 10명의 사무실**입니다. 웹 화면에서 직원에게 일을 시키면, 서버가 직원마다 Claude CLI 를 실행해 조사·기획·점검을 하고 결과를 직원 폴더에 저장합니다.
팀장(한결)에게 시키면 팀원에게 나눠 주고 검수까지 하며, 기획·보고서는 팀장 결재를 거쳐 각 자동화 폴더로 전달됩니다.

## 1분 만에 실행

| 순서 | 할 일 | 명령 / 방법 | 확인 |
|---|---|---|---|
| 1 | Node.js 18+ 와 Claude CLI 설치 | `npm install -g @anthropic-ai/claude-code` | `node -v` · `claude --version` |
| 2 | Claude 로그인 (한 번만) | `claude` 실행 → `/login` | 직원이 "로그인이 필요합니다"를 안 냄 |
| 3 | 설정 파일 만들기 | `copy config.example.json config.json` → 메모장으로 열어 경로·키 고치기 | JSON 이 올바른지 (서버가 켜질 때 알려 줌) |
| 4 | 켜기 | **`시작.bat`** 더블클릭 | 브라우저에 http://localhost:4321 |
| 5 | 일 시키기 | 직원 클릭 → 입력 → Enter | 답이 실시간으로 나옴 |

> ⚠️ `config.json`(키 포함), `.env`, `data/` 는 저장소에 올리지 않습니다(`.gitignore`). 자세한 설치: [docs/설치.md](docs/설치.md)

## 폴더 구조

| 위치 | 무엇이 있나 | 직접 고치나요? |
|---|---|---|
| `server.js` | 서버 전체 (Node, 외부 패키지 없음) | 거의 안 함 |
| `public/` | 웹 화면 (`index.html` · `app.js` · `style.css` · `images/`) | 그림만 |
| `config.example.json` | 설정 예시 (직원 10명) | 아니요 (복사해서 씀) |
| `config.json` | **내 설정** (직원·경로·외부 모델 키) — 직접 만듦 | ✅ 서버를 끄고 고침 |
| `workspaces/<직원 폴더>/` | 직원 한 명의 작업 공간 — `CLAUDE.md`(직원 규칙), 결과물, `tools/`(파이썬 도구), `결재/` 기록 | `CLAUDE.md` 는 화면의 "작업 가이드" 탭에서 |
| `shared/` | 파이썬 도구들이 함께 쓰는 공통 코드 (토큰 가리기·유튜브·인스타·예약 작업 읽기) | 아니요 |
| `tests/` | 자동 테스트 — `server`(Node) · `shared` · `yt_tool` · `insta` · `tools`(pytest) | 아니요 |
| `docs/` | 설명서 (아래 표) | 읽기 |
| `data/` | 대화 기록 · 세션 · 서버 로그 — **서버가 자동으로 만듦** | 아니요 (비밀) |
| `시작.bat` · `끄기.bat` · `자동시작.vbs` | 켜기 · 끄기 · 로그인 때 자동 실행 | 아니요 |
| `컨셉_및_이미지프롬프트.md` | 그림 사무실 이미지 프롬프트 | 아니요 |

## 켜고 끄기

| 하고 싶은 일 | 방법 |
|---|---|
| 켜고 화면 열기 | `시작.bat` (이미 켜져 있으면 브라우저만 열림) |
| 창 없이 백그라운드로 켜기 | `자동시작.vbs` — 시작프로그램(`Win+R` → `shell:startup`)에 바로가기를 두면 로그인 때 자동 실행. 기록은 `data\server.log` |
| 끄기 | `끄기.bat` |
| 설정을 고친 뒤 반영 | `끄기.bat` → `시작.bat` (서버는 켤 때만 설정을 읽음) |
| 최신 코드 받기 | `git pull origin main` 후 `끄기.bat` → `시작.bat` |

앱의 예약 실행(정해진 시각에 자동으로 일 시키기)은 **꺼져 있습니다**. 일은 화면에서 직접 시킵니다.

## 화면에서 하는 일

| 하고 싶은 일 | 방법 |
|---|---|
| 한 사람에게 시키기 | 직원 클릭 → 대화창에 입력 (키보드: Tab 으로 고르고 Enter) |
| 여러 사람에게 나눠 시키기 | **팀장(한결)** 에게 시키기 → 분배 → 실행 → 검수(수정 요청 1회) → 최종 보고 |
| 직원의 일하는 방식 바꾸기 | 대화창 **작업 가이드** 탭 (= 그 직원 폴더의 `CLAUDE.md`) |
| 결과물 보기 | 대화창 **결과물** 탭 |
| 그림 위치 · 휴대폰 알림 | 오른쪽 위 **배치 편집** · **🔔 알림**(ntfy) |
| 서버 없이 화면만 보기 | `public` 폴더를 정적 서버로 열고 주소 끝에 `?demo` (가짜 데이터) |

## 직원 10명

| 이름 | 하는 일 | 폴더 (`workspaces/…`) |
|---|---|---|
| 한결 | 팀장 — 분배·검수·결재 | `한결 팀장` |
| 정민 · 하루 · 소라 · 유키 | 정치 · 일본 기술 · 핫이슈 · 노후 머니 (유튜브 소재·대본 기획, 결재 대상) | `정민 정치` · `하루 일본기술` · `소라 핫이슈` · `유키 노후머니` |
| 도담 | 상따도감 자동화 점검 | `도담 상따도감` |
| 데이 | 유튜브·인스타 통합 일일 보고 | `데이 유튜브분석` |
| 인아 | 인스타 3계정 점검·주제 관리 | `인아 인스타그램` |
| 복희 | 운세 쇼츠(오늘도복마니) 점검·개선 | `복희 운세` |
| 세나 | 인스타 @sgiiin_o · 릴스 | `세나 승진인스타` |

역할·도구·결재 여부 전체: [docs/직원.md](docs/직원.md)

## 직원 도구 실행 (파이썬)

도구는 **그 직원 폴더에서** 실행합니다 (`py` 가 안 되면 `python`). 직원이 대화 중에 직접 실행하기도 합니다.

```bash
cd workspaces\정민 정치
```

```bash
py tools\yt_tool.py search "검색어" --days 2
```

| 도구 | 하는 일 | 대표 명령 |
|---|---|---|
| `yt_tool.py` (정민·소라·하루·유키·복희) | 유튜브 조사·성과·겹침 검사 | `search` · `check` · `mine` · `perf` · `radar` · `transcript` |
| `status.py` (인아·도담·복희) | 자동화가 잘 돌았는지 점검 (읽기만) | `py tools\status.py` |
| `channels.py` · `insta.py` (데이) | 유튜브 6채널·인스타 계정 집계 | `snapshot` → `report` |
| `check_account.py` · `check_views.py` (인아) | 인스타 계정·게시물 수치 | `py tools\check_views.py` |
| `github_queue.py` · `sim_github_pick.py` (인아) | a계정 깃허브 후보 관리·모의 점검 | `list` · `check <번호>` |
| `compare.py` · `newcard_stats.py` (복희) | 레퍼런스·새 카드 비교 | `collect` → `report` |
| `make_reel.py` (세나) | 릴스 제작 (결재 승인 후에만) | `py tools\make_reel.py reels\...\reel.json` |
| `run_post.py` (인아) | ⚠️ **실제 게시** — 직접 지시할 때만 | `py tools\run_post.py <a|b|c>` |

필요한 파이썬 패키지: `py -m pip install yt-dlp requests python-dotenv Pillow` (릴스는 `ffmpeg` 도)

## 테스트

| 대상 | 명령 |
|---|---|
| 서버 (예약·결재·기록·작업 대기열·오류 처리) | `node --test tests/server` |
| 파이썬 도구 전체 | `py -m pytest tests` (`pip install pytest` 필요) |
| 둘 다 한 번에 | `테스트.bat` 더블클릭 |

실제 Claude CLI · YouTube · Instagram · GitHub 는 호출하지 않습니다.

## 문제가 생기면

| 증상 | 원인 | 해결 |
|---|---|---|
| 서버가 켜지자마자 꺼지고 "설정 파일이 없습니다" | `config.json` 이 없음 | `copy config.example.json config.json` |
| "config.json 이 올바른 JSON 이 아닙니다" | 쉼표·따옴표 실수 | 메모장으로 고치거나 백업(`config.json.bak*`)으로 되돌리기 |
| 직원이 "Claude CLI 로그인이 필요합니다" | 로그인 안 됨 | `claude` 실행 → `/login` |
| "이미 실행 중입니다" | 서버가 이미 켜져 있음 | 정상 — http://localhost:4321 로 접속 |
| 설정을 고쳤는데 그대로 | 서버가 켤 때만 읽음 | `끄기.bat` → `시작.bat` |
| 인스타 도구가 "토큰 만료(코드 190)" | 토큰 기간 만료 | 새 토큰을 insta-cardnews 의 `.env` 에 넣기 |
| 인스타 도구가 "요청 한도 초과" | 짧은 시간에 너무 많이 호출 | 한참 뒤 다시 |
| 도구가 "찾지 못했습니다" | 자동화 폴더(`클로드\insta-cardnews` 등) 경로가 다른 PC | 도구 맨 위의 경로 상수를 이 PC 경로로 |

## 문서

| 문서 | 내용 |
|---|---|
| [docs/설치.md](docs/설치.md) | 새 PC 설치 순서, 비밀값 주의 |
| [docs/구조.md](docs/구조.md) | 요청 → 직원 실행 → 화면·기록·결재·자동화 폴더까지의 흐름, 데이터 파일 위치 |
| [docs/직원.md](docs/직원.md) | 직원 10명의 역할·폴더·도구·결재 여부 |
| [docs/설정값.md](docs/설정값.md) | `config.json` 의 모든 키 |
| [docs/분석.md](docs/분석.md) | 도구가 숫자에 붙이는 신뢰도 경고(표본·치우침·비교 기준)와 직원의 분석 원칙 |
| [docs/수정내역.md](docs/수정내역.md) | 숨은 오류 수정·중복 정리의 **전후 비교표** |
| [docs/확인필요.md](docs/확인필요.md) | 코드와 문서가 다르거나 이상해 보이는 곳 |
