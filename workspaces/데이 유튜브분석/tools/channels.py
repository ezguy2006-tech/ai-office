"""데이(유튜브 분석)용 채널 집계 도구 — 공개 데이터만 yt-dlp 로 읽는다.

사용법:
  python tools/channels.py snapshot     # 6개 채널 오늘 수치를 data/snapshots/YYYY-MM-DD.json 에 저장
  python tools/channels.py report       # 오늘 스냅샷을 직전 스냅샷과 비교해 채널별 요약 출력
  python tools/channels.py report --date 2026-10-25

공개 데이터로 알 수 없는 것 (추정 금지, Studio 값 필요): 최근 90일 쇼츠 조회수, 시청 시간, 노출수·CTR, 수익.
"""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import analysis  # noqa: E402
import yt_common as yc  # noqa: E402
from common import read_json, setup_stdout, write_text_atomic  # noqa: E402

CHANNELS = {
    "@today-teojim": "오늘 뭐 터짐",
    "@todaybokmani": "오늘도복마니",
    "@yeouido_translator": "여의도 번역기",
    "@wazanokuni": "技の都 (일본 기술)",
    "@상따도감": "상따도감",
    "@RougoMoneyClinic": "老後のお金クリニック (노후 머니)",
}
RECENT_SHORTS = 10   # 채널별로 자세히 볼 최신 쇼츠 수
RECENT_VIDEOS = 5    # 채널별로 자세히 볼 최신 롱폼 수

DATA = Path(__file__).resolve().parent.parent / "data"
SNAP = DATA / "snapshots"
CACHE = DATA / "_video_cache.json"   # 영상별 변하지 않는 값(업로드일·길이) 캐시

# 상세 조회는 한국어 옵션을 쓰지 않는다 — lang=ko 이면 구독자·좋아요 수가 비어서 온다 (2026-10-24 실측).
# 제목은 목록(한국어)에서 가져온다.
YT = yc.YT(*yc.perf_options("ko"))


def flat_tab(handle, tab):
    try:
        return YT.flat(f"https://www.youtube.com/{handle}/{tab}").get("entries") or []
    except Exception:
        return []  # 그 탭이 없는 채널 (쇼츠 전용 / 롱폼 전용)


def detail(vid):
    return YT.detail(f"https://www.youtube.com/watch?v={vid}")


def snapshot(_):
    SNAP.mkdir(parents=True, exist_ok=True)
    cache = read_json(CACHE, {})  # 쓰다 꺼져 깨진 캐시 때문에 스냅샷이 계속 멈추지 않게
    if not isinstance(cache, dict):
        cache = {}
    out = {"date": datetime.now().strftime("%Y-%m-%d"), "time": datetime.now().strftime("%H:%M"), "channels": {}}

    lists = {}
    with ThreadPoolExecutor(6) as ex:
        for h, (s, v) in zip(CHANNELS, ex.map(lambda h: (flat_tab(h, "shorts"), flat_tab(h, "videos")), CHANNELS)):
            lists[h] = (s, v)

    jobs, titles = [], {}
    for h, (s, v) in lists.items():
        jobs += [(h, "쇼츠", e["id"]) for e in s[:RECENT_SHORTS] if e.get("id")]
        jobs += [(h, "롱폼", e["id"]) for e in v[:RECENT_VIDEOS] if e.get("id")]
        titles.update({e["id"]: e.get("title") for e in s + v if e.get("id")})
    with ThreadPoolExecutor(6) as ex:
        details = list(ex.map(lambda j: detail(j[2]), jobs))

    for h, (s, v) in lists.items():
        out["channels"][h] = {"name": CHANNELS[h], "subs": None, "n_shorts": len(s), "n_videos": len(v),
                              "videos": []}
    for (h, kind, vid), d in zip(jobs, details):
        ch = out["channels"][h]
        if not d:
            continue
        if d.get("channel_follower_count") is not None:
            ch["subs"] = d["channel_follower_count"]
        title = titles.get(vid) or d.get("title")
        cache[vid] = {"upload_date": d.get("upload_date"), "duration": d.get("duration"), "title": title}
        ch["videos"].append({"id": vid, "kind": kind, "title": title, "upload_date": d.get("upload_date"),
                             "duration": d.get("duration"), "views": d.get("view_count"),
                             "likes": d.get("like_count"), "comments": d.get("comment_count")})

    write_text_atomic(CACHE, json.dumps(cache, ensure_ascii=False))
    path = SNAP / f"{out['date']}.json"
    write_text_atomic(path, json.dumps(out, ensure_ascii=False, indent=1))
    ok = sum(len(c["videos"]) for c in out["channels"].values())
    print(f"저장: {path} (영상 {ok}/{len(jobs)}개 수집)")


def fmt(n):
    return "?" if n is None else f"{n:,}"


