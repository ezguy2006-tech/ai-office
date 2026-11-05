"""데이 유튜브분석/tools/insta.py: snapshot / report"""
import json
import sys
import types

import pytest
import requests

from conftest import DAY, TOKEN, FakeResponse, assert_no_token, graph_error, leaky_connection_error, load, ok


@pytest.fixture
def day(tmp_path, monkeypatch):
    m = load(DAY / "insta.py", tmp_path)
    insta = tmp_path / "insta-cardnews"
    insta.mkdir()
    m.INSTA = insta
    monkeypatch.chdir(tmp_path)  # api() 가 INSTA 로 chdir 하므로 테스트 뒤 원래대로
    ig = types.ModuleType("ig_api")
    ig.GRAPH_BASE = "https://graph.instagram.com/v25.0"
    ig.accounts = {"seonggihu2": (TOKEN, "U1"), "gimsarang581": (TOKEN, "U2"), "kissvery968": None}

    def get_account(key):
        if ig.accounts.get(key) is None:
            raise SystemExit(f"IG_TOKEN_{key.upper()} 없음")
        return ig.accounts[key]
    ig.get_account = get_account
    monkeypatch.setitem(sys.modules, "ig_api", ig)
    m.ig = ig
    return m


def saved(day):
    files = sorted(day.DATA.glob("20*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8"))


def test_snapshot_normal_and_missing_token(day, graph, capsys):
    graph.route("/insights", ok({"data": [{"name": "reach", "values": [{"value": 12}]}, {"name": "views", "values": [{"value": 30}]}]}))
    graph.route("/media", ok({"data": [{"id": "M1", "timestamp": "2026-11-02T10:00:00", "caption": "줄\n바꿈", "like_count": 2}]}))
    graph.route("/U1", ok({"username": "seonggihu2", "followers_count": 100, "media_count": 5}))
    graph.route("/U2", ok({"username": "gimsarang581", "followers_count": 50, "media_count": 1}))
    day.main(["snapshot"])
    assert capsys.readouterr().out.startswith("저장: ")
    s = saved(day)
    a = s["accounts"]["seonggihu2"]
    assert a["followers_count"] == 100 and a["media"][0]["reach"] == 12 and a["media"][0]["insight_error"] is None
    assert a["media"][0]["caption"] == "줄 바꿈"
    assert s["accounts"]["kissvery968"]["error"] == "IG_TOKEN_KISSVERY968 없음"


def test_snapshot_never_saves_token(day, graph):
    """[버그] 연결 오류 메시지(access_token 이 든 URL)를 그대로 스냅샷 json 에 저장했다"""
    graph.route("/U1", leaky_connection_error())
    graph.route("/U2", requests.Timeout())
    day.main(["snapshot"])
    text = sorted(day.DATA.glob("20*.json"))[-1].read_text(encoding="utf-8")
    assert_no_token(text)
    s = json.loads(text)
    assert s["accounts"]["seonggihu2"]["error"] == "네트워크 오류 — ConnectionError"
    assert s["accounts"]["gimsarang581"]["error"] == "시간 초과 (20초 안에 응답 없음)"


def test_snapshot_media_error_is_account_error_not_zero(day, graph):
    """[버그] 게시물 목록 요청이 실패해도(만료·레이트 리밋) '게시물 0개'로 저장돼 report 가 합계 0 을 냈다"""
    graph.route("/U1/media", graph_error(190, "Session has expired"))
    graph.route("/U2/media", FakeResponse(429, text=""))
    graph.route("/U1", ok({"followers_count": 1}))
    graph.route("/U2", ok({"followers_count": 2}))
    day.main(["snapshot"])
    s = saved(day)
    assert s["accounts"]["seonggihu2"]["error"].startswith("토큰 만료·무효 (코드 190)")
    assert s["accounts"]["gimsarang581"]["error"].startswith("요청 한도 초과(레이트 리밋")


