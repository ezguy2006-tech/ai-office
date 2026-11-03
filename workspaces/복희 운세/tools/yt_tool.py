"""복희(오늘도복마니 · 운세 쇼츠)용 유튜브 도구 — yt-dlp 로 공개 데이터만 읽는다.

사용법:
  python tools/yt_tool.py perf
      내 채널(@todaybokmani) 쇼츠·롱폼 전체 성과(조회·좋아요·좋아요율·길이·날짜)를 표로 + data/내채널_성과.json 저장
  python tools/yt_tool.py search "組子 職人" [--days 365] [--limit 15] [--max-dur 600]
      원본 소스 후보 찾기 — 조회수, 채널 평균 대비 배수, 길이, 링크 (일본어 검색 권장)
  python tools/yt_tool.py check "組子"
      이미 올렸거나 발행 예정인 소재인지 검사 (내 채널 + history.json 발행 기록)
  python tools/yt_tool.py transcript "영상 URL"
      원본 영상 자막(일본어 우선)으로 내용 확인 — 대본 사실 확인용
"""
import argparse
import json
import re
import statistics
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import yt_dlp

sys.stdout.reconfigure(encoding="utf-8")

MY_CHANNEL = "https://www.youtube.com/@todaybokmani"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
PERF = DATA / "내채널_성과.json"
CACHE = DATA / "_채널평균_캐시.json"
PROJECT = Path(r"C:\Users\ezguy\Downloads\안티운세")
LOCAL_DIRS = []
META_FILES = []
HISTORY = PROJECT / "history.json"  # 자동 발행 기록 (date, slot, title, type)

FLAT = {"quiet": True, "no_warnings": True, "extract_flat": True, "extractor_args": {"youtube": {"lang": ["ko"]}}}
# 상세 조회는 언어 옵션 없이 — 언어 옵션을 주면 좋아요·구독자 수가 비어서 온다
FULL = {"quiet": True, "no_warnings": True, "skip_download": True}


def flat(url, end=None):
    opts = {**FLAT, **({"playlistend": end} if end else {})}
    with yt_dlp.YoutubeDL(opts) as y:
        return y.extract_info(url, download=False) or {}


def detail(url):
    try:
        with yt_dlp.YoutubeDL(FULL) as y:
            return y.extract_info(url, download=False)
    except Exception:
        return None


