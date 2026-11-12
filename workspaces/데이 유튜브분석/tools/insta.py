"""데이(통합 분석)용 인스타 집계 도구 — Instagram Graph API 로 읽기만 한다 (게시·수정 없음).

사용법:
  python tools/insta.py snapshot    # a·b·c 3계정 프로필 + 게시물별 성과를 data/insta/YYYY-MM-DD.json 에 저장
  python tools/insta.py report      # 오늘 스냅샷을 직전과 비교해 계정별 요약

- 토큰은 insta-cardnews\\.env 의 IG_TOKEN_* 를 ig_api.get_account 로 읽는다. 토큰 값은 절대 출력·저장하지 않는다.
- @sgiiin_o(승진)는 API 연결이 없다. 사용자가 인사이트를 붙여 주면 data/insta/sgiiin_수동.md 에 날짜와 함께 적는다.
"""
import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import analysis  # noqa: E402
import common  # noqa: E402
from ig_common import GraphError, graph_request, scrub  # noqa: E402

INSTA = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
ACCOUNTS = {"seonggihu2": "a · 깃허브 무료 AI 스킬 (예전 AI 부업)", "gimsarang581": "b · 짠테크·앱테크", "kissvery968": "c · 다이어트"}
DATA = Path(__file__).resolve().parent.parent / "data" / "insta"
DATA.mkdir(parents=True, exist_ok=True)
MEDIA_METRICS = "reach,views,saved,shares,total_interactions"


def api():
    os.chdir(INSTA)  # ig_api 가 이 폴더의 .env 를 읽는다
    sys.path.insert(0, str(INSTA))
    import requests
    import ig_api
    return requests, ig_api


def snapshot(_):
    requests, ig_api = api()
    B = ig_api.GRAPH_BASE
    out = {"date": datetime.now().strftime("%Y-%m-%d"), "time": datetime.now().strftime("%H:%M"), "accounts": {}}
    for key, label in ACCOUNTS.items():
        acc = {"label": label, "error": None, "media": []}
        try:
            token, uid = ig_api.get_account(key)
            if not token:
                raise GraphError(f"토큰 없음 (IG_TOKEN_{key.upper()} 가 비어 있음)")
            p = graph_request(requests, f"{B}/{uid}", {"fields": "username,followers_count,follows_count,media_count",
                                                   "access_token": token})
            acc.update({k: p.get(k) for k in ("username", "followers_count", "follows_count", "media_count")})
            # 게시물 목록을 못 읽으면 '게시물 0개'로 저장하지 않고 계정 오류로 남긴다 (조용히 0 이 되는 것 방지)
            m = graph_request(requests, f"{B}/{uid}/media", {"fields": "id,media_type,timestamp,caption,like_count,comments_count,permalink",
                                                          "limit": 25, "access_token": token})
            for d in m.get("data") or []:
                try:
                    ins = graph_request(requests, f"{B}/{d['id']}/insights", {"metric": MEDIA_METRICS, "access_token": token})
                    stats = {x["name"]: (x.get("values") or [{}])[0].get("value") for x in ins.get("data") or []}
                    ins_err = None if stats else "인사이트 값 없음 (빈 응답)"
                except GraphError as e:
                    stats, ins_err = {}, str(e)
                acc["media"].append({"id": d["id"], "type": d.get("media_type"), "date": (d.get("timestamp") or "")[:10],
                                     "caption": (d.get("caption") or "")[:60].replace("\n", " "),
                                     "likes": d.get("like_count"), "comments": d.get("comments_count"),
                                     "permalink": d.get("permalink"), **stats,
                                     "insight_error": ins_err})
        except (Exception, SystemExit) as e:
            acc["error"] = scrub(e)[:200] or type(e).__name__
        out["accounts"][key] = acc
    path = DATA / f"{out['date']}.json"
    common.write_text_atomic(path, json.dumps(out, ensure_ascii=False, indent=1))
    print(f"저장: {path}")


