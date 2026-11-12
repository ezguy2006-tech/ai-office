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
  python tools/yt_tool.py transcript "영상 URL"
      영상 자막(한국어 → 영어 순)으로 내용 확인 — A형 대본 사실 확인용
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 공통 부분: 저장소의 shared/yt_common.py (ai-office/workspaces/<직원>/tools/ 에서 세 단계 위)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
import yt_common as yc  # noqa: E402

MY_CHANNEL = "https://www.youtube.com/@today-teojim"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
MINE = DATA / "내채널_업로드목록.txt"
CACHE = DATA / "_채널평균_캐시.json"
# 아직 안 올렸지만 이미 만든 영상, 소스 로그도 겹침 검사에 넣는다
PROJECT = Path(r"C:\Users\ezguy\Downloads\오늘뭐터짐 안티")
LOCAL_DIRS = [PROJECT / "1. 올리기전", PROJECT / "1. 올리기전" / "완료"]
SOURCE_LOG = PROJECT / "source_log.json"
RADAR_URL = yc.RADAR_URL
GROUP1 = ["연예·예능·아이돌", "사연·썰", "뉴스·정치·사건"]  # 1군: 아이돌 서사 / 공분형 실화 사건 (정치는 제외)
OTHER = ["웃김·개그·상황극", "드라마·영화·애니클립", "해외반응·외국인", "스포츠", "동물", "기타"]

YT = yc.YT(*yc.ko_options("ko"))
norm = yc.norm_ko


def load_log():
    try:
        return json.loads(SOURCE_LOG.read_text(encoding="utf-8"))
    except Exception:
        return []


def cmd_mine(_):
    yc.save_my_titles(YT, MY_CHANNEL, MINE, skip_errors=True)


def cmd_search(a):
    vids = yc.search_videos(YT, a.query, fetch=a.limit * 2, limit=a.limit, days=a.days, this_week=True)
    meds = yc.channel_medians(YT, vids, CACHE)
    yc.print_search_by_ratio(a.query, a.days, vids, meds)


def cmd_check(a):
    if not MINE.exists():
        cmd_mine(a)
    corpus = MINE.read_text(encoding="utf-8").splitlines()
    corpus += yc.local_files(LOCAL_DIRS, "로컬", (".mp4", ".txt"))
    corpus += [f"(소스로그) {e.get('title')} / {e.get('artist')}" for e in load_log()]
    yc.print_overlap_ko(a.query, corpus)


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


def load_radar():
    return yc.load_radar(RADAR_URL)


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
    with yc.yt_dlp.YoutubeDL(YT.detail_opts) as ydl:
        try:
            info = ydl.extract_info(a.url, download=False)
        except Exception:
            info = None
        if not info:
            print("영상 정보를 가져오지 못했습니다")
            return
        print(f"{info.get('title')} · {info.get('channel')} · {info.get('duration')}초\n설명: {(info.get('description') or '')[:500]}\n")
        data = None
        for lang in ("ko", "ko-KR", "en"):
            url = yc.caption_url(info, lang)
            if not url:
                continue
            try:
                data = json.loads(ydl.urlopen(url).read().decode("utf-8"))  # yt-dlp 의 헤더·쿠키로 요청 (직접 요청은 429)
                break
            except Exception as e:
                print(f"자막 받기 실패 ({lang}): {e}")
    if data:
        yc.print_caption_events(data)
        return
    print("자막 없음 → 영상 내용은 설명·댓글·관련 보도로만 확인 가능 (대본에 [확인필요] 표시)")


def main(argv=None):
    yc.setup_stdout()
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
    a = p.parse_args(argv)
    {"mine": cmd_mine, "search": cmd_search, "check": cmd_check, "log": cmd_log, "used": cmd_used,
     "radar": cmd_radar, "transcript": cmd_transcript}[a.cmd](a)


if __name__ == "__main__":
    main()
