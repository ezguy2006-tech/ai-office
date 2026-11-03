"""
오늘 18:30 a 계정 깃허브 후보 모의 점검 (읽기 전용).
github.com/trending 과 GitHub API 만 조회하고 큐 저장·LLM 호출·게시는 하지 않는다.
"""
import os
import re
import socket
import sys
import urllib.error

INSTA_DIR = r"C:\Users\ezguy\Downloads\클로드\insta-cardnews"


def scrub(text):
    """오류 메시지에 토큰(GitHub·인스타)이 섞여 나가지 않게 가린다"""
    text = re.sub(r"(access_token=|token=)[^&\s'\"]+", r"\1***", str(text))
    for k, v in os.environ.items():
        secret = k.startswith("IG_TOKEN_") or k == "GH_TOKEN" or ("GITHUB" in k and "TOKEN" in k)
        if secret and v and len(v) >= 8:
            text = text.replace(v, "***")
    return text


def is_rate_limit(e):
    if isinstance(e, urllib.error.HTTPError):
        remaining = e.headers.get("X-RateLimit-Remaining") if e.headers else None
        return e.code == 429 or (e.code == 403 and remaining == "0")
    return "rate limit" in str(e).lower()


def reason(e):
    if is_rate_limit(e):
        return "GitHub API 요청 한도 초과(레이트 리밋)"
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    r = getattr(e, "reason", e)
    if isinstance(e, (TimeoutError, socket.timeout)) or isinstance(r, (TimeoutError, socket.timeout)):
        return "시간 초과"
    return scrub(str(e))[:60]


def load_gt():
    sys.path.insert(0, INSTA_DIR)
    try:
        import github_topics as gt
    except ImportError as e:
        sys.exit(f"insta-cardnews 의 github_topics.py 를 불러오지 못했습니다 ({INSTA_DIR}): {scrub(e)}")
    return gt


def main():
    gt = load_gt()
    known = {t["repo"].lower() for t in gt.load()}
    try:
        cands = gt.trending()
    except Exception as e:
        print(f"트렌딩 목록을 가져오지 못했습니다: {reason(e)}")
        return 1
    print("트렌딩 저장소 수:", len(cands))
    if not cands:
        print("※ 트렌딩 목록이 비었습니다 — github.com/trending 페이지 구조가 바뀌었거나 응답이 비었을 수 있습니다")
    accepted = 0
    for c in cands:
        if accepted >= gt.ADD_PER_RUN:
            break
        repo = c["repo"]
        if repo.lower() in known:
            print(f"  - {repo}: 이미 큐에 있음, 건너뜀")
            continue
        try:
            f = gt.repo_facts(repo)
        except Exception as e:
            if is_rate_limit(e):
                # 한도에 걸리면 남은 후보도 전부 실패하므로 '탈락'처럼 보이지 않게 여기서 멈춘다
                print(f"  - {repo}: {reason(e)} — 남은 후보는 확인하지 못하고 중단합니다")
                print("통과한 후보 수:", accepted, "(레이트 리밋으로 중단 — 이 숫자는 확정이 아님)")
                return 1
            print(f"  - {repo}: API 오류 {reason(e)}")
            continue
        if not f.get("license") or f.get("archived"):
            print(f"  - {repo}: 라이선스 없음/보관됨 -> 탈락")
            continue
        try:
            text = gt.readme(repo) or ""
        except Exception as e:
            print(f"  - {repo}: README 조회 실패 {reason(e)} — 보안 필터를 확인할 수 없어 건너뜀")
            continue
        hay = f"{repo} {f.get('description', '')} {c.get('desc', '')} {text[:3000]}"
        b = gt.BLOCK_WORDS.search(hay)
        if b:
            print(f"  - {repo}: 보안·공격 필터 탈락 (단어 '{b.group(0)}')")
            continue
        if not gt.AI_WORDS.search(f"{repo} {f.get('description', '')} {c.get('desc', '')}"):
            print(f"  - {repo}: AI 관련 아님 -> 탈락")
            continue
        accepted += 1
        auto = (f.get("stars") or 0) >= gt.AUTO_MIN_STARS
        print(f"  OK {repo} stars={f.get('stars')} {f.get('license')} {'자동승인' if auto else '후보'} | {(f.get('description') or '')[:110]}")
    print("통과한 후보 수:", accepted)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
