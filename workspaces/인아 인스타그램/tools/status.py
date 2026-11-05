"""인아(인스타 3계정 운영)용 상태 점검 도구 — 읽기만 한다. 아무것도 실행·게시·수정하지 않는다.

사용법:
  python tools/status.py            # 예약 작업, 계정별 최근 게시 결과, 남은 주제 수
  python tools/status.py --runs 10  # 계정별 최근 실행 10건까지
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import common  # noqa: E402
import win_tasks  # noqa: E402
from common import scrub  # noqa: E402

PROJECT = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
LOG = PROJECT / "auto_post_log.txt"
ACCOUNTS = {"a": "@seonggihu2 (AI 부업)", "b": "@gimsarang581 (짠테크·앱테크)", "c": "@kissvery968 (다이어트)"}
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨",
          "267014": "강제 종료됨", "3221225786": "창 닫힘/중단"}


def tasks():
    try:
        found = win_tasks.read_tasks(lambda name: name.startswith("InstaAuto"))
    except win_tasks.TasksError as e:
        print(f"예약 작업을 읽지 못했습니다: {e}\n")
        return
    print("■ 예약 작업 (InstaAuto)")
    for t in found:
        print(f"  {t['name']} | {t['state']} | 마지막 {t['last_run']} "
              f"→ {RESULT.get(t['last_result'], t['last_result'])} | 다음 {t['next_run']}")
    if not found:
        print("  InstaAuto 로 시작하는 예약 작업이 없습니다 (지워졌거나 이름이 바뀜)")
    print()


def runs(limit):
    """로그를 실행 단위로 나눈다: '[auto_post] x: topic id=' 줄에서 시작해 '게시 완료' 또는 마지막 오류 줄로 끝난다."""
    if not LOG.exists():
        print("auto_post_log.txt 없음\n")
        return
    lines = LOG.read_text(encoding="utf-8", errors="replace").splitlines()
    blocks = []
    for line in lines:
        m = re.match(r"\[auto_post\] ([abc]): topic id=(\d+) (.*)", line)
        g = re.match(r"\[auto_post\] ([abc]): 깃허브 주제 (#\d+ .*)", line)
        if m:
            blocks.append({"acc": m.group(1), "topic": m.group(2), "title": m.group(3).strip("'\"").replace("\\n", " "),
                           "ok": None, "err": ""})
        elif g:
            blocks.append({"acc": g.group(1), "topic": "깃허브", "title": g.group(2), "ok": None, "err": ""})
        elif blocks:
            if "게시 완료" in line:
                blocks[-1]["ok"] = line.split("게시 완료", 1)[1].strip()
            elif re.match(r"^\w*(Error|Exception)\b", line) or line.startswith("RuntimeError"):
                blocks[-1]["err"] = scrub(line)[:220]
    print("■ 계정별 최근 실행 (로그에 시각이 없어 순서로만 표시, 아래가 최신)")
    for k, label in ACCOUNTS.items():
        mine = [b for b in blocks if b["acc"] == k][-limit:]
        print(f"  {k} {label}")
        for b in mine:
            state = f"✅ 게시 {b['ok']}" if b["ok"] else f"❌ {b['err'] or '끝까지 기록 없음(중단)'}"
            print(f"    주제 {b['topic']} '{b['title']}' → {state}")
    print()


def topics():
    print("■ 남은 주제 (일요일 19:00 리필: 미사용 6개 미만이면 10개 추가)")
    for k, label in ACCOUNTS.items():
        f = PROJECT / f"topics_{k}.json"
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
            print(f"  {k} {label}: 미사용 {sum(not x.get('used') for x in t)} / 전체 {len(t)}")
        except Exception as e:
            print(f"  {k}: 읽기 실패 {e}")


def main(argv=None):
    common.setup_stdout()
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=4)
    a = p.parse_args(argv)
    tasks()
    runs(a.runs)
    topics()


if __name__ == "__main__":
    main()
