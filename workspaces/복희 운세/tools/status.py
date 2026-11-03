"""복희(오늘도복마니 운영)용 상태 점검 — 읽기만 한다. 실행·업로드·수정하지 않는다.

사용법:
  python tools/status.py           # 예약 작업 결과, 최근 발행 기록, 오늘 산출물, 로그 오류
  python tools/status.py --days 7  # 최근 7일 발행 기록
"""
import argparse
import csv
import io
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

PROJECT = Path(r"C:\Users\ezguy\Downloads\안티운세")
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨", "267014": "강제 종료됨"}


def tasks():
    try:
        raw = subprocess.run(["schtasks", "/query", "/fo", "csv", "/v"], capture_output=True,
                             timeout=60).stdout.decode("cp949", errors="replace")
    except Exception as e:
        print(f"예약 작업을 읽지 못했습니다: {e}\n")
        return
    rows = list(csv.reader(io.StringIO(raw)))
    idx = {k: i for i, k in enumerate(rows[0])} if rows else {}
    col = lambda r, *ns: next((r[idx[n]] for n in ns if n in idx and idx[n] < len(r)), "")
    seen = set()
    print("■ 예약 작업 (AntiFortune)")
    for r in rows[1:]:
        name = col(r, "작업 이름", "TaskName").strip("\\")
        if not name.startswith("AntiFortune") or name in seen:
            continue
        seen.add(name)
        code = col(r, "마지막 결과", "Last Result")
        print(f"  {name} | {col(r, '예약된 작업 상태', 'Scheduled Task State')} | 마지막 {col(r, '마지막 실행 시간', 'Last Run Time')} "
              f"→ {RESULT.get(code, code)} | 다음 {col(r, '다음 실행 시간', 'Next Run Time')}")
    print()


def history(days):
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    try:
        h = json.loads((PROJECT / "history.json").read_text(encoding="utf-8"))
    except Exception as e:
        print(f"history.json 읽기 실패: {e}\n")
        return
    recent = [x for x in h if x.get("date", "") >= since]
    print(f"■ 최근 {days}일 발행 기록 ({len(recent)}건)")
    titles = {}
    for x in h:
        titles.setdefault(x.get("title"), []).append(x.get("date"))
    for x in recent:
        dup = [d for d in titles.get(x.get("title"), []) if d != x.get("date")]
        mark = f" ⚠️ 같은 제목 {', '.join(dup)}에도 발행" if dup else ""
        print(f"  {x.get('date')} {x.get('slot'):<8} [{x.get('type')}] {x.get('title')}{mark}")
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


p = argparse.ArgumentParser()
p.add_argument("--days", type=int, default=3)
a = p.parse_args()
tasks()
history(a.days)
outputs_and_log()
