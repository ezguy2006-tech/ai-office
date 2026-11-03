"""
3계정 계정 수준 점검 (읽기 전용): 팔로워·게시물 수, 최근 7일 계정 도달/조회, 게시물 종류.
토큰은 .env 에서 환경변수로만 읽고 출력하지 않는다.
"""
import os
import re
import time

import requests
from dotenv import load_dotenv

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
load_dotenv(os.path.join(INSTA_DIR, ".env"))
GRAPH_BASE = "https://graph.instagram.com/v25.0"
KEYS = {"SEONGGIHU2": "a @seonggihu2", "GIMSARANG581": "b @gimsarang581", "KISSVERY968": "c @kissvery968"}
TIMEOUT = 20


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


def get(path, token, **params):
    """항상 dict 를 돌려준다. 실패하면 {"error": {"message": 읽을 수 있는 이유}}"""
    params["access_token"] = token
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


def main():
    now = int(time.time())
    for key, name in KEYS.items():
        token = os.environ.get(f"IG_TOKEN_{key}")
        print(f"\n■ {name}")
        if not token:
            print(f"  토큰 없음 (환경변수 IG_TOKEN_{key} 가 비어 있음)")
            continue
        me = get("me", token, fields="username,account_type,followers_count,follows_count,media_count")
        print(f"  계정: {me if 'error' not in me else me['error'].get('message')}")
        for metric in ("reach", "views"):
            r = get("me/insights", token, metric=metric, period="day", metric_type="total_value",
                    since=now - 7 * 86400, until=now)
            if "error" in r:
                print(f"  최근 7일 {metric}: 조회 실패 — {r['error'].get('message')}")
            else:
                data = r.get("data") or [{}]
                v = (data[0].get("total_value") or {}).get("value")
                # 값이 없을 때 None 을 숫자처럼 찍지 않는다
                print(f"  최근 7일 {metric}: {v if v is not None else '값 없음 (API 응답에 수치가 없음)'}")
        media = get("me/media", token, fields="id,media_type,media_product_type,timestamp,caption", limit=3)
        if "error" in media:
            print(f"  최근 게시물: 조회 실패 — {media['error'].get('message')}")
            continue
        for m in media.get("data", []):
            cap = (m.get("caption") or "").replace("\n", " ")
            tags = [w for w in cap.split() if w.startswith("#")]
            print(f"  - {m['id']} {m.get('media_type')}/{m.get('media_product_type')} {m.get('timestamp')} 해시태그 {len(tags)}개")


if __name__ == "__main__":
    main()