def report(a):
    snaps = sorted(p for p in DATA.glob("20*.json"))
    cur_p = DATA / f"{a.date}.json"
    if not cur_p.exists():
        print(f"{a.date} 스냅샷이 없습니다. 먼저 snapshot 을 실행하세요.")
        return
    cur = common.read_json(cur_p, None)
    if not isinstance(cur, dict) or not isinstance(cur.get("accounts"), dict):
        print(f"{cur_p.name} 이 깨져 있습니다. snapshot 을 다시 실행하세요.")
        return
    prev = [p for p in snaps if p.stem < a.date]
    old = common.read_json(prev[-1], None) if prev else None  # 직전 파일이 깨졌으면 '비교 없음'으로
    if not isinstance(old, dict):
        old = None
    gap = analysis.gap_days(cur.get("date"), old.get("date")) if old else None
    when = f" ({gap}일 전)" if gap and gap > 0 else ""  # 하루 걸러 실행하면 팔로워 증감도 그만큼의 기간 변화다
    print(f"기준 {cur.get('date', a.date)} {cur.get('time', '')} · 비교 {str(old.get('date')) + when if old else '없음(첫 집계)'}\n")
    for key, acc in cur["accounts"].items():
        print(f"■ @{key} ({acc['label']})")
        if acc.get("error"):
            print(f"  ❌ 읽기 실패: {acc['error']}\n")
            continue
        o = (old or {}).get("accounts", {}).get(key, {})
        df = (f" ({acc['followers_count'] - o['followers_count']:+})"
              if o.get("followers_count") is not None and acc.get("followers_count") is not None else "")
        media = acc["media"]
        tot = lambda k: sum(m.get(k) or 0 for m in media)
        print(f"  팔로워 {acc.get('followers_count')}{df} · 게시물 {acc.get('media_count')}개")
        print(f"  최근 {len(media)}개 합계: 도달 {tot('reach')} · 조회 {tot('views')} · 저장 {tot('saved')} · 공유 {tot('shares')} "
              f"· 좋아요 {tot('likes')} · 댓글 {tot('comments')}")
        for m in sorted(media, key=lambda m: m.get("views") or 0, reverse=True)[:3]:
            print(f"    {m['date']} 조회 {m.get('views')} · 도달 {m.get('reach')} · 저장 {m.get('saved')} · {m['caption']} · {m.get('permalink')}")
        reach = [m.get("reach") for m in media]
        d = analysis.describe(reach)
        if d:
            dv = analysis.describe([m.get("views") for m in media])
            print(f"  게시물당 도달 중앙값 {analysis.fmt_num(d['median'])}" + (f" · 조회 중앙값 {analysis.fmt_num(dv['median'])}" if dv else ""))
            if analysis.grade(d["n"]) != "충분":
                print(f"    ※ {analysis.sample_note(d['n'], '개')}")
            skew = analysis.skew_note(reach)
            if skew:
                print(f"    ※ {skew}")
        failed = [m for m in media if m.get("insight_error")]
        if failed:
            print(f"  ⚠️ 인사이트 {len(failed)}/{len(media)}개 읽기 실패 — 위 합계에서 빠짐 ({failed[0]['insight_error']})")
        # 인사이트를 하나도 못 읽었으면 '도달 0'으로 단정하지 않는다
        if media and len(failed) < len(media) and tot("reach") == 0:
            print("  ⚠️ 최근 게시물 도달이 전부 0 — 피드 노출이 거의 없는 상태")
        print()
    manual = DATA / "sgiiin_수동.md"
    print("■ @sgiiin_o (승진) — API 연결 없음:", "사용자 제공 수치 있음 → data/insta/sgiiin_수동.md" if manual.exists() else "수치 없음 (사용자에게 인사이트 요청)")


def main(argv=None):
    common.setup_stdout()
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("snapshot")
    r = sub.add_parser("report")
    r.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = p.parse_args(argv)
    {"snapshot": snapshot, "report": report}[args.cmd](args)


if __name__ == "__main__":
    main()
