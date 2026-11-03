import pytest
import requests

from conftest import INA, FakeResponse, assert_no_token, graph_error, leaky_connection_error, load, ok


@pytest.fixture
def mod():
    return load(INA / "check_account.py")


def test_no_tokens_prints_clear_message(mod, graph, capsys):
    mod.main()
    out = capsys.readouterr().out
    assert out.count("토큰 없음 (환경변수 IG_TOKEN_") == 3
    assert graph.calls == []


def test_normal_account(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2")
    graph.route("/me/insights", ok({"data": [{"total_value": {"value": 321}}]}))
    graph.route("/me/media", ok({"data": [{"id": "1", "media_type": "CAROUSEL_ALBUM", "media_product_type": "FEED",
                                           "timestamp": "2026-11-01", "caption": "안녕 #a #b"}]}))
    graph.route("/me", ok({"username": "seonggihu2", "followers_count": 10}))
    mod.main()
    out = capsys.readouterr().out
    assert "계정: {'username': 'seonggihu2', 'followers_count': 10}" in out
    assert "최근 7일 reach: 321" in out and "최근 7일 views: 321" in out
    assert "- 1 CAROUSEL_ALBUM/FEED 2026-11-01 해시태그 2개" in out


def test_expired_token_explained_and_hidden(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2")
    graph.route("graph.instagram.com", graph_error(190, "Error validating access token: Session has expired"))
    mod.main()
    out = capsys.readouterr().out
    assert "계정: 토큰 만료·무효 (코드 190)" in out
    assert "최근 게시물: 조회 실패 — 토큰 만료·무효" in out  # 예전에는 게시물 오류를 조용히 넘겼다
    assert_no_token(out)


def test_connection_error_does_not_leak_token(mod, graph, tokens, capsys):
    """[버그] requests 연결 오류 메시지에 access_token 이 든 URL 이 그대로 찍혔다"""
    tokens("SEONGGIHU2")
    graph.route("graph.instagram.com", leaky_connection_error())
    mod.main()
    out = capsys.readouterr().out
    assert "네트워크 오류 — ConnectionError" in out
    assert_no_token(out)


def test_timeout_and_rate_limit(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2")
    graph.route("/me/insights", graph_error(4, "Application request limit reached", type_="OAuthException"))
    graph.route("/me/media", FakeResponse(429, text=""))
    graph.route("/me", requests.Timeout("read timed out"))
    mod.main()
    out = capsys.readouterr().out
    assert "계정: 시간 초과 (20초 안에 응답 없음)" in out
    assert "최근 7일 reach: 조회 실패 — 요청 한도 초과(레이트 리밋, 코드 4)" in out
    assert "최근 게시물: 조회 실패 — 요청 한도 초과(레이트 리밋, 코드 429)" in out


def test_empty_insights_not_crash_or_none(mod, graph, tokens, capsys):
    """[버그] insights 의 data 가 빈 배열이면 IndexError, 값이 없으면 'None' 을 숫자처럼 찍었다"""
    tokens("SEONGGIHU2")
    graph.route("/me/insights", ok({"data": []}))
    graph.route("/me/media", FakeResponse(200, text=""))
    graph.route("/me", ok({"username": "x"}))
    mod.main()
    out = capsys.readouterr().out
    assert "최근 7일 reach: 값 없음 (API 응답에 수치가 없음)" in out
    assert "None" not in out
    assert "최근 게시물: 조회 실패 — 빈 응답 또는 JSON 아님 (HTTP 200)" in out
