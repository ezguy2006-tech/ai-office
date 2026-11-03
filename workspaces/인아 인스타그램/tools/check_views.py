"""
3계정 최근 게시물 조회수(조회·도달) 점검.
insta-cardnews/.env의 토큰을 그대로 사용 (토큰 값은 출력하지 않음).
"""
import os
import sys

import requests
from dotenv import load_dotenv

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"
load_dotenv(os.path.join(INSTA_DIR, ".env"))

GRAPH_BASE = "https://graph.instagram.com/v25.0"

# auto_post_log.txt에서 확인된 각 계정의 최근 게시 media_id (성공한 것만)
RECENT_MEDIA = {
    "SEONGGIHU2": ["18086872565316574", "18130107343853507", "18199858795352500", "17866152135686714", "18428009794147270"],
    "GIMSARANG581": ["18092655977207448", "17953823781267363", "18032245100687074", "18082414427717516", "18132817327779142"],
    "KISSVERY968": ["17910693441578532", "18123597745927755", "18361215595221558", "18108663644299850", "18074015351760793"],
}

NAME = {"SEONGGIHU2": "a @seonggihu2", "GIMSARANG581": "b @gimsarang581", "KISSVERY968": "c @kissvery968"}


def get_token(key: str) -> str:
    token = os.environ.get(f"IG_TOKEN_{key}")
    if not token:
        raise SystemExit(f"IG_TOKEN_{key} 없음")
    return token


def fetch_media(media_id: str, token: str) -> dict:
    resp = requests.get(
        f"{GRAPH_BASE}/{media_id}",
        params={
            "fields": "caption,media_type,permalink,timestamp,like_count,comments_count",
            "access_token": token,
        },
        timeout=20,
    )
    return resp.json()


def fetch_insights(media_id: str, token: str) -> dict:
    resp = requests.get(
        f"{GRAPH_BASE}/{media_id}/insights",
        params={"metric": "views,reach,likes,comments,saved,shares,total_interactions", "access_token": token},
        timeout=20,
    )
    return resp.json()


def main():
    for key, media_ids in RECENT_MEDIA.items():
        token = get_token(key)
        print(f"\n■ {key} {NAME[key]}")
        for mid in media_ids:
            info = fetch_media(mid, token)
            if "error" in info:
                print(f"  - {mid}: 조회 실패 — {info['error'].get('message')}")
                continue
            ts = info.get("timestamp", "")
            like = info.get("like_count", "?")
            comment = info.get("comments_count", "?")
            print(f"  - {mid} ({ts}) 좋아요 {like} / 댓글 {comment}")

            ins = fetch_insights(mid, token)
            if "error" in ins:
                print(f"    조회수(insights) 실패 — {ins['error'].get('message')}")
                continue
            values = {d["name"]: d["values"][0]["value"] for d in ins.get("data", [])}
            print(f"    {values}")


if __name__ == "__main__":
    main()
