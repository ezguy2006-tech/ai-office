# AI 오피스

Windows PC 에서 돌리는 **AI 직원 11명의 사무실**입니다. 웹 화면에서 직원에게 일을 시키면, 서버가 직원마다 Claude CLI 를 실행해 실제로 조사·기획·점검을 하고 결과를 직원 폴더에 저장합니다.
팀장(한결)에게 시키면 팀원에게 나눠 주고 검수까지 하며, 기획·보고서는 팀장 결재를 거쳐 각 자동화 폴더로 전달됩니다.

- 서버: `server.js` (Node.js 18+, 외부 npm 패키지 없음) · 화면: `public/` · 내 PC(127.0.0.1:4321)에서만 접속
- 직원 규칙: `workspaces/<직원 폴더>/CLAUDE.md` · 직원 도구: `workspaces/*/tools/*.py` (Python)
- 설정: `config.json` (`config.example.json` 을 복사, **저장소에 올리지 않음**)

## 빠른 시작

1. Node.js 와 Claude CLI 를 설치하고 `claude` → `/login` 으로 한 번 로그인
2. `config.example.json` 을 `config.json` 으로 복사하고 경로·키를 고침
3. `시작.bat` 더블클릭 → http://localhost:4321

자세한 순서는 [docs/설치.md](docs/설치.md).

## 켜고 끄기

| 파일 | 하는 일 |
|---|---|
| `시작.bat` | 서버를 켜고 브라우저를 엶 (이미 켜져 있으면 브라우저만) |
| `자동시작.vbs` | 창 없이 백그라운드로 켬 — 시작프로그램(`shell:startup`)에 바로가기를 두면 로그인 때 자동 실행, 기록은 `data/server.log` |
| `끄기.bat` | 백그라운드 서버 끄기 |

예약 작업(매일 정해진 시각에 직원에게 일 시키기)은 서버가 켜져 있을 때만 돕니다.

## 화면에서 하는 일

| 하고 싶은 일 | 방법 |
|---|---|
| 한 사람에게 시키기 | 직원 클릭 → 대화창에 입력 (키보드: Tab 으로 고르고 Enter) |
| 여러 사람에게 나눠 시키기 | **팀장(한결)** 에게 시키기 → 분배 → 실행 → 검수(수정 요청 1회) → 최종 보고 |
| 직원의 일하는 방식 바꾸기 | 대화창 **작업 가이드** 탭 (= `CLAUDE.md`) |
| 결과물 보기 | 대화창 **결과물** 탭 |
| 그림 위치 맞추기 · 휴대폰 알림 | 오른쪽 위 **배치 편집** · **🔔 알림**(ntfy) |
| 서버 없이 화면만 보기 | `public` 폴더를 정적 서버로 열고 주소 끝에 `?demo` |

직원 권한은 기본으로 자기 폴더 안 파일 읽기·쓰기, 웹 검색·페이지 읽기, 설치된 스킬, `python` 실행입니다(`config.json` 의 `defaultTools`·직원별 `tools`). 3D 사무실(🐸 claude-3d-frog-office)은 별도 프로그램이고, 없으면 🖼️ 그림 사무실 화면을 씁니다.

## 문서

- [docs/설치.md](docs/설치.md) — 새 PC 설치 순서, 비밀값 주의
- [docs/구조.md](docs/구조.md) — 요청 → 직원 실행 → 화면·기록·결재·자동화 폴더까지의 흐름, 데이터 파일 위치
- [docs/직원.md](docs/직원.md) — 직원 11명의 역할·폴더·도구·결재 여부
- [docs/설정값.md](docs/설정값.md) — `config.json` 의 모든 키(agents, schedules, providers …)
- [docs/확인필요.md](docs/확인필요.md) — 코드와 문서가 다르거나 이상해 보이는 곳 목록
- `컨셉_및_이미지프롬프트.md` — 그림 사무실·초상화 이미지 프롬프트

## 테스트

```bash
node --test tests/server
```

```bash
py -m pytest tests
```

위는 서버(예약·결재·기록·작업 대기열), 아래는 파이썬 도구(`yt_tool.py`, 인스타 도구) 테스트입니다. 실제 Claude CLI·YouTube·Instagram·GitHub 는 호출하지 않습니다.
