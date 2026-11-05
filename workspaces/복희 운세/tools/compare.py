"""복희용 레퍼런스 비교 도구 — 소문만복 vs 오늘도복마니 쇼츠를 같은 기준으로 집계 (공개 데이터, 읽기만).

사용법:
  python tools/compare.py collect     # 두 채널 쇼츠 최근 60개 수집 → data/비교_YYYY-MM-DD.json (2~4분)
  python tools/compare.py report      # 조회 중앙값·길이·좋아요율·업로드 시각·상위/하위 영상 비교
  python tools/compare.py thumbs      # 상위 4개씩 썸네일을 한 장으로 → data/thumbs/비교_YYYY-MM-DD.jpg
"""
import io
import json
import statistics as st
import sys
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import analysis  # noqa: E402
import yt_common as yc  # noqa: E402
from common import read_json, setup_stdout, write_text_atomic  # noqa: E402

CHANNELS = {"somun": "https://www.youtube.com/@소문만복/shorts", "mine": "https://www.youtube.com/@todaybokmani/shorts"}
DATA = Path(__file__).resolve().parent.parent / "data"
KST = timezone(timedelta(hours=9))
# 목록은 한국어, 상세 조회는 언어 옵션 없이 — 좋아요·구독자 수가 비지 않게
YT = yc.YT(*yc.perf_options("ko"))


def latest():
    files = sorted(DATA.glob("비교_*.json"))
    if not files:
        sys.exit("먼저 collect 를 실행하세요")
    data = read_json(files[-1], None)
    if not isinstance(data, dict):
        sys.exit(f"{files[-1].name} 이 깨져 있습니다. collect 를 다시 실행하세요")
    return data, files[-1].stem


def collect():
    def det(vid):
        x = YT.detail(f"https://www.youtube.com/watch?v={vid}")
        if not x:
            return {"id": vid, "error": "상세 조회 실패"}
        return {"id": vid, "date": x.get("upload_date"), "ts": x.get("timestamp"), "dur": x.get("duration"),
                "views": x.get("view_count"), "likes": x.get("like_count"), "comments": x.get("comment_count"),
                "subs": x.get("channel_follower_count")}

    out = {}
    for name, url in CHANNELS.items():
        try:
            info = YT.flat(url, end=60)
        except Exception as e:
            print(f"{name}: 채널 목록을 읽지 못했습니다 — {str(e)[:100]}")
            continue
        ents = [(e["id"], e.get("title")) for e in info.get("entries") or [] if e.get("id")]
        with ThreadPoolExecutor(6) as ex:
            ds = list(ex.map(lambda t: det(t[0]), ents))
        for (_, title), d in zip(ents, ds):
            d["title"] = title
        out[name] = {"channel": info.get("channel"), "videos": ds}
        print(f"{info.get('channel')}: {len(ds)}개 수집")
    if not out:
        # 비어 있는 파일을 '오늘 수집'으로 저장하면 report 가 계속 빈 결과만 보게 된다
        sys.exit("두 채널 모두 수집하지 못했습니다 — 인터넷 연결과 채널 주소를 확인하세요")
    path = DATA / f"비교_{datetime.now():%Y-%m-%d}.json"
    DATA.mkdir(exist_ok=True)
    write_text_atomic(path, json.dumps(out, ensure_ascii=False, indent=1))
    print(f"저장: {path}")


