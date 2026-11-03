"""정민(정치 리서치)용 유튜브 소재 도구 — vidIQ 대신 yt-dlp 로 조사한다.

사용법:
  python tools/yt_tool.py radar [--days 2] [--keyword 인물이름] [--kind 쇼츠|롱폼|all] [--sort ratio|views] [--top 30]
      쇼츠레이더(127.0.0.1:8792)의 뉴스·정치·사건 영상을 구독자 대비 배수(또는 조회수) 순으로
  python tools/yt_tool.py mine
      내 채널(@yeouido_translator) 업로드 제목 전체를 data/내채널_업로드목록.txt 에 저장
  python tools/yt_tool.py search "주진우 국감" [--days 2] [--limit 15]
      최근 N일 안에 올라온 영상을 찾아 조회수, 채널 평균 대비 배수(x), 길이, 링크를 표로 출력
  python tools/yt_tool.py check "주진우 영장 기각"
      내 채널에 이미 비슷한 제목이 있는지 검사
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

MY_CHANNEL = "https://www.youtube.com/@yeouido_translator"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
MINE = DATA / "내채널_업로드목록.txt"
# 아직 안 올렸지만 이미 만든 영상도 겹침 검사에 넣는다
PROJECT = Path(r"C:\Users\ezguy\Downloads\안티정치")
LOCAL_DIRS = [PROJECT / "01. 올리기전", PROJECT / "01. 올리기전" / "완료"]
CACHE = DATA / "_채널평균_캐시.json"

BASE = {"quiet": True, "no_warnings": True, "skip_download": True,
        "extractor_args": {"youtube": {"lang": ["ko"]}}}


def flat(url, end=None):
    opts = {**BASE, "extract_flat": True}
    if end:
        opts["playlistend"] = end
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False) or {}


def detail(url):
    try:
        with yt_dlp.YoutubeDL(BASE) as ydl:
            return ydl.extract_info(url, download=False)
    except Exception:
        return None


def cmd_mine(_):
    titles = []
    for tab in ("shorts", "videos"):
        info = flat(f"{MY_CHANNEL}/{tab}")
        titles += [e.get("title", "") for e in info.get("entries") or []]
    MINE.write_text("\n".join(titles), encoding="utf-8")
    print(f"내 채널 업로드 {len(titles)}편 → {MINE}")


def channel_median(channel_url, cache):
    if channel_url in cache:
        return cache[channel_url]
    views = []
    for tab in ("shorts", "videos"):
        try:
            info = flat(f"{channel_url}/{tab}", end=30)
        except Exception:
            continue
        views += [e["view_count"] for e in info.get("entries") or [] if e.get("view_count")]
    med = statistics.median(views) if views else None
    cache[channel_url] = med
    return med


def cmd_search(a):
    # sp=EgIIAw%3D%3D : 업로드 날짜 '이번 주' 필터
    q = urllib.parse.quote(a.query)
    info = flat(f"https://www.youtube.com/results?search_query={q}&sp=EgIIAw%253D%253D", end=a.limit * 2)
    urls = [e["url"] for e in (info.get("entries") or []) if e.get("url")][: a.limit * 2]

    with ThreadPoolExecutor(8) as ex:
        vids = [v for v in ex.map(detail, urls) if v]

    since = (datetime.now() - timedelta(days=a.days)).strftime("%Y%m%d")
    vids = [v for v in vids if (v.get("upload_date") or "0") >= since][: a.limit]

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    chans = {v.get("channel_url") for v in vids if v.get("channel_url")}
    with ThreadPoolExecutor(6) as ex:
        meds = dict(zip(chans, ex.map(lambda c: channel_median(c, cache), chans)))
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    rows = []
    for v in vids:
        med = meds.get(v.get("channel_url"))
        views = v.get("view_count") or 0
        x = views / med if med else None
        rows.append((x or 0, v, med))
    rows.sort(key=lambda r: r[0], reverse=True)

    print(f"검색어: {a.query} · 최근 {a.days}일 · {len(rows)}개 (채널 평균 대비 배수 순)\n")
    for x, v, med in rows:
        xs = (">100x" if x > 100 else f"{x:.1f}x") if x else "?x"
        d = v.get("upload_date") or ""
        print(f"[{xs}] {v.get('title')}")
        medtxt = f"{int(med):,}" if med else "?"
        dur = v.get("duration") or 0
        kind = " · 원본 생중계/풀영상" if dur > 1800 else ""
        print(f"    채널: {v.get('channel')} · 조회 {v.get('view_count') or 0:,} (채널 중앙값 {medtxt}) "
              f"· {d[:4]}-{d[4:6]}-{d[6:]} · {dur}초{kind}")
        print(f"    {v.get('webpage_url')}\n")


def norm(s):
    return re.sub(r"[^0-9a-zA-Z가-힣]", "", s or "")


def cmd_check(a):
    if not MINE.exists():
        cmd_mine(a)
    words = [norm(w) for w in a.query.split() if len(norm(w)) >= 2]
    hits = []
    corpus = MINE.read_text(encoding="utf-8").splitlines()
    for d in LOCAL_DIRS:
        if d.exists():
            corpus += [f"(로컬) {f.stem}" for f in d.iterdir() if f.suffix.lower() in (".mp4", ".txt")]
    for t in corpus:
        nt = norm(t)
        score = sum(w in nt for w in words)
        if score:
            hits.append((score, t))
    hits.sort(reverse=True)
    if not hits:
        print("겹침 없음 → 신규")
    for s, t in hits[:8]:
        print(f"[{s}/{len(words)}] {t}")


RADAR_URL = "http://127.0.0.1:8792/youtube"


def load_radar():
    import urllib.request
    html = urllib.request.urlopen(RADAR_URL, timeout=30).read().decode("utf-8")
    i = html.find("const D=") + len("const D=")
    data, _ = json.JSONDecoder().raw_decode(html[i:])
    return data


def cmd_radar(a):
    try:
        D = load_radar()
    except Exception as e:
        print(f"쇼츠레이더({RADAR_URL})에 연결하지 못했습니다: {e}\n쇼츠레이더 프로그램이 켜져 있는지 사용자에게 확인을 요청하고, search 로 대신 찾으세요.")
        return
    since = (datetime.now() - timedelta(days=a.days)).strftime("%Y-%m-%d")
    words = [norm(w) for w in (a.keyword or "").split() if norm(w)]
    rows = []
    for v in D["vids"]:
        if v.get("d", "") < since or (a.genre != "all" and v.get("g") != a.genre):
            continue
        if a.kind != "all" and v.get("k") != a.kind:
            continue
        if words and not all(w in norm(v.get("t")) for w in words):
            continue
        ratio = (v.get("v") or 0) / max(v.get("sub") or 0, 1000)
        rows.append((ratio, v))
    key = (lambda r: r[1].get("v") or 0) if a.sort == "views" else (lambda r: r[0])
    rows.sort(key=key, reverse=True)

    print(f"쇼츠레이더 갱신 {D['meta'].get('갱신')} · 최근 {a.days}일 · 장르 {a.genre} · {a.kind} · "
          f"{len(rows)}개 중 상위 {a.top} ({'조회수' if a.sort == 'views' else '구독자 대비 배수'} 순)\n")
    for ratio, v in rows[: a.top]:
        print(f"[{ratio:.1f}x] {v.get('t')}")
        print(f"    {v.get('k')} · 채널 {v.get('c')} (구독 {v.get('sub') or 0:,}) · 조회 {v.get('v') or 0:,} "
              f"· {v.get('d')} · {v.get('s')}초")
        print(f"    https://www.youtube.com/watch?v={v['id']}\n")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("mine")
s = sub.add_parser("search")
s.add_argument("query")
s.add_argument("--days", type=int, default=2)
s.add_argument("--limit", type=int, default=15)
c = sub.add_parser("check")
c.add_argument("query")
r = sub.add_parser("radar")
r.add_argument("--days", type=int, default=2)
r.add_argument("--genre", default="뉴스·정치·사건", help='장르 이름 또는 "all"')
r.add_argument("--kind", default="all", help="쇼츠 / 롱폼 / all")
r.add_argument("--keyword", default="", help="제목에 모두 들어가야 할 단어 (예: 국감)")
r.add_argument("--sort", default="ratio", choices=["ratio", "views"])
r.add_argument("--top", type=int, default=30)
a = p.parse_args()
{"mine": cmd_mine, "search": cmd_search, "check": cmd_check, "radar": cmd_radar}[a.cmd](a)
