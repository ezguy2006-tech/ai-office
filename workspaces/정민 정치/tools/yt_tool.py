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
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 공통 부분: 저장소의 shared/yt_common.py (ai-office/workspaces/<직원>/tools/ 에서 세 단계 위)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
import yt_common as yc  # noqa: E402

MY_CHANNEL = "https://www.youtube.com/@yeouido_translator"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
MINE = DATA / "내채널_업로드목록.txt"
# 아직 안 올렸지만 이미 만든 영상도 겹침 검사에 넣는다
PROJECT = Path(r"C:\Users\ezguy\Downloads\안티정치")
LOCAL_DIRS = [PROJECT / "01. 올리기전", PROJECT / "01. 올리기전" / "완료"]
CACHE = DATA / "_채널평균_캐시.json"
RADAR_URL = yc.RADAR_URL

YT = yc.YT(*yc.ko_options("ko"))
norm = yc.norm_ko


def cmd_mine(_):
    yc.save_my_titles(YT, MY_CHANNEL, MINE)


def cmd_search(a):
    vids = yc.search_videos(YT, a.query, fetch=a.limit * 2, limit=a.limit, days=a.days, this_week=True)
    meds = yc.channel_medians(YT, vids, CACHE)
    yc.print_search_by_ratio(a.query, a.days, vids, meds, long_note=True)


def cmd_check(a):
    if not MINE.exists():
        cmd_mine(a)
    corpus = MINE.read_text(encoding="utf-8").splitlines()
    corpus += yc.local_files(LOCAL_DIRS, "로컬", (".mp4", ".txt"))
    yc.print_overlap_ko(a.query, corpus)


def load_radar():
    return yc.load_radar(RADAR_URL)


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
    r = sub.add_parser("radar")
    r.add_argument("--days", type=int, default=2)
    r.add_argument("--genre", default="뉴스·정치·사건", help='장르 이름 또는 "all"')
    r.add_argument("--kind", default="all", help="쇼츠 / 롱폼 / all")
    r.add_argument("--keyword", default="", help="제목에 모두 들어가야 할 단어 (예: 국감)")
    r.add_argument("--sort", default="ratio", choices=["ratio", "views"])
    r.add_argument("--top", type=int, default=30)
    a = p.parse_args(argv)
    {"mine": cmd_mine, "search": cmd_search, "check": cmd_check, "radar": cmd_radar}[a.cmd](a)


if __name__ == "__main__":
    main()
