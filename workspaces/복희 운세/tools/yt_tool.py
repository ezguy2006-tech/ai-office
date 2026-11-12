"""복희(오늘도복마니 · 운세 쇼츠)용 유튜브 도구 — yt-dlp 로 공개 데이터만 읽는다.

사용법:
  python tools/yt_tool.py perf
      내 채널(@todaybokmani) 쇼츠·롱폼 전체 성과(조회·좋아요·좋아요율·길이·날짜)를 표로 + data/내채널_성과.json 저장
  python tools/yt_tool.py search "띠별 운세" [--days 1095] [--limit 15] [--max-dur 900]
      레퍼런스 영상 찾기 — 조회수, 채널 평균 대비 배수, 길이, 링크
  python tools/yt_tool.py check "말띠"
      이미 올렸거나 발행 예정인 소재인지 검사 (내 채널 + history.json 발행 기록)
  python tools/yt_tool.py transcript "영상 URL"
      영상 자막(한국어 우선)으로 내용 확인
"""
import argparse
import json
import sys
from pathlib import Path

# 공통 부분: 저장소의 shared/yt_common.py (ai-office/workspaces/<직원>/tools/ 에서 세 단계 위)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))
import yt_common as yc  # noqa: E402

MY_CHANNEL = "https://www.youtube.com/@todaybokmani"
DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)
PERF = DATA / "내채널_성과.json"
CACHE = DATA / "_채널평균_캐시.json"
PROJECT = Path(r"C:\Users\ezguy\Downloads\안티운세")
LOCAL_DIRS = []
META_FILES = []
HISTORY = PROJECT / "history.json"  # 자동 발행 기록 (date, slot, title, type)

YT = yc.YT(*yc.perf_options("ko"))


def cmd_perf(_):
    yc.cmd_perf(YT, MY_CHANNEL, PERF)


def cmd_search(a):
    vids = yc.search_videos(YT, a.query, fetch=a.limit * 4, limit=a.limit, days=a.days, max_dur=a.max_dur)
    meds = yc.channel_medians(YT, vids, CACHE)
    yc.print_search_by_views(a.query, a.days, a.max_dur, vids, meds)


def cmd_check(a):
    corpus = yc.perf_titles(PERF)
    corpus += yc.local_files(LOCAL_DIRS, "완성본", (".mp4",))
    corpus += yc.meta_entries(META_FILES)
    try:
        corpus += [f"(발행기록 {h.get('date')} {h.get('slot')}) {h.get('title')}" for h in json.loads(HISTORY.read_text(encoding="utf-8"))]
    except Exception:
        pass
    yc.print_overlap_word(a.query, corpus)


def cmd_transcript(a):
    yc.cmd_transcript(YT, a.url, langs=("ko", "ko-KR", "en", "ja"))


def main(argv=None):
    yc.setup_stdout()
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
    a = p.parse_args(argv)
    {"perf": cmd_perf, "search": cmd_search, "check": cmd_check, "transcript": cmd_transcript}[a.cmd](a)


if __name__ == "__main__":
    main()
