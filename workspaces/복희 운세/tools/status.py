"""복희(오늘도복마니 운영)용 상태 점검 — 읽기만 한다. 실행·업로드·수정하지 않는다.

사용법:
  python tools/status.py           # 예약 작업 결과, 최근 발행 기록, 오늘 산출물, 로그 오류
  python tools/status.py --days 7  # 최근 7일 발행 기록
"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import common  # noqa: E402
import win_tasks  # noqa: E402

PROJECT = Path(r"C:\Users\ezguy\Downloads\안티운세")
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨", "267014": "강제 종료됨"}


def tasks():
    try:
        found = win_tasks.read_tasks(lambda name: name.startswith("AntiFortune"))
    except win_tasks.TasksError as e:
        print(f"예약 작업을 읽지 못했습니다: {e}\n")
        return
    print("■ 예약 작업 (AntiFortune)")
    for t in found:
        print(f"  {t['name']} | {t['state']} | 마지막 {t['last_run']} "
              f"→ {RESULT.get(t['last_result'], t['last_result'])} | 다음 {t['next_run']}")
    if not found:
        print("  AntiFortune 로 시작하는 예약 작업이 없습니다 (지워졌거나 이름이 바뀜)")
    print()


def history(days):
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        h = json.loads((PROJECT / "history.json").read_text(encoding="utf-8"))
    except Exception as e:
        print(f"history.json 읽기 실패: {e}\n")
        return
    if not isinstance(h, list):
        print("history.json 이 목록 형식이 아닙니다\n")
        return
    h = [x for x in h if isinstance(x, dict)]  # 항목이 글자·null 이어도 건너뛴다
    recent = [x for x in h if str(x.get("date") or "") >= since]
    print(f"■ 최근 {days}일 발행 기록 ({len(recent)}건)")
    titles = {}
    for x in h:
        titles.setdefault(x.get("title"), []).append(x.get("date"))
    for x in recent:
        dup = [d for d in titles.get(x.get("title"), []) if d != x.get("date")]
        mark = f" ⚠️ 같은 제목 {', '.join(dup)}에도 발행" if dup else ""
        print(f"  {x.get('date')} {str(x.get('slot')):<8} [{x.get('type')}] {x.get('title')}{mark}")
    print()


def outputs_and_log():
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"■ 오늘 산출물 (output/{today}_*)")
    dirs = sorted((PROJECT / "output").glob(f"{today}*"))
    if not dirs:
        print("  없음 (아직 발행 전이거나 생성 실패)")
    for d in dirs:
        mp4 = [f.name for f in d.glob("shorts_*.mp4")]
        print(f"  {d.name}: {'영상 ' + mp4[0] if mp4 else '⚠️ 영상 없음'} / 파일 {len(list(d.iterdir()))}개")
    log = PROJECT / "pipeline.log"
    if log.exists():
        age_days = (datetime.now() - datetime.fromtimestamp(log.stat().st_mtime)).days
        if age_days >= 2:
            print(f"\n⚠️ pipeline.log 는 {age_days}일째 갱신 없음 — 현재 파이프라인은 이 파일에 기록하지 않음. 아래 '오류 0줄'은 신뢰 불가")
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        bad = [l for l in lines[-400:] if any(k in l for k in ("Traceback", "Error", "실패", "[!]"))]
        print(f"\n■ pipeline.log 최근 오류 표시 {len(bad)}줄 (마지막 400줄 중)")
        for l in bad[-6:]:
            print(f"  {l[:160]}")
        print(f"  마지막 줄: {lines[-1][:160] if lines else ''}")


def main(argv=None):
    common.setup_stdout()
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=3)
    a = p.parse_args(argv)
    tasks()
    history(a.days)
    outputs_and_log()


if __name__ == "__main__":
    main()
