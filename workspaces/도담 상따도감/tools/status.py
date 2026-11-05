"""도담(상따도감 운영)용 상태 점검 도구 — 읽기만 한다. 아무것도 실행·수정하지 않는다.

사용법:
  python tools/status.py              # 오늘 상태 요약 (예약 작업, 오늘 로그 오류, 산출물, 실패 대본)
  python tools/status.py --date 2026-10-24
  python tools/status.py log [--date 2026-10-24] [--lines 60]   # 그날 로그 끝부분
"""
import argparse
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import common  # noqa: E402
import win_tasks  # noqa: E402

PROJECT = Path(r"C:\Users\ezguy\Downloads\클로드\업무자동화")
LOGS = PROJECT / "logs"
OUT = PROJECT / "stock_out"
WORK = PROJECT / "stock_work"

# 예약 작업 결과 코드 → 사람 말
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨",
          "267014": "강제 종료됨(시간 초과 또는 수동 중지)", "3221225786": "창 닫힘/Ctrl+C로 중단"}


def tasks():
    try:
        found = win_tasks.read_tasks(lambda name: "상따도감" in name)
    except win_tasks.TasksError as e:
        print(f"예약 작업을 읽지 못했습니다: {e}")
        return
    print("■ 예약 작업 (상따도감)")
    for t in found:
        print(f"  {t['name']} | 상태 {t['state']} "
              f"| 마지막 실행 {t['last_run']} → {RESULT.get(t['last_result'], t['last_result'])} "
              f"| 다음 {t['next_run']}")
    if not found:
        print("  상따도감 예약 작업이 없습니다 (지워졌거나 이름이 바뀜)")
    print()


def summary(date):
    print(f"■ {date} 로그")
    logf = LOGS / f"stock_{date}.log"
    if logf.exists():
        lines = logf.read_text(encoding="utf-8", errors="replace").splitlines()
        bad = [l for l in lines if any(k in l for k in ("Traceback", "Error", "오류", "실패", "RuntimeError", "✗"))]
        print(f"  {logf.name}: {len(lines)}줄, 오류·실패 표시 {len(bad)}줄")
        for l in bad[-8:]:
            print(f"    {l[:160]}")
        print(f"  마지막 줄: {lines[-1][:160] if lines else '(비어 있음)'}")
    else:
        print(f"  {logf.name} 없음 (그날 실행 기록 없음)")
    print()

    print(f"■ {date} 산출물 (stock_out/{date})")
    d = OUT / date
    if d.exists():
        for f in sorted(d.iterdir()):
            print(f"  {f.name} ({f.stat().st_size:,} bytes)")
    else:
        print("  없음")
    print()

    print("■ 최근 대본 검증 실패 파일 (*.FAILED.json, 최근 5개)")
    fails = sorted(WORK.rglob("*.FAILED.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:5] if WORK.exists() else []
    for f in fails:
        print(f"  {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M} {f.relative_to(PROJECT)}")
    if not fails:
        print("  없음")


def main(argv=None):
    common.setup_stdout()
    p = argparse.ArgumentParser()
    p.add_argument("cmd", nargs="?", default="summary", choices=["summary", "log"])
    p.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    p.add_argument("--lines", type=int, default=60)
    a = p.parse_args(argv)

    if a.cmd == "log":
        f = LOGS / f"stock_{a.date}.log"
        print("\n".join(f.read_text(encoding="utf-8", errors="replace").splitlines()[-a.lines:]) if f.exists() else f"{f} 없음")
    else:
        tasks()
        summary(a.date)


if __name__ == "__main__":
    main()
