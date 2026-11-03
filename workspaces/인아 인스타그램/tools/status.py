"""인아(인스타 3계정 운영)용 상태 점검 도구 — 읽기만 한다. 아무것도 실행·게시·수정하지 않는다.

사용법:
  python tools/status.py            # 예약 작업, 계정별 최근 게시 결과, 남은 주제 수
  python tools/status.py --runs 10  # 계정별 최근 실행 10건까지
"""
import argparse
import csv
import io
import json
import re
import subprocess
import os
import sys
from pathlib import Path

PROJECT = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
LOG = PROJECT / "auto_post_log.txt"
ACCOUNTS = {"a": "@seonggihu2 (AI 부업)", "b": "@gimsarang581 (짠테크·앱테크)", "c": "@kissvery968 (다이어트)"}
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨",
          "267014": "강제 종료됨", "3221225786": "창 닫힘/중단"}


def scrub(text):
    """로그 줄에 토큰(access_token=… 또는 IG_TOKEN_* 값)이 있으면 가린다"""
    text = re.sub(r"(access_token=)[^&\s'\"]+", r"\1***", str(text))
    for k, v in os.environ.items():
        if k.startswith("IG_TOKEN_") and v and len(v) >= 8:
            text = text.replace(v, "***")
    return text


def tasks():
    try:
        res = subprocess.run(["schtasks", "/query", "/fo", "csv", "/v"], capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        print("예약 작업을 읽지 못했습니다: schtasks 가 60초 안에 끝나지 않았습니다\n")
        return
    except Exception as e:
        print(f"예약 작업을 읽지 못했습니다: {e}\n")
        return
    raw = res.stdout.decode("cp949", errors="replace")
    if res.returncode != 0 or not raw.strip():
        err = res.stderr.decode("cp949", errors="replace").strip()[:200]
        print(f"예약 작업을 읽지 못했습니다: schtasks 종료 코드 {res.returncode}{' — ' + err if err else ''}\n")
        return
    rows = list(csv.reader(io.StringIO(raw)))
    idx = {k: i for i, k in enumerate(rows[0])} if rows else {}

    def col(r, *names):
        for n in names:
            if n in idx and idx[n] < len(r):
                return r[idx[n]]
        return ""

    seen = set()
    print("■ 예약 작업 (InstaAuto)")
    for r in rows[1:]:
        name = col(r, "작업 이름", "TaskName").strip("\\")
        if not name.startswith("InstaAuto") or name in seen:
            continue
        seen.add(name)
        code = col(r, "마지막 결과", "Last Result")
        print(f"  {name} | {col(r, '예약된 작업 상태', 'Scheduled Task State')} | 마지막 {col(r, '마지막 실행 시간', 'Last Run Time')} "
              f"→ {RESULT.get(code, code)} | 다음 {col(r, '다음 실행 시간', 'Next Run Time')}")
    if not seen:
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
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=int, default=4)
    a = p.parse_args(argv)
    tasks()
    runs(a.runs)
    topics()


if __name__ == "__main__":
    main()
