import pytest
import requests

from conftest import INA, TOKEN, FakeResponse, assert_no_token, graph_error, leaky_connection_error, load, ok


@pytest.fixture
def mod():
    m = load(INA / "check_views.py")
    m.RECENT_MEDIA = {"SEONGGIHU2": ["111", "222"], "GIMSARANG581": ["333"], "KISSVERY968": []}
    return m


def test_missing_token_skips_only_that_account(mod, graph, tokens, capsys):
    """[개선] 예전에는 첫 계정 토큰이 없으면 SystemExit 로 3계정 모두 멈췄다"""
    tokens("GIMSARANG581")
    graph.route("/333/insights", ok({"data": [{"name": "views", "values": [{"value": 50}]}]}))
    graph.route("/333", ok({"timestamp": "2026-11-01", "like_count": 3, "comments_count": 1}))
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert "토큰 없음 — IG_TOKEN_SEONGGIHU2 없음 (이 계정은 건너뜀)" in out
    assert "- 333 (2026-11-01) 좋아요 3 / 댓글 1" in out and "{'views': 50}" in out


def test_all_ok_exit_zero(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2", "GIMSARANG581", "KISSVERY968")
    graph.route("/insights", ok({"data": [{"name": "reach", "values": [{"value": 0}]}]}))
    graph.route("graph.instagram.com", ok({"timestamp": "t", "like_count": 0, "comments_count": 0}))
    assert mod.main() == 0
    out = capsys.readouterr().out
    assert out.count("{'reach': 0}") == 3  # 0 은 0 그대로


def test_expired_token_and_rate_limit(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2", "GIMSARANG581")
    graph.route("/111", graph_error(190, "Error validating access token"))
    graph.route("/222/insights", graph_error(17, "User request limit reached"))
    graph.route("/222", ok({"timestamp": "t"}))
    graph.route("/333", FakeResponse(429, text="Too Many Requests"))
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert "- 111: 조회 실패 — 토큰 만료·무효 (코드 190)" in out
    assert "- 222 (t) 좋아요 ? / 댓글 ?" in out
    assert "조회수(insights) 실패 — 요청 한도 초과(레이트 리밋, 코드 17)" in out
    assert "- 333: 조회 실패 — 요청 한도 초과(레이트 리밋, 코드 429)" in out


def test_network_errors_never_traceback_with_token(mod, graph, tokens, capsys):
    """[버그] 예전에는 연결 오류·시간 초과·빈 응답에서 traceback 으로 멈췄고, 그 메시지에 토큰이 찍혔다"""
    tokens("SEONGGIHU2", "GIMSARANG581")
    graph.route("/111", leaky_connection_error())
    graph.route("/222", requests.Timeout())
    graph.route("/333", FakeResponse(502, text=""))
    assert mod.main() == 1
    out = capsys.readouterr().out
    assert "- 111: 조회 실패 — 네트워크 오류 — ConnectionError" in out
    assert "- 222: 조회 실패 — 시간 초과" in out
    assert "- 333: 조회 실패 — 빈 응답 또는 JSON 아님 (HTTP 502)" in out
    assert_no_token(out)


def test_error_message_containing_token_is_scrubbed(mod, graph, tokens, capsys):
    tokens("SEONGGIHU2")
    graph.route("/111", graph_error(100, f"Invalid parameter access_token={TOKEN}", type_="GraphMethodException"))
    mod.RECENT_MEDIA = {"SEONGGIHU2": ["111"], "GIMSARANG581": [], "KISSVERY968": []}
    mod.main()
    out = capsys.readouterr().out
    assert "access_token=***" in out
    assert_no_token(out)


def test_insight_values_handles_odd_shapes(mod):
    assert mod.insight_values({"data": [{"name": "views", "values": []}, {"name": "reach", "total_value": {"value": 7}}]}) == \
        {"views": None, "reach": 7}
    assert mod.insight_values({}) == {}