def test_snapshot_insight_failure_kept_per_media(day, graph):
    graph.route("/A/insights", graph_error(10, "Not enough viewers", type_="OAuthException"))
    graph.route("/B/insights", ok({"data": []}))
    graph.route("/media", ok({"data": [{"id": "A"}, {"id": "B"}]}))
    graph.route("graph.instagram.com", ok({"followers_count": 1}))
    day.main(["snapshot"])
    media = saved(day)["accounts"]["seonggihu2"]["media"]
    assert media[0]["insight_error"] == "Not enough viewers (코드 10)"
    assert media[1]["insight_error"] == "인사이트 값 없음 (빈 응답)"


def write_snap(day, date, accounts):
    (day.DATA / f"{date}.json").write_text(json.dumps({"date": date, "time": "09:00", "accounts": accounts}, ensure_ascii=False), encoding="utf-8")


def acc(**kw):
    return {"label": "라벨", "error": None, "followers_count": 10, "media_count": 1, "media": [], **kw}


def test_report_compares_with_previous(day, capsys):
    write_snap(day, "2026-11-01", {"seonggihu2": acc(followers_count=8)})
    write_snap(day, "2026-11-02", {"seonggihu2": acc(media=[{"date": "2026-11-02", "reach": 5, "views": 9, "saved": 1,
                                                                 "caption": "c", "permalink": "p", "insight_error": None}]),
                                   "gimsarang581": acc(error="토큰 만료·무효 (코드 190)")})
    day.main(["report", "--date", "2026-11-02"])
    out = capsys.readouterr().out
    assert "기준 2026-11-02 09:00 · 비교 2026-11-01" in out
    assert "팔로워 10 (+2) · 게시물 1개" in out
    assert "최근 1개 합계: 도달 5 · 조회 9" in out
    assert "❌ 읽기 실패: 토큰 만료·무효 (코드 190)" in out


def test_report_insight_failures_not_reported_as_zero_reach(day, capsys):
    """[버그] 인사이트를 하나도 못 읽었는데 '도달이 전부 0 — 피드 노출이 거의 없는 상태' 경고를 냈다"""
    media = [{"date": "d", "caption": "c", "insight_error": "요청 한도 초과(레이트 리밋, 코드 4)"}] * 2
    write_snap(day, "2026-11-02", {"seonggihu2": acc(media=media)})
    day.main(["report", "--date", "2026-11-02"])
    out = capsys.readouterr().out
    assert "⚠️ 인사이트 2/2개 읽기 실패 — 위 합계에서 빠짐" in out
    assert "도달이 전부 0" not in out
    assert "비교 없음(첫 집계)" in out


def test_report_missing_followers_does_not_crash(day, capsys):
    """[버그] 오늘 팔로워 수가 비어 있고 어제는 있으면 None - int 로 TypeError"""
    write_snap(day, "2026-11-01", {"seonggihu2": acc(followers_count=8)})
    write_snap(day, "2026-11-02", {"seonggihu2": acc(followers_count=None)})
    day.main(["report", "--date", "2026-11-02"])
    assert "팔로워 None · 게시물 1개" in capsys.readouterr().out


def test_report_no_snapshot(day, capsys):
    day.main(["report", "--date", "2026-01-01"])
    assert capsys.readouterr().out == "2026-01-01 스냅샷이 없습니다. 먼저 snapshot 을 실행하세요.\n"


def test_report_shows_gap_median_and_sample_notes(day, capsys):
    """[개선] 비교 대상이 며칠 전인지, 게시물당 도달 중앙값, 표본이 적다는 경고를 보여 준다"""
    write_snap(day, "2026-10-31", {"seonggihu2": acc(followers_count=8)})
    media = [{"date": "d", "caption": "c", "reach": r, "views": r * 2, "insight_error": None} for r in (5, 5, 6, 7, 900)]
    write_snap(day, "2026-11-03", {"seonggihu2": acc(followers_count=10, media=media)})
    day.main(["report", "--date", "2026-11-03"])
    out = capsys.readouterr().out
    assert "비교 2026-10-31 (3일 전)" in out and "팔로워 10 (+2)" in out
    assert "게시물당 도달 중앙값 6 · 조회 중앙값 12" in out
    assert "※ 표본 5개 — 참고용(10개 미만" in out and "최고 900이 중앙값 6의 150배" in out
