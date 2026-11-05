"""GitHub 요청 오류를 읽을 수 있는 말로 (github_queue.py · sim_github_pick.py 가 따로 갖고 있던 것을 모았다)."""
import json
import socket
import urllib.error

from common import scrub

TIMEOUT = 20


def is_rate_limit(e):
    if isinstance(e, urllib.error.HTTPError):
        remaining = e.headers.get("X-RateLimit-Remaining") if e.headers else None
        return e.code == 429 or (e.code == 403 and remaining == "0")
    return "rate limit" in str(e).lower()


def is_timeout(e):
    reason = getattr(e, "reason", e)
    return isinstance(e, (TimeoutError, socket.timeout)) or isinstance(reason, (TimeoutError, socket.timeout))


def github_error(e):
    """긴 설명 (github_queue check 처럼 사람이 읽는 곳)"""
    if isinstance(e, urllib.error.HTTPError):
        if is_rate_limit(e):
            return f"GitHub API 요청 한도 초과(레이트 리밋, HTTP {e.code}) — 한 시간쯤 뒤에 다시 시도하세요"
        if e.code == 404:
            return "저장소 또는 파일을 찾지 못했습니다 (HTTP 404) — 이름이 바뀌었거나 삭제·비공개 전환됐을 수 있습니다"
        if e.code in (401, 403):
            return f"GitHub 접근 거부 (HTTP {e.code}) — 토큰이 만료됐거나 권한이 없습니다"
        return f"GitHub API 오류 (HTTP {e.code})"
    if is_timeout(e):
        return f"시간 초과 ({TIMEOUT}초 안에 응답 없음)"
    if isinstance(e, urllib.error.URLError):
        return f"네트워크 오류 — {scrub(getattr(e, 'reason', e))}"
    if isinstance(e, json.JSONDecodeError):
        return "GitHub 응답이 비었거나 JSON 이 아닙니다"
    return f"{type(e).__name__}: {scrub(e)[:200]}"


def short_reason(e):
    """한 줄 설명 (sim_github_pick 처럼 후보마다 한 줄씩 찍는 곳)"""
    if is_rate_limit(e):
        return "GitHub API 요청 한도 초과(레이트 리밋)"
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if is_timeout(e):
        return "시간 초과"
    return scrub(str(e))[:60]
