"""
3계정 최근 게시물 조회수(조회·도달) 점검.
insta-cardnews/.env의 토큰을 그대로 사용 (토큰 값은 출력하지 않음).
"""
import os
import re

import requests
from dotenv import load_dotenv

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
load_dotenv(os.path.join(INSTA_DIR, ".env"))

GRAPH_BASE = "https://graph.instagram.com/v25.0"
TIMEOUT = 20

# auto_post_log.txt에서 확인된 각 계정의 최근 게시 media_id (성공한 것만)
RECENT_MEDIA = {
    "SEONGGIHU2": ["18086872565316574", "18130107343853507", "18199858795352500", "17866152135686714", "18428009794147270"],
    "GIMSARANG581": ["18092655977207448", "17953823781267363", "18032245100687074", "18082414427717516", "18132817327779142"],
    "KISSVERY968": ["17910693441578532", "18123597745927755", "18361215595221558", "18108663644299850", "18074015351760793"],
}

NAME = {"SEONGGIHU2": "a @seonggihu2", "GIMSARANG581": "b @gimsarang581", "KISSVERY968": "c @kissvery968"}


class TokenMissing(Exception):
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
        return f"토큰 만료·무효 (코드 {code}) — .env 의 IG_TOKEN_* 를 새로 발급받은 값으로 바꿔야 합니다"
    if code in (4, 17, 32, 613) or status == 429:
        return f"요청 한도 초과(레이트 리밋, 코드 {code or status}) — 한참 뒤에 다시 시도하세요"
    msg = scrub(err.get("message") or "알 수 없는 오류")
    return f"{msg} (코드 {code})" if code is not None else msg


def get_token(key: str) -> str:
    token = os.environ.get(f"IG_TOKEN_{key}")
    if not token:
        raise TokenMissing(f"IG_TOKEN_{key} 없음")
    return token


def graph_get(path: str, params: dict) -> dict:
    """항상 dict 를 돌려준다. 실패하면 {"error": {"message": 읽을 수 있는 이유}}"""
    try:
        resp = requests.get(f"{GRAPH_BASE}/{path}", params=params, timeout=TIMEOUT)
    except requests.Timeout:
        return {"error": {"message": f"시간 초과 ({TIMEOUT}초 안에 응답 없음)"}}
    except requests.RequestException as e:
        return {"error": {"message": f"네트워크 오류 — {scrub(type(e).__name__)}"}}
    try:
        body = resp.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        if resp.status_code == 429:
            return {"error": {"message": explain({}, 429)}}
        return {"error": {"message": f"빈 응답 또는 JSON 아님 (HTTP {resp.status_code})"}}
    if "error" in body:
        return {"error": {"message": explain(body["error"] or {}, resp.status_code)}}
    if resp.status_code >= 400:
        return {"error": {"message": explain({}, resp.status_code) if resp.status_code == 429 else f"HTTP {resp.status_code}"}}
    return body


def fetch_media(media_id: str, token: str) -> dict:
    return graph_get(media_id, {
        "fields": "caption,media_type,permalink,timestamp,like_count,comments_count",
        "access_token": token,
    })


def fetch_insights(media_id: str, token: str) -> dict:
    return graph_get(f"{media_id}/insights", {
        "metric": "views,reach,likes,comments,saved,shares,total_interactions", "access_token": token,
    })


def insight_values(ins: dict) -> dict:
    """{"views": 12, ...}. 값이 없는 지표는 None (0 으로 바꾸지 않는다)"""
    out = {}
    for d in ins.get("data") or []:
        vals = d.get("values") or []
        v = vals[0].get("value") if vals else (d.get("total_value") or {}).get("value")
        out[d.get("name", "?")] = v
    return out


def main():
    failed = False
    for key, media_ids in RECENT_MEDIA.items():
        print(f"\n■ {key} {NAME[key]}")
        try:
            token = get_token(key)
        except TokenMissing as e:
            print(f"  토큰 없음 — {e} (이 계정은 건너뜀)")
            failed = True
            continue
        for mid in media_ids:
            info = fetch_media(mid, token)
            if "error" in info:
                print(f"  - {mid}: 조회 실패 — {info['error'].get('message')}")
                failed = True
                continue
            ts = info.get("timestamp", "")
            like = info.get("like_count", "?")
            comment = info.get("comments_count", "?")
            print(f"  - {mid} ({ts}) 좋아요 {like} / 댓글 {comment}")

            ins = fetch_insights(mid, token)
            if "error" in ins:
                print(f"    조회수(insights) 실패 — {ins['error'].get('message')}")
                failed = True
                continue
            values = insight_values(ins)
            print(f"    {values if values else '인사이트 값 없음 (빈 응답)'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