def report(a):
    try:
        base = datetime.strptime(a.date, "%Y-%m-%d")
    except ValueError:
        print(f"날짜 형식이 올바르지 않습니다: {a.date!r} — YYYY-MM-DD 로 써 주세요 (예: 2026-10-25)")
        return
    snaps = sorted(SNAP.glob("*.json"))
    today = SNAP / f"{a.date}.json"
    if not today.exists():
        print(f"{a.date} 스냅샷이 없습니다. 먼저 snapshot 을 실행하세요.")
        return
    cur = read_json(today, None)
    if not isinstance(cur, dict) or not isinstance(cur.get("channels"), dict):
        print(f"{today.name} 이 깨져 있습니다. snapshot 을 다시 실행하세요.")
        return
    prev = [p for p in snaps if p.stem < a.date]
    old = read_json(prev[-1], None) if prev else None  # 직전 파일이 깨졌으면 '비교 없음'으로
    if not isinstance(old, dict):
        old = None
    # 직전 스냅샷이 며칠 전인지 — 하루 걸러 실행하면 '전일 대비'가 사실이 아니므로 실제 간격을 적는다
    gap = analysis.gap_days(cur.get("date", a.date), old.get("date")) if old else None
    label = analysis.change_label(gap)
    when = f" ({gap}일 전)" if gap and gap > 0 else ""
    print(f"기준 {cur.get('date', a.date)} {cur.get('time', '')} · 비교 대상 {old['date'] + when if old else '없음(첫 스냅샷)'}\n")

    d7 = (base - timedelta(days=7)).strftime("%Y%m%d")
    for h, ch in cur["channels"].items():
        o = (old or {}).get("channels", {}).get(h, {})
        subs, osubs = ch.get("subs"), o.get("subs")
        dsubs = f" ({subs - osubs:+,})" if subs is not None and osubs is not None else ""
        print(f"■ {ch['name']} {h}")
        print(f"  구독자 {fmt(subs)}{dsubs} · YPP 구독 조건 {fmt(subs)}/1,000 · 쇼츠 {ch['n_shorts']}편 · 롱폼 {ch['n_videos']}편")
        ov = {v["id"]: v for v in o.get("videos", [])}
        vids = ch["videos"]
        week = [v for v in vids if (v.get("upload_date") or "0") >= d7]
        print(f"  최근 7일 업로드(수집 범위 안): {len(week)}편")
        for v in sorted(vids, key=lambda v: v.get("views") or 0, reverse=True)[:3]:
            p = ov.get(v["id"])
            dv = f" ({(v['views'] or 0) - (p['views'] or 0):+,} {label})" if p and p.get("views") is not None else ""
            d = v.get("upload_date") or ""
            # 제목이 비어 있는 영상이 있어도 멈추지 않는다 (예전에는 None[:50] 로 TypeError)
            print(f"    [{v['kind']}] {(v.get('title') or '(제목 없음)')[:50]} · 조회 {fmt(v.get('views'))}{dv} · 좋아요 {fmt(v.get('likes'))} "
                  f"· 댓글 {fmt(v.get('comments'))} · {d[4:6]}/{d[6:]} · https://youtu.be/{v['id']}")
        views = [v.get("views") or 0 for v in vids]
        if views:
            print(f"  최신 {len(views)}편 평균 조회 {sum(views) // len(views):,} · 최고 {max(views):,} · 최저 {min(views):,}")
            # 쇼츠와 롱폼은 조회 규모가 달라 한 평균에 섞이면 읽기 어렵다 — 종류별 중앙값과 믿을 수 있는 정도를 덧붙인다
            for kind in ("쇼츠", "롱폼"):
                kv = [v.get("views") or 0 for v in vids if v.get("kind") == kind]
                d = analysis.describe(kv)
                if not d:
                    continue
                print(f"  {kind} {d['n']}편 중앙값 {analysis.fmt_num(d['median'])} · 평균 {analysis.fmt_num(d['mean'])}")
                if analysis.grade(d["n"]) != "충분":
                    print(f"    ※ {analysis.sample_note(d['n'])}")
                skew = analysis.skew_note(kv)
                if skew:
                    print(f"    ※ {skew}")
        print()
    print("※ 수집 범위: 채널마다 최신 쇼츠 10편·롱폼 5편만 자세히 읽음 (전체 평균이 아님)")
    print("※ 최근 90일 쇼츠 조회수·시청 시간·노출수·CTR·수익은 공개 데이터로 알 수 없음 → 'Studio 값 필요'로 표기")


def main(argv=None):
    setup_stdout()
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("snapshot")
    r = sub.add_parser("report")
    r.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    a = p.parse_args(argv)
    {"snapshot": snapshot, "report": report}[a.cmd](a)


if __name__ == "__main__":
    main()