def report():
    d, stem = latest()
    print(f"기준 파일: {stem}")
    summary = {}  # 채널별 조회 목록·구독자 — 마지막에 두 채널을 비교하는 요약에 쓴다
    for name, c in d.items():
        v = [x for x in c.get("videos", []) if isinstance(x, dict) and "error" not in x]
        if not v:
            print(f"\n■ {c.get('channel') or name} · 수집된 쇼츠 없음 (collect 를 다시 실행해 보세요)")
            continue
        views = [x["views"] or 0 for x in v]
        summary[name] = {"label": c.get("channel") or name, "views": views, "subs": v[0].get("subs")}
        lr = [(x["likes"] or 0) / max(x["views"] or 1, 1) * 100 for x in v]
        hrs = Counter(datetime.fromtimestamp(x["ts"], KST).hour for x in v if x.get("ts"))
        dates = sorted(x["date"] for x in v if x.get("date"))
        durs = [x["dur"] for x in v if x.get("dur") is not None]
        span = f" ({dates[0]}~{dates[-1]})" if dates else ""
        print(f"\n■ {c['channel']} · 구독 {v[0].get('subs')} · 쇼츠 {len(v)}개{span}")
        print(f"  조회 중앙값 {st.median(views):,.0f} · 평균 {st.mean(views):,.0f} · 최고 {max(views):,} · 최저 {min(views):,}")
        dur_txt = f"{st.median(durs)}초" if durs else "?"
        print(f"  길이 중앙값 {dur_txt} · 좋아요율 중앙값 {st.median(lr):.2f}% · 업로드 시각 {hrs.most_common(4)}")
        for label, rows in (("상위", sorted(v, key=lambda x: -(x['views'] or 0))[:8]), ("하위", sorted(v, key=lambda x: x['views'] or 0)[:5])):
            print(f"  {label}:")
            for x in rows:
                print(f"    {x['views'] or 0:>8,} {x.get('dur')}초 {x.get('date')} | {x.get('title')}")
        skew = analysis.skew_note(views)
        if skew:
            print(f"  ※ {skew}")
    if len(summary) == 2:
        (_, a), (_, b) = summary.items()
        note = analysis.compare_note(a["label"], a["views"], b["label"], b["views"])
        if note:
            print(f"\n■ 두 채널 비교\n  {note}")
            if a.get("subs") and b.get("subs") and a["subs"] != b["subs"]:
                print(f"  ※ 구독자 {a['label']} {a['subs']:,} vs {b['label']} {b['subs']:,} — 구독자 규모가 다르면 조회 차이의 원인을 화면·주제 때문이라고 단정하지 마세요")


def _download(url):
    return urllib.request.urlopen(url, timeout=20).read()


def thumbs():
    d, stem = latest()
    try:
        from PIL import Image
    except ImportError:
        sys.exit("Pillow 가 필요합니다: py -m pip install Pillow")
    (DATA / "thumbs").mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (4 * 270, 2 * 480), "white")
    missing = 0
    for r, name in enumerate(("somun", "mine")):
        vids = [x for x in (d.get(name) or {}).get("videos", []) if isinstance(x, dict) and "error" not in x]
        for col, x in enumerate(sorted(vids, key=lambda x: -(x["views"] or 0))[:4]):
            data = None
            for kind in ("oardefault", "hqdefault"):
                try:
                    data = _download(f"https://i.ytimg.com/vi/{x['id']}/{kind}.jpg")
                    break
                except Exception:
                    continue
            if data is None:  # 썸네일 하나를 못 받아도 나머지로 그림을 만든다
                missing += 1
                continue
            im = Image.open(io.BytesIO(data)).convert("RGB")
            w, h = im.size
            if w > h:
                nw = int(h * 9 / 16)
                im = im.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
            sheet.paste(im.resize((270, 480)), (col * 270, r * 480))
    out = DATA / "thumbs" / f"{stem}.jpg"
    sheet.save(out)
    note = f" — 썸네일 {missing}개는 받지 못해 비워 둠" if missing else ""
    print(f"저장: {out} (윗줄 소문만복 상위 4 · 아랫줄 오늘도복마니 상위 4){note}")


def main(argv=None):
    setup_stdout()
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "report"
    commands = {"collect": collect, "report": report, "thumbs": thumbs}
    if cmd not in commands:
        sys.exit(f"알 수 없는 명령: {cmd} — collect / report / thumbs 중 하나를 쓰세요")
    commands[cmd]()


if __name__ == "__main__":
    main()
