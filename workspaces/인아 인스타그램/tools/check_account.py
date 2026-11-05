"""
3계정 계정 수준 점검 (읽기 전용): 팔로워·게시물 수, 최근 7일 계정 도달/조회, 게시물 종류.
토큰은 .env 에서 환경변수로만 읽고 출력하지 않는다.
"""
import os
import sys
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import ig_common  # noqa: E402

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
load_dotenv(os.path.join(INSTA_DIR, ".env"))
GRAPH_BASE = "https://graph.instagram.com/v25.0"
KEYS = {"SEONGGIHU2": "a @seonggihu2", "GIMSARANG581": "b @gimsarang581", "KISSVERY968": "c @kissvery968"}


def get(path, token, **params):
    """항상 dict 를 돌려준다. 실패하면 {"error": {"message": 읽을 수 있는 이유}}"""
    params["access_token"] = token
    return ig_common.graph_get(requests, f"{GRAPH_BASE}/{path}", params)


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
