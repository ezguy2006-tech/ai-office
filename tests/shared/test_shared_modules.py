"""shared/common.py · ig_common.py · gh_common.py · win_tasks.py"""
import io
import json
import socket
import subprocess
import sys
import urllib.error
from email.message import Message
from types import SimpleNamespace

import pytest

import common
import gh_common
import ig_common
import win_tasks

TOKEN = "IGQWRtestSECRETtoken1234567890"


# ---------- common ----------

def test_scrub_hides_url_tokens_and_env_secrets(monkeypatch):
    monkeypatch.setenv("IG_TOKEN_A", TOKEN)
    monkeypatch.setenv("GH_TOKEN", "ghp_secretvalue123456")
    monkeypatch.setenv("MY_GITHUB_TOKEN", "github_pat_abcdefghijk")
    monkeypatch.setenv("IG_TOKEN_SHORT", "abc")  # 8자 미만은 흔한 글자를 지울 수 있어 대상 아님
    text = f"url=/me?access_token={TOKEN}&x=1 token=zzz ghp_secretvalue123456 github_pat_abcdefghijk abc"
    out = common.scrub(text)
    assert TOKEN not in out and "ghp_secretvalue123456" not in out and "github_pat_abcdefghijk" not in out
    assert "access_token=***&x=1" in out and "token=***" in out
    assert out.endswith(" abc")


def test_read_json_returns_default_for_missing_or_broken(tmp_path):
    f = tmp_path / "a.json"
    assert common.read_json(f, {"d": 1}) == {"d": 1}
    f.write_text('{"깨짐', encoding="utf-8")
    assert common.read_json(f, []) == []
    f.write_text('{"ok": 1}', encoding="utf-8")
    assert common.read_json(f, None) == {"ok": 1}
    assert common.read_json(tmp_path, "폴더") == "폴더"  # 폴더를 읽으려 해도 멈추지 않음


def test_write_text_atomic_replaces_and_cleans_up(tmp_path):
    f = tmp_path / "a.json"
    common.write_text_atomic(f, "1")
    common.write_text_atomic(f, "2")
    assert f.read_text(encoding="utf-8") == "2"
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]
    target = tmp_path / "dir.json"
    target.mkdir()
    with pytest.raises(OSError):
        common.write_text_atomic(target, "x")  # 폴더 위에는 덮어쓸 수 없다
    assert target.is_dir() and [p.name for p in tmp_path.iterdir() if ".tmp-" in p.name] == []


def test_setup_stdout_tolerates_streams_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, "stdout", io.StringIO())  # reconfigure 가 없다
    common.setup_stdout()  # 예전에는 AttributeError


# ---------- ig_common ----------

class FakeResp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code, self._body, self._text = status, body, text

    def json(self):
        if self._text is not None or self._body is None:
            return json.loads(self._text or "")
        return self._body


class FakeRequests:
    class Timeout(Exception):
        pass

    class RequestException(Exception):
        pass

    def __init__(self, result):
        self.result = result

    def get(self, url, params=None, timeout=None):
        self.timeout = timeout
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


def test_explain_codes():
    assert "토큰 만료·무효 (코드 190)" in ig_common.explain({"code": 190})
    assert "토큰 만료·무효" in ig_common.explain({"type": "OAuthException", "code": 463})
    for code in (4, 17, 32, 613):
        assert f"레이트 리밋, 코드 {code}" in ig_common.explain({"code": code})
    assert "코드 429" in ig_common.explain({}, 429)
    assert ig_common.explain({"message": "그냥 오류", "code": 100}) == "그냥 오류 (코드 100)"
    assert ig_common.explain({}) == "알 수 없는 오류"


@pytest.mark.parametrize("result,expect", [
    (FakeRequests.Timeout("x"), "시간 초과 (20초 안에 응답 없음)"),
    (FakeRequests.RequestException(f"url?access_token={TOKEN}"), "네트워크 오류 — RequestException"),
    (FakeResp(200, text=""), "빈 응답 또는 JSON 아님 (HTTP 200)"),
    (FakeResp(429, text=""), "레이트 리밋"),
    (FakeResp(200, ["목록"]), "빈 응답 또는 JSON 아님"),
    (FakeResp(400, {"error": {"code": 190, "message": "expired"}}), "토큰 만료·무효"),
    (FakeResp(502, {"data": []}), "HTTP 502"),
])
def test_graph_request_errors_are_readable_and_tokenless(result, expect):
    req = FakeRequests(result)
    with pytest.raises(ig_common.GraphError) as e:
        ig_common.graph_request(req, "https://g/x", {"access_token": TOKEN})
    assert expect in str(e.value) and TOKEN not in str(e.value)
    assert ig_common.graph_get(req, "https://g/x", {})["error"]["message"] == str(e.value)


