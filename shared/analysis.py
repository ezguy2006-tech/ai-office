"""분석 도구 공통: 숫자를 '얼마나 믿을 수 있는지'까지 함께 보여 주는 작은 계산 모음 (외부 패키지 없음).

직원(비서)이 도구 출력을 그대로 보고서에 옮기므로, 표본이 적거나 한두 영상에 치우친 숫자에는
도구가 먼저 경고를 붙인다. 판단 기준은 docs/분석.md 에 있다.
"""
import statistics
from datetime import datetime

ENOUGH = 10    # 이 이상이면 '충분'
MINIMUM = 5    # 이 미만이면 '표본 부족'
SKEW_FACTOR = 5  # 최고 값이 중앙값의 이 배수 이상이면 '치우침'


def fmt_num(x):
    """정수면 1,025 / 소수가 있으면 12.5 — 중앙값이 12.5 인데 12 로 반올림돼 배수 계산과 어긋나 보이는 것을 막는다."""
    if x is None:
        return "?"
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.1f}"


def clean(values):
    """None·글자·불리언을 뺀 숫자 목록"""
    return [v for v in (values or []) if isinstance(v, (int, float)) and not isinstance(v, bool)]


def grade(n, enough=ENOUGH, minimum=MINIMUM):
    """표본 수 등급: '충분' / '참고용' / '표본 부족'"""
    if n >= enough:
        return "충분"
    if n >= minimum:
        return "참고용"
    return "표본 부족"


def sample_note(n, unit="편", enough=ENOUGH, minimum=MINIMUM):
    """'표본 7편 — 참고용(10편 미만)' 처럼 한 줄 설명"""
    g = grade(n, enough, minimum)
    if g == "충분":
        return f"표본 {n}{unit} — 충분"
    limit = enough if g == "참고용" else minimum
    advice = "결론을 내리지 말고 추세만 참고" if g == "표본 부족" else "단정하지 말고 참고용으로"
    return f"표본 {n}{unit} — {g}({limit}{unit} 미만, {advice})"


def describe(values):
    """n·중앙값·평균·최소·최대·상위1편 비중. 값이 없으면 None."""
    v = sorted(clean(values))
    if not v:
        return None
    total = sum(v)
    return {"n": len(v), "median": statistics.median(v), "mean": total / len(v), "min": v[0], "max": v[-1],
            "top_share": (v[-1] / total) if total > 0 else None}


def skew_note(values, factor=SKEW_FACTOR):
    """최고 값이 중앙값보다 훨씬 크면 평균이 한두 편에 끌려간 것이므로 알린다. 문제 없으면 None."""
    d = describe(values)
    if not d or d["n"] < 3 or d["median"] <= 0:
        return None
    ratio = d["max"] / d["median"]
    if ratio < factor:
        return None
    return (f"최고 {fmt_num(d['max'])}이 중앙값 {fmt_num(d['median'])}의 {ratio:.0f}배 — 평균 {fmt_num(d['mean'])}은 일부 영상에 치우쳤으니 "
            "중앙값을 기준으로 보세요")


def gap_days(current_date, old_date):
    """두 날짜(YYYY-MM-DD 문자열) 사이 일수. 형식이 이상하면 None."""
    try:
        return (datetime.strptime(current_date, "%Y-%m-%d") - datetime.strptime(old_date, "%Y-%m-%d")).days
    except (TypeError, ValueError):
        return None


def change_label(days):
    """'전일 대비' 는 정말 하루 전 자료일 때만 쓴다. 그 밖에는 실제 간격을 적는다."""
    if days == 1:
        return "전일 대비"
    if days is None:
        return "직전 스냅샷 대비"
    if days <= 0:
        return "같은 날 이전 스냅샷 대비"
    return f"{days}일 전 대비"


def times(a, b):
    """a 는 b 의 몇 배인가 (b 가 0·None 이면 None)"""
    if a is None or not b:
        return None
    return a / b


def overlap(a_values, b_values):
    """두 묶음의 중간 50%(사분위) 범위가 겹치는가. 겹치면 중앙값 차이가 우연일 수 있다. 계산 못 하면 None."""
    def iqr(vals):
        v = sorted(clean(vals))
        if len(v) < 4:
            return None
        q = statistics.quantiles(v, n=4)
        return q[0], q[2]
    a, b = iqr(a_values), iqr(b_values)
    if a is None or b is None:
        return None
    return a[0] <= b[1] and b[0] <= a[1]


def compare_note(a_name, a_values, b_name, b_values):
    """두 묶음의 중앙값을 비교하는 한 줄 + 믿을 수 있는 정도. 비교할 수 없으면 None."""
    da, db = describe(a_values), describe(b_values)
    if not da or not db:
        return None
    r = times(da["median"], db["median"])
    head = (f"{a_name} 조회 중앙값 {fmt_num(da['median'])} vs {b_name} {fmt_num(db['median'])}"
            + (f" (약 {r:,.1f}배)" if r else ""))
    notes = [sample_note(da["n"]).replace("표본", f"{a_name} 표본", 1), sample_note(db["n"]).replace("표본", f"{b_name} 표본", 1)]
    ov = overlap(a_values, b_values)
    if ov is True:
        notes.append("중간 50% 범위가 겹침 — 차이가 우연일 수 있음")
    elif ov is False:
        notes.append("중간 50% 범위가 겹치지 않음 — 뚜렷한 차이")
    return head + "\n  ※ " + " · ".join(notes)
