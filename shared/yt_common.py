"""직원별 tools/yt_tool.py 가 함께 쓰는 유튜브 도구 공통 부분 — yt-dlp 로 공개 데이터만 읽는다.

각 직원 폴더의 yt_tool.py 는 채널 주소·폴더 경로·명령 옵션만 정하고, 실제 동작은 여기 함수를 부른다.
출력 문구는 직원 CLAUDE.md 가 그대로 기대하는 형식이므로 바꾸지 않는다.

두 계열이 있다.
- 소재 조사 계열 (정민·소라): mine / search(이번 주 필터·채널 중앙값 배수 순) / check(한국어 정규화, 상위 8개)
- 성과 분석 계열 (하루·유키·복희): perf / search(기간·길이 필터·조회수 순) / check(문자 정규화, 상위 10개) / transcript
"""
import json
import re
import statistics
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import yt_dlp
import analysis
from common import read_json, setup_stdout, write_text_atomic  # noqa: F401  (직원 도구들이 yc.setup_stdout() 로 부르는 이름 유지)


# ---------- yt-dlp 호출 ----------

class YT:
    """flat_opts: 목록(채널 탭·검색 결과)용, detail_opts: 영상 한 개 상세용"""

    def __init__(self, flat_opts, detail_opts):
        self.flat_opts = flat_opts
        self.detail_opts = detail_opts

    def flat(self, url, end=None):
        opts = {**self.flat_opts, **({"playlistend": end} if end else {})}
        with yt_dlp.YoutubeDL(opts) as y:
            return y.extract_info(url, download=False) or {}

    def detail(self, url):
        try:
            with yt_dlp.YoutubeDL(self.detail_opts) as y:
                return y.extract_info(url, download=False)
        except Exception:
            return None


def ko_options(lang="ko"):
    """소재 조사 계열: 목록·상세 모두 같은 언어 옵션"""
    base = {"quiet": True, "no_warnings": True, "skip_download": True,
            "extractor_args": {"youtube": {"lang": [lang]}}}
    return {**base, "extract_flat": True}, base


def perf_options(lang):
    """성과 분석 계열: 상세 조회는 언어 옵션 없이 — 언어 옵션을 주면 좋아요·구독자 수가 비어서 온다"""
    flat = {"quiet": True, "no_warnings": True, "extract_flat": True, "extractor_args": {"youtube": {"lang": [lang]}}}
    full = {"quiet": True, "no_warnings": True, "skip_download": True}
    return flat, full


# ---------- 글자 정규화 ----------

def norm_ko(s):
    """한글·영문·숫자만 남긴다 (소재 조사 계열)"""
    return re.sub(r"[^0-9a-zA-Z가-힣]", "", s or "")


def norm_word(s):
    """문자(일본어 포함)·숫자만 남긴다 (성과 분석 계열)"""
    return re.sub(r"[\W_]", "", s or "")


# ---------- 내 채널 ----------

def save_my_titles(yt, channel, path, skip_errors=False):
    """mine: 내 채널 쇼츠·동영상 탭 제목 전체를 파일로 저장"""
    titles = []
    for tab in ("shorts", "videos"):
        try:
            info = yt.flat(f"{channel}/{tab}")
        except Exception:
            if not skip_errors:
                raise
            continue
        titles += [e.get("title", "") for e in info.get("entries") or []]
    path.write_text("\n".join(titles), encoding="utf-8")
    print(f"내 채널 업로드 {len(titles)}편 → {path}")


