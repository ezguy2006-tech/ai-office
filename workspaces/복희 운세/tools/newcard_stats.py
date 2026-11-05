"""새 큰글씨 카드(2026-10-26~) vs 옛 카드 비교 — data/내채널_성과.json 만 읽는다 (yt_tool.py perf 로 먼저 갱신).
슬롯(낮/저녁)은 안티운세 history.json 을 읽기만 해서 제목으로 붙인다.

사용법:
  python tools/newcard_stats.py                         # 새 카드 vs 옛 9초 카드, 축별·슬롯별
  python tools/newcard_stats.py --test-from 20261109    # 시험 시작일 전(기준 구간) vs 후(시험 구간)을 축별로 비교
옛 카드는 길이 10초 이하(9초 형식)만 기준선으로 쓴다. 축은 제목 키워드 추정이다.
"""
import argparse
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import analysis  # noqa: E402
from common import read_json, setup_stdout  # noqa: E402

CUT = "20261026"
HIST = Path(r"C:\Users\ezguy\Downloads\안티운세\history.json")
PERF = Path(__file__).resolve().parent.parent / "data" / "내채널_성과.json"


def axis(t):
    t = t or ""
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


def clean(videos):
    """성과 파일의 영상 중 비어 있는 값(날짜·길이·조회·좋아요 None)이 있어도 계산이 멈추지 않게 기본값을 채운다."""
    out = []
    for v in videos:
        if not isinstance(v, dict):
            continue
        out.append({**v, "title": v.get("title") or "", "date": str(v.get("date") or ""),
                    "dur": v.get("dur") or 0, "views": v.get("views") or 0, "likes": v.get("likes") or 0})
    return out


def line(name, g):
    if not g:
        print(f"{name}: 0편 (해당하는 영상 없음)")
        return
    x = sorted(v["views"] for v in g)
    print(f"{name}: {len(x)}편 중앙값 {st.median(x)} 범위 {x[0]}~{x[-1]} 1000미만 {sum(n < 1000 for n in x)}편")


def main(argv=None):
    setup_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-from", help="시험 시작일 YYYYMMDD (이날부터를 시험 구간으로, 새 카드 시작~전날을 기준 구간으로 비교)")
    a = ap.parse_args(argv)

    d = read_json(PERF, None)
    if not isinstance(d, dict) or not isinstance(d.get("videos"), list):
        sys.exit("data/내채널_성과.json 이 없거나 읽을 수 없습니다. 먼저 python tools/yt_tool.py perf 를 실행하세요")
    V = clean(d["videos"])
    if not V:
        sys.exit("성과 파일에 영상이 없습니다. python tools/yt_tool.py perf 를 다시 실행해 보세요")
    hist = read_json(HIST, [])
    slot_of = {h["title"]: h.get("slot") for h in hist if isinstance(h, dict) and h.get("title")} if isinstance(hist, list) else {}

    old9 = [v for v in V if v["date"] < CUT and v["dur"] <= 10]
    old32 = [v for v in V if v["date"] < CUT and v["dur"] > 10]
    new = [v for v in V if v["date"] >= CUT]
    print(d.get("at"), "구독자", d.get("subs"), "쇼츠", len(V), "총조회", sum(v["views"] for v in V),
          "평균", round(sum(v["views"] for v in V) / len(V)))

    if not a.test_from:
        line("옛 9초", old9)
        line("옛 32초", old32)
        line("새 카드", new)
        print(f"  ※ 새 카드 {analysis.sample_note(len(new))}")
        if len(new) < 10:
            print("  ※ 새 카드 영상이 10편 미만 — 효과 결론은 보류하고 추세만 보고하세요 (복희 가이드 기준)")
        x = sorted(v["views"] for v in new)
        if len(x) > 1:
            print("새 카드 최고 제외 중앙값", st.median(x[:-1]), x)
        else:
            print("새 카드 최고 제외 중앙값: 영상이 2편 미만이라 계산하지 않음", x)
        for ax in ("zodiac", "age", "hanja"):
            for n, g in (("옛9초", old9), ("새", new)):
                s = [v for v in g if axis(v["title"]) == ax]
                if not s:
                    print(f"{ax} {n}: 0편")
                    continue
                y = sorted((v["views"] for v in s), reverse=True)
                lk = [like(v) for v in s]
                print(f"{ax} {n}: {len(y)}편 중앙값 {st.median(y)} {y} 좋아요율 {min(lk)}~{max(lk)} 중앙값 {round(st.median(lk), 2)}")
        print("--슬롯별 (새 카드, history.json 제목 매칭)")
        for sl in ("morning", "evening"):
            s = [v for v in new if slot_of.get(v["title"]) == sl]
            print(sl, len(s), "중앙값", med(s), sorted(v["views"] for v in s))
        print("--새 카드 영상")
        for v in sorted(new, key=lambda v: (v["date"], v.get("id") or "")):
            print(v["date"], axis(v["title"]), slot_of.get(v["title"], "?"), v["views"], v["likes"], v.get("id"), v["title"][:26])
        if old9 and old32:
            print("옛9초 기간", min(v["date"] for v in old9), max(v["date"] for v in old9),
                  "옛32초 기간", min(v["date"] for v in old32), max(v["date"] for v in old32))
        else:
            print("옛 카드 기간: 비교할 옛 영상이 부족해 표시하지 않음")
    else:
        base = [v for v in new if v["date"] < a.test_from]
        test = [v for v in new if v["date"] >= a.test_from]
        print(f"기준 구간 {CUT}~{a.test_from} 전날: {len(base)}편 / 시험 구간 {a.test_from}~: {len(test)}편")
        print(f"  ※ 기준 구간 {analysis.sample_note(len(base))} · 시험 구간 {analysis.sample_note(len(test))}")
        if min(len(base), len(test)) < 10:
            print("  ※ 어느 한쪽이 10편 미만 — 축·슬롯별 숫자는 우연의 영향이 커서 결론을 내리지 마세요")
        for ax in ("zodiac", "age", "hanja"):
            for n, g in (("기준", base), ("시험", test)):
                s = [v for v in g if axis(v["title"]) == ax]
                y = sorted((v["views"] for v in s), reverse=True)
                lk = [like(v) for v in s]
                print(f"{ax} {n}: {len(y)}편 중앙값 {med(s)} {y} 좋아요율 {min(lk) if lk else None}~{max(lk) if lk else None}")
                for sl in ("morning", "evening"):
                    t = [v for v in s if slot_of.get(v["title"]) == sl]
                    print(f"    {sl}: {len(t)}편 중앙값 {med(t)}")


if __name__ == "__main__":
    main()