def test_graph_request_ok_and_timeout_value():
    req = FakeRequests(FakeResp(200, {"a": 1}))
    assert ig_common.graph_request(req, "u", {}) == {"a": 1} and req.timeout == 20


def test_insight_values_keeps_none_not_zero():
    got = ig_common.insight_values({"data": [{"name": "views", "values": []}, {"name": "reach", "total_value": {"value": 7}},
                                             {"name": "likes", "values": [{"value": 0}]}]})
    assert got == {"views": None, "reach": 7, "likes": 0}
    assert ig_common.insight_values({}) == {}


# ---------- gh_common ----------

def http_error(code, remaining=None):
    h = Message()
    if remaining is not None:
        h["X-RateLimit-Remaining"] = remaining
    return urllib.error.HTTPError("https://api.github.com/x", code, "err", h, io.BytesIO(b""))


def test_github_error_messages(monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghp_secretvalue123456")
    assert "레이트 리밋" in gh_common.github_error(http_error(403, "0"))
    assert "레이트 리밋" in gh_common.github_error(http_error(429))
    assert "접근 거부" in gh_common.github_error(http_error(403, "5"))
    assert "찾지 못했습니다" in gh_common.github_error(http_error(404))
    assert gh_common.github_error(http_error(500)) == "GitHub API 오류 (HTTP 500)"
    assert "시간 초과" in gh_common.github_error(urllib.error.URLError(socket.timeout("t")))
    assert "시간 초과" in gh_common.github_error(TimeoutError())
    msg = gh_common.github_error(urllib.error.URLError("refused token=ghp_secretvalue123456"))
    assert "ghp_secretvalue123456" not in msg and "네트워크 오류" in msg
    assert "JSON" in gh_common.github_error(json.JSONDecodeError("x", "", 0))
    assert gh_common.github_error(ValueError("boom ghp_secretvalue123456")).startswith("ValueError: boom ***")


def test_short_reason_and_rate_limit_detection():
    assert gh_common.is_rate_limit(RuntimeError("API rate limit exceeded"))
    assert not gh_common.is_rate_limit(RuntimeError("other"))
    assert gh_common.short_reason(http_error(403, "0")) == "GitHub API 요청 한도 초과(레이트 리밋)"
    assert gh_common.short_reason(http_error(500)) == "HTTP 500"
    assert gh_common.short_reason(TimeoutError()) == "시간 초과"
    assert len(gh_common.short_reason(RuntimeError("가" * 200))) == 60


# ---------- win_tasks ----------

def run_with(monkeypatch, stdout=b"", rc=0, stderr=b"", exc=None):
    def run(*a, **k):
        if exc:
            raise exc
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=rc)
    monkeypatch.setattr(win_tasks.subprocess, "run", run)


KO = ('"작업 이름","예약된 작업 상태","마지막 실행 시간","마지막 결과","다음 실행 시간"\n'
      '"\\InstaAuto_A_1830","준비","2026-11-02 18:30","0","2026-11-03 18:30"\n'
      '"\\InstaAuto_A_1830","준비","중복","1","x"\n'
      '"\\Other","준비","","0",""\n')
EN = ('"TaskName","Scheduled Task State","Last Run Time","Last Result","Next Run Time"\n'
      '"\\InstaAuto_B","Ready","11/2","267011","11/3"\n')


def test_read_tasks_parses_korean_and_english_headers_and_dedupes(monkeypatch):
    run_with(monkeypatch, KO.encode("cp949"))
    got = win_tasks.read_tasks(lambda n: n.startswith("InstaAuto"))
    assert got == [{"name": "InstaAuto_A_1830", "state": "준비", "last_run": "2026-11-02 18:30",
                    "last_result": "0", "next_run": "2026-11-03 18:30"}]
    run_with(monkeypatch, EN.encode("cp949"))
    assert win_tasks.read_tasks(lambda n: True)[0]["last_result"] == "267011"
    run_with(monkeypatch, KO.encode("cp949"))
    assert win_tasks.read_tasks(lambda n: False) == []


@pytest.mark.parametrize("kwargs,expect", [
    ({"rc": 1, "stderr": "액세스가 거부되었습니다.".encode("cp949")}, "schtasks 종료 코드 1 — 액세스가 거부되었습니다."),
    ({"stdout": b"   "}, "schtasks 종료 코드 0"),
    ({"exc": subprocess.TimeoutExpired("schtasks", 60)}, "60초 안에 끝나지 않았습니다"),
    ({"exc": FileNotFoundError("schtasks")}, "schtasks"),
])
def test_read_tasks_failures_raise_readable_error(monkeypatch, kwargs, expect):
    run_with(monkeypatch, **kwargs)
    with pytest.raises(win_tasks.TasksError, match=expect):
        win_tasks.read_tasks(lambda n: True)
