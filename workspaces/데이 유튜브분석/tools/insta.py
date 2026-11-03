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
import re
import sys
from datetime import datetime
from pathlib import Path

INSTA = Path(r"C:\Users\ezguy\Downloads\클로드\insta-cardnews")
ACCOUNTS = {"seonggihu2": "a · 깃허브 무료 AI 스킬 (예전 AI 부업)", "gimsarang581": "b · 짠테크·앱테크", "kissvery968": "c · 다이어트"}
DATA = Path(__file__).resolve().parent.parent / "data" / "insta"
DATA.mkdir(parents=True, exist_ok=True)
MEDIA_METRICS = "reach,views,saved,shares,total_interactions"
TIMEOUT = 20


class GraphError(RuntimeError):
    pass


def scrub(text):
    """메시지에 토큰이 섞여 나가지 않게 가린다 (requests 연결 오류 메시지에는 access_token 이 든 URL 이 들어 있다)"""
    text = re.sub(r"(access_token=)[^&\s'\"]+", r"\1***", str(text))
    for k, v in os.environ.items():
        if k.startswith("IG_TOKEN_") and v and len(v) >= 8:
            text = text.replace(v, "***")
    return text


def explain(err, status=None):
    """Graph API 오류를 사람이 읽을 이유로"""
    code = err.get("code")
    if code == 190 or (err.get("type") == "OAuthException" and code in (102, 463, 467)):
        return f"토큰 만료·무효 (코드 {code}) — insta-cardnews .env 의 IG_TOKEN_* 를 새로 발급받은 값으로 바꿔야 합니다"
    if code in (4, 17, 32, 613) or status == 429:
        return f"요청 한도 초과(레이트 리밋, 코드 {code or status}) — 한참 뒤에 다시 시도하세요"
    msg = scrub(err.get("message") or "API 오류")
    return f"{msg} (코드 {code})" if code is not None else msg


def graph_get(requests, url, params):
    """성공하면 응답 dict, 실패하면 GraphError(읽을 수 있는 이유, 토큰 없음)"""
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.Timeout:
        raise GraphError(f"시간 초과 ({TIMEOUT}초 안에 응답 없음)") from None
    except requests.RequestException as e:
        raise GraphError(f"네트워크 오류 — {type(e).__name__}") from None
    try:
        body = resp.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise GraphError(explain({}, 429) if resp.status_code == 429 else f"빈 응답 또는 JSON 아님 (HTTP {resp.status_code})")
    if "error" in body:
        raise GraphError(explain(body["error"] or {}, resp.status_code))
    if resp.status_code >= 400:
        raise GraphError(explain({}, 429) if resp.status_code == 429 else f"HTTP {resp.status_code}")
    return body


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
            p = graph_get(requests, f"{B}/{uid}", {"fields": "username,followers_count,follows_count,media_count",
                                                   "access_token": token})
            acc.update({k: p.get(k) for k in ("username", "followers_count", "follows_count", "media_count")})
            # 게시물 목록을 못 읽으면 '게시물 0개'로 저장하지 않고 계정 오류로 남긴다 (조용히 0 이 되는 것 방지)
            m = graph_get(requests, f"{B}/{uid}/media", {"fields": "id,media_type,timestamp,caption,like_count,comments_count,permalink",
                                                          "limit": 25, "access_token": token})
            for d in m.get("data") or []:
                try:
                    ins = graph_get(requests, f"{B}/{d['id']}/insights", {"metric": MEDIA_METRICS, "access_token": token})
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
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {path}")


def report(a):
    snaps = sorted(p for p in DATA.glob("20*.json"))
    cur_p = DATA / f"{a.date}.json"
    if not cur_p.exists():
        print(f"{a.date} 스냅샷이 없습니다. 먼저 snapshot 을 실행하세요.")
        return
    cur = json.loads(cur_p.read_text(encoding="utf-8"))
    prev = [p for p in snaps if p.stem < a.date]
    old = json.loads(prev[-1].read_text(encoding="utf-8")) if prev else None
    print(f"기준 {cur['date']} {cur['time']} · 비교 {old['date'] if old else '없음(첫 집계)'}\n")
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
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("snapshot")
    r = sub.add_parser("report")
    r.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    args = p.parse_args(argv)
    {"snapshot": snapshot, "report": report}[args.cmd](args)


if __name__ == "__main__":
    main()
