"""Windows 작업 스케줄러(schtasks) 읽기 — 인아·도담·복희의 status.py 가 같은 코드를 따로 갖고 있던 것을 모았다.

읽기만 한다. 실패하면 TasksError 로 이유를 알려, '예약 작업이 없음'과 '못 읽음'이 구별되게 한다.
"""
import csv
import io
import subprocess


# 예약 작업 '마지막 결과' 코드 → 사람 말 (인아·도담·복희 status.py 공통)
RESULT = {"0": "성공", "1": "실패(오류로 종료)", "267009": "실행 중", "267011": "아직 실행 안 됨",
          "267014": "강제 종료됨(시간 초과 또는 수동 중지)", "3221225786": "창 닫힘/Ctrl+C로 중단"}


class TasksError(RuntimeError):
    pass


def read_tasks(match, timeout=60):
    """이름이 match(작업 이름 → 참/거짓)에 맞는 예약 작업을 [{name, state, last_run, last_result, next_run}] 로.
    한국어·영어 Windows 의 열 이름을 모두 읽는다. 같은 이름은 한 번만."""
    try:
        res = subprocess.run(["schtasks", "/query", "/fo", "csv", "/v"], capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise TasksError(f"schtasks 가 {timeout}초 안에 끝나지 않았습니다") from None
    except Exception as e:
        raise TasksError(str(e)) from None
    raw = res.stdout.decode("cp949", errors="replace")
    if res.returncode != 0 or not raw.strip():
        err = res.stderr.decode("cp949", errors="replace").strip()[:200]
        raise TasksError(f"schtasks 종료 코드 {res.returncode}{' — ' + err if err else ''}")
    rows = list(csv.reader(io.StringIO(raw)))
    idx = {k: i for i, k in enumerate(rows[0])} if rows else {}

    def col(r, *names):
        for n in names:
            if n in idx and idx[n] < len(r):
                return r[idx[n]]
        return ""

    out, seen = [], set()
    for r in rows[1:]:
        name = col(r, "작업 이름", "TaskName").strip("\\")
        if not match(name) or name in seen:
            continue
        seen.add(name)
        out.append({"name": name, "state": col(r, "예약된 작업 상태", "Scheduled Task State"),
                    "last_run": col(r, "마지막 실행 시간", "Last Run Time"),
                    "last_result": col(r, "마지막 결과", "Last Result"),
                    "next_run": col(r, "다음 실행 시간", "Next Run Time")})
    return out