def cmd_perf(_):
    items = []
    for tab in ("shorts", "videos"):
        try:
            items += [(tab, e["id"], e.get("title")) for e in flat(f"{MY_CHANNEL}/{tab}").get("entries") or []]
        except Exception:
            pass
    with ThreadPoolExecutor(6) as ex:
        ds = list(ex.map(lambda t: detail(f"https://www.youtube.com/watch?v={t[1]}"), items))
    rows, subs = [], None
    for (tab, vid, title), d in zip(items, ds):
        if not d:
            continue
        subs = d.get("channel_follower_count") or subs
        rows.append({"kind": "쇼츠" if tab == "shorts" else "롱폼", "id": vid, "title": title,
                     "date": d.get("upload_date"), "dur": d.get("duration"), "views": d.get("view_count") or 0,
                     "likes": d.get("like_count") or 0, "comments": d.get("comment_count") or 0})
    PERF.write_text(json.dumps({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "subs": subs, "videos": rows},
                               ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"구독자 {subs} · 저장 {PERF}\n")
    for kind in ("쇼츠", "롱폼"):
        rs = sorted([r for r in rows if r["kind"] == kind], key=lambda r: r["views"], reverse=True)
        if not rs:
            continue
        tot = sum(r["views"] for r in rs)
        print(f"■ {kind} {len(rs)}편 · 총 조회 {tot:,} · 평균 {tot // len(rs):,}")
        for r in rs:
            lr = r["likes"] / r["views"] * 100 if r["views"] else 0
            print(f"  {r['views']:>7,} · 좋아요 {r['likes']:>3} ({lr:.1f}%) · {r['dur']}초 · {r['date']} · {r['title'][:60]} · https://youtu.be/{r['id']}")
        print()


def channel_median(channel_url, cache):
    if channel_url in cache:
        return cache[channel_url]
    views = []
    for tab in ("shorts", "videos"):
        try:
            views += [e["view_count"] for e in flat(f"{channel_url}/{tab}", end=30).get("entries") or [] if e.get("view_count")]
        except Exception:
            continue
    cache[channel_url] = statistics.median(views) if views else None
    return cache[channel_url]


def cmd_search(a):
    q = urllib.parse.quote(a.query)
    info = flat(f"https://www.youtube.com/results?search_query={q}", end=a.limit * 4)
    urls = [e["url"] for e in (info.get("entries") or []) if e.get("url")][: a.limit * 4]
    with ThreadPoolExecutor(8) as ex:
        vids = [v for v in ex.map(detail, urls) if v]
    since = (datetime.now() - timedelta(days=a.days)).strftime("%Y%m%d")
    vids = [v for v in vids if (v.get("upload_date") or "0") >= since and (v.get("duration") or 0) <= a.max_dur][: a.limit]
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    chans = {v.get("channel_url") for v in vids if v.get("channel_url")}
    with ThreadPoolExecutor(6) as ex:
        meds = dict(zip(chans, ex.map(lambda c: channel_median(c, cache), chans)))
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    rows = sorted(((v.get("view_count") or 0) / meds[v["channel_url"]] if meds.get(v.get("channel_url")) else 0, v)
                  for v in vids for _ in [0])
    rows.sort(key=lambda r: r[1].get("view_count") or 0, reverse=True)
    print(f"검색어: {a.query} · 최근 {a.days}일 · {a.max_dur}초 이하 · {len(rows)}개 (조회수 순)\n")
    for x, v in rows:
        xs = (">100x" if x > 100 else f"{x:.1f}x") if x else "?x"
        print(f"[{xs}] {v.get('title')}")
        print(f"    채널: {v.get('channel')} · 조회 {v.get('view_count') or 0:,} · {v.get('upload_date')} · {v.get('duration')}초")
        print(f"    {v.get('webpage_url')}\n")


def norm(s):
    return re.sub(r"[\W_]", "", s or "")


def cmd_check(a):
    corpus = []
    if PERF.exists():
        corpus += [f"(내 채널) {v['title']}" for v in json.loads(PERF.read_text(encoding="utf-8"))["videos"]]
    else:
        print("※ data/내채널_성과.json 이 없어 먼저 perf 를 실행하면 내 채널 제목까지 검사합니다.")
    for d in LOCAL_DIRS:
        if d.exists():
            corpus += [f"(완성본) {f.stem}" for f in d.iterdir() if f.suffix.lower() == ".mp4"]
    for m in META_FILES:
        try:
            data = json.loads(m.read_text(encoding="utf-8"))
            corpus += [f"(메타 {m.name}) {k}: {json.dumps(v, ensure_ascii=False)[:120]}" for k, v in data.items()]
        except Exception:
            pass
    try:
        corpus += [f"(발행기록 {h.get('date')} {h.get('slot')}) {h.get('title')}" for h in json.loads(HISTORY.read_text(encoding="utf-8"))]
    except Exception:
        pass
    words = [norm(w) for w in a.query.split() if norm(w)]
    hits = sorted(((sum(w.lower() in norm(t).lower() for w in words), t) for t in corpus), reverse=True)
    hits = [h for h in hits if h[0]]
    if not hits:
        print("겹침 없음 → 신규")
    for s, t in hits[:10]:
        print(f"[{s}/{len(words)}] {t}")


def cmd_transcript(a):
    with yt_dlp.YoutubeDL(FULL) as y:
        try:
            info = y.extract_info(a.url, download=False)
        except Exception as e:
            print(f"영상 정보를 가져오지 못했습니다: {e}")
            return
        print(f"{info.get('title')} · {info.get('channel')} · {info.get('duration')}초 · 조회 {info.get('view_count') or 0:,}")
        print(f"설명: {(info.get('description') or '')[:600]}\n")
        tracks = {**(info.get("automatic_captions") or {}), **(info.get("subtitles") or {})}
        for lang in ("ja", "ja-JP", "en", "ko"):
            url = next((f["url"] for f in tracks.get(lang) or [] if f.get("ext") == "json3"), None)
            if not url:
                continue
            try:
                data = json.loads(y.urlopen(url).read().decode("utf-8"))
            except Exception as e:
                print(f"자막 받기 실패 ({lang}): {e}")
                continue
            print(f"[자막 언어: {lang}]")
            for ev in data.get("events", []):
                text = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
                if text:
                    print(f"[{ev.get('tStartMs', 0) / 1000:6.1f}s] {text}")
            return
    print("자막 없음 → 설명·영상 제목·관련 자료로만 확인 (대본에 [확인필요] 표시)")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("perf")
s = sub.add_parser("search")
s.add_argument("query")
s.add_argument("--days", type=int, default=365 * 3)
s.add_argument("--limit", type=int, default=15)
s.add_argument("--max-dur", type=int, default=900)
c = sub.add_parser("check")
c.add_argument("query")
t = sub.add_parser("transcript")
t.add_argument("url")
a = p.parse_args()
{"perf": cmd_perf, "search": cmd_search, "check": cmd_check, "transcript": cmd_transcript}[a.cmd](a)
