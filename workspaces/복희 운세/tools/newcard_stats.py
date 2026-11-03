"""새 큰글씨 카드(2026-10-26~) vs 옛 카드 비교 — data/내채널_성과.json 만 읽는다 (yt_tool.py perf 로 먼저 갱신).
슬롯(낮/저녁)은 안티운세 history.json 을 읽기만 해서 제목으로 붙인다.

사용법:
  python tools/newcard_stats.py                         # 새 카드 vs 옛 9초 카드, 축별·슬롯별
  python tools/newcard_stats.py --test-from 20261109    # 시험 시작일 전(기준 구간) vs 후(시험 구간)을 축별로 비교
옛 카드는 길이 10초 이하(9초 형식)만 기준선으로 쓴다. 축은 제목 키워드 추정이다.
"""
import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
CUT = "20261026"
HIST = Path(r"C:\Users\ezguy\Downloads\안티운세\history.json")
ap = argparse.ArgumentParser()
ap.add_argument("--test-from", help="시험 시작일 YYYYMMDD (이날부터를 시험 구간으로, 새 카드 시작~전날을 기준 구간으로 비교)")
a = ap.parse_args()

d = json.load(open(Path(__file__).resolve().parent.parent / "data" / "내채널_성과.json", encoding="utf-8"))
V = d["videos"]
try:
    slot_of = {h["title"]: h.get("slot") for h in json.load(open(HIST, encoding="utf-8"))}
except Exception:
    slot_of = {}


def axis(t):
    if "띠" in t and "TOP" in t:
        return "zodiac"
    if "출생연도" in t or "나이" in t:
        return "age"
    if any(k in t for k in ("한자", "이름", "글자", "성씨", "가문")):
        return "hanja"
    return "other"


def like(v):
    return round(100 * v["likes"] / max(v["views"], 1), 2)


def med(g):
    return st.median([v["views"] for v in g]) if g else None


old9 = [v for v in V if v["date"] < CUT and v["dur"] <= 10]
old32 = [v for v in V if v["date"] < CUT and v["dur"] > 10]
new = [v for v in V if v["date"] >= CUT]
print(d["at"], "구독자", d["subs"], "쇼츠", len(V), "총조회", sum(v["views"] for v in V),
      "평균", round(sum(v["views"] for v in V) / len(V)))


def line(name, g):
    x = sorted(v["views"] for v in g)
    print(f"{name}: {len(x)}편 중앙값 {st.median(x)} 범위 {x[0]}~{x[-1]} 1000미만 {sum(n < 1000 for n in x)}편")


if not a.test_from:
    line("옛 9초", old9)
    line("옛 32초", old32)
    line("새 카드", new)
    x = sorted(v["views"] for v in new)
    print("새 카드 최고 제외 중앙값", st.median(x[:-1]), x)
    for ax in ("zodiac", "age", "hanja"):
        for n, g in (("옛9초", old9), ("새", new)):
            s = [v for v in g if axis(v["title"]) == ax]
            y = sorted((v["views"] for v in s), reverse=True)
            lk = [like(v) for v in s]
            print(f"{ax} {n}: {len(y)}편 중앙값 {st.median(y)} {y} 좋아요율 {min(lk)}~{max(lk)} 중앙값 {round(st.median(lk), 2)}")
    print("--슬롯별 (새 카드, history.json 제목 매칭)")
    for sl in ("morning", "evening"):
        s = [v for v in new if slot_of.get(v["title"]) == sl]
        print(sl, len(s), "중앙값", med(s), sorted(v["views"] for v in s))
    print("--새 카드 영상")
    for v in sorted(new, key=lambda v: (v["date"], v["id"])):
        print(v["date"], axis(v["title"]), slot_of.get(v["title"], "?"), v["views"], v["likes"], v["id"], v["title"][:26])
    print("옛9초 기간", min(v["date"] for v in old9), max(v["date"] for v in old9),
          "옛32초 기간", min(v["date"] for v in old32), max(v["date"] for v in old32))
else:
    base = [v for v in new if v["date"] < a.test_from]
    test = [v for v in new if v["date"] >= a.test_from]
    print(f"기준 구간 {CUT}~{a.test_from} 전날: {len(base)}편 / 시험 구간 {a.test_from}~: {len(test)}편")
    for ax in ("zodiac", "age", "hanja"):
        for n, g in (("기준", base), ("시험", test)):
            s = [v for v in g if axis(v["title"]) == ax]
            y = sorted((v["views"] for v in s), reverse=True)
            lk = [like(v) for v in s]
            print(f"{ax} {n}: {len(y)}편 중앙값 {med(s)} {y} 좋아요율 {min(lk) if lk else None}~{max(lk) if lk else None}")
            for sl in ("morning", "evening"):
                t = [v for v in s if slot_of.get(v["title"]) == sl]
                print(f"    {sl}: {len(t)}편 중앙값 {med(t)}")
