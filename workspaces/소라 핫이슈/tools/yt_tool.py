"""소라(핫이슈 · 오늘 뭐 터짐)용 유튜브 소재 도구 — vidIQ 대신 yt-dlp 로 조사한다.

사용법:
  python tools/yt_tool.py radar [--days 2] [--genre 1군|all|장르] [--kind 쇼츠] [--sort ratio|rise] [--top 30]
      쇼츠레이더(127.0.0.1:8792) 자료에서 최근 N일 영상을 구독자 대비 배수(또는 직전 대비 상승) 순으로
  python tools/yt_tool.py mine
      내 채널(@today-teojim) 업로드 제목 전체를 data/내채널_업로드목록.txt 에 저장
  python tools/yt_tool.py search "카리나 직캠" [--days 2] [--limit 15]
      최근 N일 안에 올라온 영상을 찾아 조회수, 채널 평균 대비 배수(x), 길이, 링크를 표로 출력
  python tools/yt_tool.py check "성심당 월세"
      내 채널·로컬 완성본·소스 로그에 비슷한 소재가 있는지 검사
  python tools/yt_tool.py log [--days 7]
      소스 로그에서 최근 N일 업로드한 아티스트·소스 (로테이션 3일 간격·주 2편 판정용)
  python tools/yt_tool.py used "https://소스주소"
      이 소스를 이미 쓴 적 있는지 (Q3 재사용 금지)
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

MY_CHANNEL = "https://www.youtube.com/@today-teojim"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
MINE = DATA / "내채널_업로드목록.txt"
CACHE = DATA / "_채널평균_캐시.json"
# 아직 안 올렸지만 이미 만든 영상, 소스 로그도 겹침 검사에 넣는다
PROJECT = Path(r"C:\Users\ezguy\Downloads\오늘뭐터짐 안티")
LOCAL_DIRS = [PROJECT / "1. 올리기전", PROJECT / "1. 올리기전" / "완료"]
SOURCE_LOG = PROJECT / "source_log.json"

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


def load_log():
    try:
        return json.loads(SOURCE_LOG.read_text(encoding="utf-8"))
    except Exception:
        return []


def cmd_mine(_):
    titles = []
    for tab in ("shorts", "videos"):
        try:
            info = flat(f"{MY_CHANNEL}/{tab}")
        except Exception:
            continue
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
        rows.append((views / med if med else 0, v, med))
    rows.sort(key=lambda r: r[0], reverse=True)

    print(f"검색어: {a.query} · 최근 {a.days}일 · {len(rows)}개 (채널 평균 대비 배수 순)\n")
    for x, v, med in rows:
        xs = (">100x" if x > 100 else f"{x:.1f}x") if x else "?x"
        d = v.get("upload_date") or ""
        medtxt = f"{int(med):,}" if med else "?"
        print(f"[{xs}] {v.get('title')}")
        print(f"    채널: {v.get('channel')} · 조회 {v.get('view_count') or 0:,} (채널 중앙값 {medtxt}) "
              f"· {d[:4]}-{d[4:6]}-{d[6:]} · {v.get('duration') or 0}초")
        print(f"    {v.get('webpage_url')}\n")


def norm(s):
    return re.sub(r"[^0-9a-zA-Z가-힣]", "", s or "")


def cmd_check(a):
    if not MINE.exists():
        cmd_mine(a)
    words = [norm(w) for w in a.query.split() if len(norm(w)) >= 2]
    corpus = MINE.read_text(encoding="utf-8").splitlines()
    for d in LOCAL_DIRS:
        if d.exists():
            corpus += [f"(로컬) {f.stem}" for f in d.iterdir() if f.suffix.lower() in (".mp4", ".txt")]
    corpus += [f"(소스로그) {e.get('title')} / {e.get('artist')}" for e in load_log()]
    hits = []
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


def cmd_log(a):
    since = (datetime.now() - timedelta(days=a.days)).strftime("%Y-%m-%d")
    rows = [e for e in load_log() if str(e.get("my_uploaded_at", "")) >= since]
    print(f"최근 {a.days}일 업로드 {len(rows)}편 (소스 로그 기준)\n")
    for e in rows:
        print(f"{e.get('my_uploaded_at')} | {e.get('format_type')} | {e.get('artist')} | {e.get('title')}")
        print(f"    소스: {e.get('source_url')}")


def cmd_used(a):
    key = a.url.strip().rstrip("/")
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})", key)
    vid = m.group(1) if m else None
    hits = [e for e in load_log()
            if key in str(e.get("source_url", ""))
            or (vid and vid in str(e.get("source_url", "")) + str(e.get("video_id", "")))]
    if not hits:
        print("미사용 소스 → 사용 가능")
    for e in hits:
        print(f"이미 사용 (재사용 금지): #{e.get('id')} {e.get('my_uploaded_at')} {e.get('title')}")


RADAR_URL = "http://127.0.0.1:8792/youtube"
GROUP1 = ["연예·예능·아이돌", "사연·썰", "뉴스·정치·사건"]  # 1군: 아이돌 서사 / 공분형 실화 사건 (정치는 제외)
OTHER = ["웃김·개그·상황극", "드라마·영화·애니클립", "해외반응·외국인", "스포츠", "동물", "기타"]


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
        print(f"쇼츠레이더({RADAR_URL})에 연결하지 못했습니다: {e}\n쇼츠레이더 프로그램이 켜져 있는지 사용자에게 확인을 요청하세요.")
        return
    since = (datetime.now() - timedelta(days=a.days)).strftime("%Y-%m-%d")
    genres = GROUP1 + OTHER if a.genre == "all" else (GROUP1 if a.genre == "1군" else [a.genre])
    used = " ".join(str(e.get("source_url", "")) + str(e.get("video_id", "")) for e in load_log())
    rows = []
    for v in D["vids"]:
        if v.get("d", "") < since or v.get("g") not in genres:
            continue
        if a.kind != "all" and v.get("k") != a.kind:
            continue
        ratio = (v.get("v") or 0) / max(v.get("sub") or 0, 1000)
        rise = (v.get("v") or 0) - (v.get("pv") or 0)
        rows.append((ratio, rise, v))
    key = (lambda r: r[1]) if a.sort == "rise" else (lambda r: r[0])
    rows.sort(key=key, reverse=True)

    print(f"쇼츠레이더 갱신 {D['meta'].get('갱신')} · 최근 {a.days}일 · 장르 {a.genre} · {len(rows)}개 중 상위 {a.top} "
          f"({'직전 대비 상승' if a.sort == 'rise' else '구독자 대비 배수'} 순)\n")
    for ratio, rise, v in rows[: a.top]:
        mark = " ⛔이미 쓴 소스" if v["id"] in used else ""
        print(f"[{ratio:.1f}x · +{rise:,}] {v.get('t')}{mark}")
        print(f"    {v.get('g')} · {v.get('k')} · {v.get('f')} · 채널 {v.get('c')} (구독 {v.get('sub') or 0:,}) "
              f"· 조회 {v.get('v') or 0:,} · {v.get('d')} · {v.get('s')}초")
        print(f"    https://www.youtube.com/watch?v={v['id']}\n")


def cmd_transcript(a):
    """영상 자막(자동 자막 포함)을 받아 텍스트로 보여 준다 — 영상을 직접 못 볼 때 내용 확인용"""
    with yt_dlp.YoutubeDL(BASE) as ydl:
        try:
            info = ydl.extract_info(a.url, download=False)
        except Exception:
            info = None
        if not info:
            print("영상 정보를 가져오지 못했습니다")
            return
        print(f"{info.get('title')} · {info.get('channel')} · {info.get('duration')}초\n설명: {(info.get('description') or '')[:500]}\n")
        tracks = {**(info.get("automatic_captions") or {}), **(info.get("subtitles") or {})}
        data = None
        for lang in ("ko", "ko-KR", "en"):
            url = next((f["url"] for f in tracks.get(lang) or [] if f.get("ext") == "json3"), None)
            if not url:
                continue
            try:
                data = json.loads(ydl.urlopen(url).read().decode("utf-8"))  # yt-dlp 의 헤더·쿠키로 요청 (직접 요청은 429)
                break
            except Exception as e:
                print(f"자막 받기 실패 ({lang}): {e}")
    if data:
        for ev in data.get("events", []):
            text = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
            if text:
                print(f"[{ev.get('tStartMs', 0) / 1000:6.1f}s] {text}")
        return
    print("자막 없음 → 영상 내용은 설명·댓글·관련 보도로만 확인 가능 (대본에 [확인필요] 표시)")


p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("mine")
s = sub.add_parser("search")
s.add_argument("query")
s.add_argument("--days", type=int, default=2)
s.add_argument("--limit", type=int, default=15)
c = sub.add_parser("check")
c.add_argument("query")
lg = sub.add_parser("log")
lg.add_argument("--days", type=int, default=7)
u = sub.add_parser("used")
u.add_argument("url")
r = sub.add_parser("radar")
r.add_argument("--days", type=int, default=2)
r.add_argument("--genre", default="1군", help='"1군", "all", 또는 장르 이름 (예: 스포츠)')
r.add_argument("--kind", default="쇼츠", help='쇼츠 / 롱폼 / 해외쇼츠 / all')
r.add_argument("--sort", default="ratio", choices=["ratio", "rise"])
r.add_argument("--top", type=int, default=30)
t = sub.add_parser("transcript")
t.add_argument("url")
a = p.parse_args()
{"mine": cmd_mine, "search": cmd_search, "check": cmd_check, "log": cmd_log, "used": cmd_used,
 "radar": cmd_radar, "transcript": cmd_transcript}[a.cmd](a)
