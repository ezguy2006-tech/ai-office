"""인스타(Instagram Graph API) 도구 공통: 오류를 읽을 수 있는 말로 바꾸고, 요청이 실패해도 토큰이 새지 않게 한다.

check_account.py · check_views.py · insta.py 가 같은 코드를 따로 갖고 있던 것을 모았다.
"""
from common import scrub  # noqa: F401  (도구들이 ig_common.scrub 로도 쓸 수 있게)

TIMEOUT = 20


class GraphError(RuntimeError):
    """메시지는 항상 읽을 수 있는 이유이고 토큰은 들어 있지 않다."""


def explain(err, status=None):
    """Graph API 오류 dict 를 사람이 읽을 이유로"""
    code = err.get("code")
    if code == 190 or (err.get("type") == "OAuthException" and code in (102, 463, 467)):
        return f"토큰 만료·무효 (코드 {code}) — .env 의 IG_TOKEN_* 를 새로 발급받은 값으로 바꿔야 합니다"
    if code in (4, 17, 32, 613) or status == 429:
        return f"요청 한도 초과(레이트 리밋, 코드 {code or status}) — 한참 뒤에 다시 시도하세요"
    msg = scrub(err.get("message") or "알 수 없는 오류")
    return f"{msg} (코드 {code})" if code is not None else msg


def graph_request(requests, url, params):
    """성공하면 응답 dict, 실패하면 GraphError(읽을 수 있는 이유).
    requests 모듈을 넘겨 받는다 (호출하는 쪽이 늦게 불러오거나 테스트에서 바꿔 끼울 수 있게)."""
    try:
        resp = requests.get(url, params=params, timeout=TIMEOUT)
    except requests.Timeout:
        raise GraphError(f"시간 초과 ({TIMEOUT}초 안에 응답 없음)") from None
    except requests.RequestException as e:
        # 예외 원문에는 access_token 이 든 URL 이 있으므로 종류만 알린다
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


def graph_get(requests, url, params):
    """항상 dict 를 돌려준다. 실패하면 {"error": {"message": 읽을 수 있는 이유}} (예외를 던지지 않는 형태)."""
    try:
        return graph_request(requests, url, params)
    except GraphError as e:
        return {"error": {"message": str(e)}}


def insight_values(ins):
    """{"views": 12, ...}. 값이 없는 지표는 None (0 으로 바꾸지 않는다)"""
    out = {}
    for d in ins.get("data") or []:
        vals = d.get("values") or []
        v = vals[0].get("value") if vals else (d.get("total_value") or {}).get("value")
        out[d.get("name", "?")] = v
    return out
