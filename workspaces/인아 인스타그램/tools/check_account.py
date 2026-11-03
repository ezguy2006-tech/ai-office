"""
3계정 계정 수준 점검 (읽기 전용): 팔로워·게시물 수, 최근 7일 계정 도달/조회, 게시물 종류.
토큰은 .env 에서 환경변수로만 읽고 출력하지 않는다.
"""
import os
import time

import requests
from dotenv import load_dotenv

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
load_dotenv(os.path.join(INSTA_DIR, ".env"))
GRAPH_BASE = "https://graph.instagram.com/v25.0"
KEYS = {"SEONGGIHU2": "a @seonggihu2", "GIMSARANG581": "b @gimsarang581", "KISSVERY968": "c @kissvery968"}


def get(path, token, **params):
    params["access_token"] = token
    try:
        return requests.get(f"{GRAPH_BASE}/{path}", params=params, timeout=20).json()
    except Exception as e:
        return {"error": {"message": str(e)}}


def main():
    now = int(time.time())
    for key, name in KEYS.items():
        token = os.environ.get(f"IG_TOKEN_{key}")
        print(f"\n■ {name}")
        if not token:
            print("  토큰 없음")
            continue
        me = get("me", token, fields="username,account_type,followers_count,follows_count,media_count")
        print(f"  계정: {me if 'error' not in me else me['error'].get('message')}")
        for metric in ("reach", "views"):
            r = get("me/insights", token, metric=metric, period="day", metric_type="total_value",
                    since=now - 7 * 86400, until=now)
            if "error" in r:
                print(f"  최근 7일 {metric}: 조회 실패 — {r['error'].get('message')}")
            else:
                v = r.get("data", [{}])[0].get("total_value", {}).get("value")
                print(f"  최근 7일 {metric}: {v}")
        media = get("me/media", token, fields="id,media_type,media_product_type,timestamp,caption", limit=3)
        for m in media.get("data", []):
            cap = (m.get("caption") or "").replace("\n", " ")
            tags = [w for w in cap.split() if w.startswith("#")]
            print(f"  - {m['id']} {m.get('media_type')}/{m.get('media_product_type')} {m.get('timestamp')} 해시태그 {len(tags)}개")


if __name__ == "__main__":
    main()
