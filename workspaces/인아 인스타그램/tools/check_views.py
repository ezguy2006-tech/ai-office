"""
3계정 최근 게시물 조회수(조회·도달) 점검.
insta-cardnews/.env의 토큰을 그대로 사용 (토큰 값은 출력하지 않음).
"""
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "shared"))  # 저장소의 shared/ (공통 코드)
import ig_common  # noqa: E402
from ig_common import insight_values  # noqa: E402,F401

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


class TokenMissing(Exception):
    pass


def get_token(key: str) -> str:
    token = os.environ.get(f"IG_TOKEN_{key}")
    if not token:
        raise TokenMissing(f"IG_TOKEN_{key} 없음")
    return token


def graph_get(path: str, params: dict) -> dict:
    return ig_common.graph_get(requests, f"{GRAPH_BASE}/{path}", params)


def fetch_media(media_id: str, token: str) -> dict:
    return graph_get(media_id, {
        "fields": "caption,media_type,permalink,timestamp,like_count,comments_count",
        "access_token": token,
    })


def fetch_insights(media_id: str, token: str) -> dict:
    return graph_get(f"{media_id}/insights", {
        "metric": "views,reach,likes,comments,saved,shares,total_interactions", "access_token": token,
    })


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
