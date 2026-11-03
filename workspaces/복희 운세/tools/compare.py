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

import yt_dlp

sys.stdout.reconfigure(encoding="utf-8")
CHANNELS = {"somun": "https://www.youtube.com/@소문만복/shorts", "mine": "https://www.youtube.com/@todaybokmani/shorts"}
DATA = Path(__file__).resolve().parent.parent / "data"
TODAY = datetime.now().strftime("%Y-%m-%d")
KST = timezone(timedelta(hours=9))


def latest():
    files = sorted(DATA.glob("비교_*.json"))
    if not files:
        sys.exit("먼저 collect 를 실행하세요")
    return json.loads(files[-1].read_text(encoding="utf-8")), files[-1].stem


def collect():
    flat = {"quiet": True, "no_warnings": True, "extract_flat": True, "playlistend": 60,
            "extractor_args": {"youtube": {"lang": ["ko"]}}}
    full = {"quiet": True, "no_warnings": True, "skip_download": True}  # 언어 옵션 없이 — 좋아요·구독자 수가 비지 않게

    def det(vid):
        try:
            with yt_dlp.YoutubeDL(full) as y:
                x = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
            return {"id": vid, "date": x.get("upload_date"), "ts": x.get("timestamp"), "dur": x.get("duration"),
                    "views": x.get("view_count"), "likes": x.get("like_count"), "comments": x.get("comment_count"),
                    "subs": x.get("channel_follower_count")}
        except Exception as e:
            return {"id": vid, "error": str(e)[:100]}

    out = {}
    for name, url in CHANNELS.items():
        with yt_dlp.YoutubeDL(flat) as y:
            info = y.extract_info(url, download=False)
        ents = [(e["id"], e.get("title")) for e in info["entries"]]
        with ThreadPoolExecutor(6) as ex:
            ds = list(ex.map(lambda t: det(t[0]), ents))
        for (_, title), d in zip(ents, ds):
            d["title"] = title
        out[name] = {"channel": info.get("channel"), "videos": ds}
        print(f"{info.get('channel')}: {len(ds)}개 수집")
    path = DATA / f"비교_{TODAY}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {path}")


def report():
    d, stem = latest()
    print(f"기준 파일: {stem}")
    for name, c in d.items():
        v = [x for x in c["videos"] if "error" not in x]
        views = [x["views"] or 0 for x in v]
        lr = [(x["likes"] or 0) / max(x["views"] or 1, 1) * 100 for x in v]
        hrs = Counter(datetime.fromtimestamp(x["ts"], KST).hour for x in v if x.get("ts"))
        dates = sorted(x["date"] for x in v)
        print(f"\n■ {c['channel']} · 구독 {v[0].get('subs')} · 쇼츠 {len(v)}개 ({dates[0]}~{dates[-1]})")
        print(f"  조회 중앙값 {st.median(views):,.0f} · 평균 {st.mean(views):,.0f} · 최고 {max(views):,} · 최저 {min(views):,}")
        print(f"  길이 중앙값 {st.median(x['dur'] for x in v)}초 · 좋아요율 중앙값 {st.median(lr):.2f}% · 업로드 시각 {hrs.most_common(4)}")
        for label, rows in (("상위", sorted(v, key=lambda x: -(x['views'] or 0))[:8]), ("하위", sorted(v, key=lambda x: x['views'] or 0)[:5])):
            print(f"  {label}:")
            for x in rows:
                print(f"    {x['views'] or 0:>8,} {x['dur']}초 {x['date']} | {x['title']}")


def thumbs():
    d, stem = latest()
    from PIL import Image
    (DATA / "thumbs").mkdir(exist_ok=True)
    sheet = Image.new("RGB", (4 * 270, 2 * 480), "white")
    for r, name in enumerate(("somun", "mine")):
        v = sorted([x for x in d[name]["videos"] if "error" not in x], key=lambda x: -(x["views"] or 0))[:4]
        for col, x in enumerate(v):
            try:
                data = urllib.request.urlopen(f"https://i.ytimg.com/vi/{x['id']}/oardefault.jpg", timeout=20).read()
            except Exception:
                data = urllib.request.urlopen(f"https://i.ytimg.com/vi/{x['id']}/hqdefault.jpg", timeout=20).read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            w, h = im.size
            if w > h:
                nw = int(h * 9 / 16)
                im = im.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
            sheet.paste(im.resize((270, 480)), (col * 270, r * 480))
    out = DATA / "thumbs" / f"{stem}.jpg"
    sheet.save(out)
    print(f"저장: {out} (윗줄 소문만복 상위 4 · 아랫줄 오늘도복마니 상위 4)")


{"collect": collect, "report": report, "thumbs": thumbs}[sys.argv[1] if len(sys.argv) > 1 else "report"]()