def cmd_perf(yt, channel, perf_path):
    """perf: 내 채널 쇼츠·롱폼 전체 성과를 표로 + json 저장"""
    items = []
    for tab in ("shorts", "videos"):
        try:
            items += [(tab, e["id"], e.get("title")) for e in yt.flat(f"{channel}/{tab}").get("entries") or []]
        except Exception:
            pass
    with ThreadPoolExecutor(6) as ex:
        ds = list(ex.map(lambda t: yt.detail(f"https://www.youtube.com/watch?v={t[1]}"), items))
    rows, subs = [], None
    for (tab, vid, title), d in zip(items, ds):
        if not d:
            continue
        subs = d.get("channel_follower_count") or subs
        rows.append({"kind": "쇼츠" if tab == "shorts" else "롱폼", "id": vid, "title": title,
                     "date": d.get("upload_date"), "dur": d.get("duration"), "views": d.get("view_count") or 0,
                     "likes": d.get("like_count") or 0, "comments": d.get("comment_count") or 0})
    write_text_atomic(perf_path, json.dumps({"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "subs": subs, "videos": rows},
                                            ensure_ascii=False, indent=1))
    print(f"구독자 {subs} · 저장 {perf_path}\n")
    for kind in ("쇼츠", "롱폼"):
        rs = sorted([r for r in rows if r["kind"] == kind], key=lambda r: r["views"], reverse=True)
        if not rs:
            continue
        tot = sum(r["views"] for r in rs)
        med = analysis.describe([r["views"] for r in rs])["median"]
        print(f"■ {kind} {len(rs)}편 · 총 조회 {tot:,} · 평균 {tot // len(rs):,} · 중앙값 {analysis.fmt_num(med)}")
        for r in rs:
            lr = r["likes"] / r["views"] * 100 if r["views"] else 0
            print(f"  {r['views']:>7,} · 좋아요 {r['likes']:>3} ({lr:.1f}%) · {r['dur']}초 · {r['date']} · {(r['title'] or '')[:60]} · https://youtu.be/{r['id']}")
        skew = analysis.skew_note([r["views"] for r in rs])
        if skew:
            print(f"  ※ {skew}")
        if analysis.grade(len(rs)) != "충분":
            print(f"  ※ {analysis.sample_note(len(rs))}")
        print()


# ---------- 검색 ----------

def channel_median(yt, channel_url, cache):
    """채널 최근 영상(탭별 30개) 조회수 중앙값. cache 에 저장해 다시 묻지 않는다"""
    if channel_url in cache:
        return cache[channel_url]
    views = []
    for tab in ("shorts", "videos"):
        try:
            info = yt.flat(f"{channel_url}/{tab}", end=30)
        except Exception:
            continue
        views += [e["view_count"] for e in info.get("entries") or [] if e.get("view_count")]
    cache[channel_url] = statistics.median(views) if views else None
    return cache[channel_url]


def channel_medians(yt, vids, cache_path):
    cache = read_json(cache_path, {})  # 쓰다 꺼져 깨진 캐시 때문에 search 가 계속 멈추지 않게
    if not isinstance(cache, dict):
        cache = {}
    chans = {v.get("channel_url") for v in vids if v.get("channel_url")}
    with ThreadPoolExecutor(6) as ex:
        meds = dict(zip(chans, ex.map(lambda c: channel_median(yt, c, cache), chans)))
    write_text_atomic(cache_path, json.dumps(cache, ensure_ascii=False))
    return meds


def search_videos(yt, query, *, fetch, limit, days, max_dur=None, this_week=False):
    """검색 결과 상위 fetch 개를 상세 조회해 최근 days 일(그리고 max_dur 초 이하)만 limit 개 남긴다"""
    q = urllib.parse.quote(query)
    # sp=EgIIAw%3D%3D : 업로드 날짜 '이번 주' 필터
    url = f"https://www.youtube.com/results?search_query={q}" + ("&sp=EgIIAw%253D%253D" if this_week else "")
    info = yt.flat(url, end=fetch)
    urls = [e["url"] for e in (info.get("entries") or []) if e.get("url")][:fetch]
    with ThreadPoolExecutor(8) as ex:
        vids = [v for v in ex.map(yt.detail, urls) if v]
    since = (datetime.now() - timedelta(days=days)).strftime("%Y%m%d")
    return [v for v in vids if (v.get("upload_date") or "0") >= since
            and (max_dur is None or (v.get("duration") or 0) <= max_dur)][:limit]


SEARCH_NOTE = ("※ [Nx] 는 그 채널 최근 영상(쇼츠·롱폼 탭 각 30개까지) 조회 중앙값 대비 배수입니다. '?x' 는 채널 평균을 못 구한 영상이라 "
               "다른 영상과 배수로 비교하지 마세요. 조회수는 올라온 지 오래될수록 쌓이므로 업로드일이 다른 영상끼리는 공정한 비교가 아닙니다.")


def ratio_text(x):
    return (">100x" if x > 100 else f"{x:.1f}x") if x else "?x"


def print_search_by_ratio(query, days, vids, meds, long_note=False):
    """소재 조사 계열 search 출력: 채널 중앙값 대비 배수 순. long_note: 30분 넘는 영상에 '원본 생중계/풀영상' 표시"""
    rows = []
    for v in vids:
        med = meds.get(v.get("channel_url"))
        views = v.get("view_count") or 0
        rows.append((views / med if med else 0, v, med))
    rows.sort(key=lambda r: r[0], reverse=True)

    print(f"검색어: {query} · 최근 {days}일 · {len(rows)}개 (채널 평균 대비 배수 순)\n")
    for x, v, med in rows:
        d = v.get("upload_date") or ""
        medtxt = f"{int(med):,}" if med else "?"
        dur = v.get("duration") or 0
        kind = " · 원본 생중계/풀영상" if long_note and dur > 1800 else ""
        print(f"[{ratio_text(x)}] {v.get('title')}")
        print(f"    채널: {v.get('channel')} · 조회 {v.get('view_count') or 0:,} (채널 중앙값 {medtxt}) "
              f"· {d[:4]}-{d[4:6]}-{d[6:]} · {dur}초{kind}")
        print(f"    {v.get('webpage_url')}\n")
    if rows:
        print(SEARCH_NOTE)


def print_search_by_views(query, days, max_dur, vids, meds):
    """성과 분석 계열 search 출력: 조회수 순"""
    rows = [((v.get("view_count") or 0) / meds[v["channel_url"]] if meds.get(v.get("channel_url")) else 0, v) for v in vids]
    # 배수 순으로 한 번 정렬한 뒤 조회수 순으로 다시 정렬 (조회수가 같으면 배수 낮은 쪽이 먼저 — 기존 순서 유지)
    rows.sort(key=lambda r: r[0])
    rows.sort(key=lambda r: r[1].get("view_count") or 0, reverse=True)
    print(f"검색어: {query} · 최근 {days}일 · {max_dur}초 이하 · {len(rows)}개 (조회수 순)\n")
    for x, v in rows:
        print(f"[{ratio_text(x)}] {v.get('title')}")
        print(f"    채널: {v.get('channel')} · 조회 {v.get('view_count') or 0:,} · {v.get('upload_date')} · {v.get('duration')}초")
        print(f"    {v.get('webpage_url')}\n")
    if rows:
        print(SEARCH_NOTE)


# ---------- 겹침 검사 ----------

def local_files(dirs, label, exts):
    """폴더 안 완성본 파일 이름을 '(label) 이름' 으로"""
    out = []
    for d in dirs:
        if d.exists():
            out += [f"({label}) {f.stem}" for f in d.iterdir() if f.suffix.lower() in exts]
    return out


def perf_titles(perf_path):
    data = read_json(perf_path, None)
    if isinstance(data, dict) and isinstance(data.get("videos"), list):
        return [f"(내 채널) {v.get('title')}" for v in data["videos"] if isinstance(v, dict)]
    print("※ data/내채널_성과.json 이 없어 먼저 perf 를 실행하면 내 채널 제목까지 검사합니다.")
    return []


def meta_entries(files):
    out = []
    for m in files:
        try:
            data = json.loads(m.read_text(encoding="utf-8"))
            out += [f"(메타 {m.name}) {k}: {json.dumps(v, ensure_ascii=False)[:120]}" for k, v in data.items()]
        except Exception:
            pass
    return out


def print_overlap_ko(query, corpus):
    """소재 조사 계열: 2글자 이상 단어, 대소문자 구분, 상위 8개"""
    words = [norm_ko(w) for w in query.split() if len(norm_ko(w)) >= 2]
    hits = []
    for t in corpus:
        nt = norm_ko(t)
        score = sum(w in nt for w in words)
        if score:
            hits.append((score, t))
    hits.sort(reverse=True)
    if not hits:
        print("겹침 없음 → 신규")
    for s, t in hits[:8]:
        print(f"[{s}/{len(words)}] {t}")


def print_overlap_word(query, corpus):
    """성과 분석 계열: 모든 단어, 대소문자 무시, 상위 10개"""
    words = [norm_word(w) for w in query.split() if norm_word(w)]
    hits = sorted(((sum(w.lower() in norm_word(t).lower() for w in words), t) for t in corpus), reverse=True)
    hits = [h for h in hits if h[0]]
    if not hits:
        print("겹침 없음 → 신규")
    for s, t in hits[:10]:
        print(f"[{s}/{len(words)}] {t}")


# ---------- 자막 ----------

def print_caption_events(data):
    for ev in data.get("events", []):
        text = "".join(s.get("utf8", "") for s in ev.get("segs") or []).strip()
        if text:
            print(f"[{ev.get('tStartMs', 0) / 1000:6.1f}s] {text}")


def caption_url(info, lang):
    tracks = {**(info.get("automatic_captions") or {}), **(info.get("subtitles") or {})}
    return next((f["url"] for f in tracks.get(lang) or [] if f.get("ext") == "json3"), None)


def cmd_transcript(yt, url, langs=("ja", "ja-JP", "en", "ko")):
    """성과 분석 계열 transcript: 첫 번째로 받아지는 언어 자막을 출력"""
    with yt_dlp.YoutubeDL(yt.detail_opts) as y:
        try:
            info = y.extract_info(url, download=False)
        except Exception as e:
            print(f"영상 정보를 가져오지 못했습니다: {e}")
            return
        print(f"{info.get('title')} · {info.get('channel')} · {info.get('duration')}초 · 조회 {info.get('view_count') or 0:,}")
        print(f"설명: {(info.get('description') or '')[:600]}\n")
        for lang in langs:
            cu = caption_url(info, lang)
            if not cu:
                continue
            try:
                data = json.loads(y.urlopen(cu).read().decode("utf-8"))
            except Exception as e:
                print(f"자막 받기 실패 ({lang}): {e}")
                continue
            print(f"[자막 언어: {lang}]")
            print_caption_events(data)
            return
    print("자막 없음 → 설명·영상 제목·관련 자료로만 확인 (대본에 [확인필요] 표시)")


# ---------- 쇼츠레이더 ----------

RADAR_URL = "http://127.0.0.1:8792/youtube"


def load_radar(url=RADAR_URL):
    """쇼츠레이더 페이지 안의 'const D=' 자료(JSON)를 읽는다"""
    import urllib.request
    html = urllib.request.urlopen(url, timeout=30).read().decode("utf-8")
    i = html.find("const D=") + len("const D=")
    data, _ = json.JSONDecoder().raw_decode(html[i:])
    return data
