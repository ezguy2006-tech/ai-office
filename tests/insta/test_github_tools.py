"""github_queue.py · sim_github_pick.py — github_topics 와 urllib 을 가짜로"""
import io
import json
import re
import socket
import sys
import types
import urllib.error
import urllib.request
from email.message import Message

import pytest

from conftest import INA, load

GH_TOKEN = "ghp_testSECRETgithubtoken123456"


def http_error(code, remaining=None):
    h = Message()
    if remaining is not None:
        h["X-RateLimit-Remaining"] = remaining
    return urllib.error.HTTPError("https://api.github.com/x", code, "err", h, io.BytesIO(b""))


@pytest.fixture
def gt(monkeypatch):
    m = types.ModuleType("github_topics")
    m.items = [{"id": 3, "status": "후보", "repo": "own/repo", "facts": {"stars": 10, "license": "MIT"},
                "safety": {"code_checked": False, "tried": False}, "cover_title": "표지"},
               {"id": 4, "status": "후보", "repo": "own/nolicense", "facts": {"stars": 1, "license": None},
                "safety": {}, "cover_title": "표지2"}]
    m.saved = []
    m.load = lambda: m.items
    m.save = lambda items: m.saved.append(json.loads(json.dumps(items)))
    m.UA = {"User-Agent": "test", "Authorization": f"token {GH_TOKEN}"}
    m.repo_facts = lambda repo: {"repo": repo, "stars": 10, "license": "MIT"}
    m.readme = lambda repo: "# README\n내용"
    m.trending = lambda: []
    m.ADD_PER_RUN, m.AUTO_MIN_STARS = 3, 1000
    m.BLOCK_WORDS = re.compile(r"exploit|malware", re.I)
    m.AI_WORDS = re.compile(r"\bai\b|llm|agent", re.I)
    monkeypatch.setitem(sys.modules, "github_topics", m)
    monkeypatch.setenv("GITHUB_TOKEN", GH_TOKEN)
    return m


@pytest.fixture
def queue():
    return load(INA / "github_queue.py")


def contents(monkeypatch, result):
    def urlopen(req, timeout=None):
        if isinstance(result, BaseException):
            raise result
        return io.BytesIO(json.dumps(result).encode() if not isinstance(result, bytes) else result)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)


# ---------- github_queue.py ----------

def test_queue_list(queue, gt, capsys):
    queue.main(["list"])
    out = capsys.readouterr().out
    assert "#3 [후보] own/repo · ★10 · MIT · 코드확인 False · 써봄 False · 표지" in out


def test_queue_list_empty(queue, gt, capsys):
    gt.items = []
    queue.main(["list"])
    assert capsys.readouterr().out == "대기열이 비어 있습니다\n"


def test_queue_check_ok(queue, gt, monkeypatch, capsys):
    contents(monkeypatch, [{"name": "src", "type": "dir"}, {"name": "README.md", "type": "file"}])
    queue.main(["check", "3"])
    out = capsys.readouterr().out
    assert "최상위 파일: src/, README.md" in out and "README 앞부분:\n# README" in out


def test_queue_check_rate_limit_and_missing_readme(queue, gt, monkeypatch, capsys):
    """[버그] contents 요청이 403(레이트 리밋)이면 traceback, readme 가 None 이면 TypeError 로 멈췄다"""
    contents(monkeypatch, http_error(403, remaining="0"))
    gt.readme = lambda repo: None
    with pytest.raises(SystemExit) as e:
        queue.main(["check", "3"])
    out = capsys.readouterr().out
    assert "최상위 파일 조회 실패: GitHub API 요청 한도 초과(레이트 리밋, HTTP 403)" in out
    assert "(README 없음 또는 빈 파일)" in out
    assert "승인 판단 보류" in str(e.value.code)


def test_queue_check_facts_404_timeout_and_bad_json(queue, gt, monkeypatch, capsys):
    def facts(repo):
        raise http_error(404)
    gt.repo_facts = facts
    gt.readme = lambda repo: (_ for _ in ()).throw(urllib.error.URLError(socket.timeout("timed out")))
    contents(monkeypatch, {"message": "This repository is empty."})
    with pytest.raises(SystemExit):
        queue.main(["check", "3"])
    out = capsys.readouterr().out
    assert "저장소 사실(API) 조회 실패: 저장소 또는 파일을 찾지 못했습니다 (HTTP 404)" in out
    assert "최상위 파일 조회 실패: GitHub 응답 이상 — This repository is empty." in out
    assert "README 조회 실패: 시간 초과" in out


def test_queue_errors_never_print_github_token(queue, gt, monkeypatch, capsys):
    contents(monkeypatch, urllib.error.URLError(f"proxy refused token={GH_TOKEN}"))
    with pytest.raises(SystemExit) as e:
        queue.main(["check", "3"])
    out = capsys.readouterr().out
    assert GH_TOKEN not in out and GH_TOKEN not in str(e.value.code)
    assert "네트워크 오류" in out


def test_queue_approve_rules(queue, gt, capsys):
    with pytest.raises(SystemExit, match="--code-checked 없이"):
        queue.main(["approve", "3", "--tried", "no", "--note", "n"])
    with pytest.raises(SystemExit, match="라이선스가 없어"):
        queue.main(["approve", "4", "--code-checked", "--tried", "no", "--note", "n"])
    with pytest.raises(SystemExit, match="#99 없음"):
        queue.main(["exclude", "99", "--note", "x"])
    queue.main(["approve", "3", "--code-checked", "--tried", "yes", "--note", "확인"])
    assert gt.saved[-1][0]["status"] == "승인" and gt.saved[-1][0]["safety"]["tried"] is True
    assert "#3 own/repo 승인" in capsys.readouterr().out


def test_queue_missing_github_topics(queue, monkeypatch):
    monkeypatch.setitem(sys.modules, "github_topics", None)  # import 실패
    with pytest.raises(SystemExit, match="github_topics.py 를 불러오지 못했습니다"):
        queue.main(["list"])


# ---------- sim_github_pick.py ----------

@pytest.fixture
def sim():
    return load(INA / "sim_github_pick.py")


def test_sim_filters(sim, gt, capsys):
    gt.items = [{"repo": "Known/One"}]
    gt.trending = lambda: [{"repo": "known/one"}, {"repo": "a/llm-tool", "desc": "LLM agent"},
                           {"repo": "b/nolic"}, {"repo": "c/hack", "desc": "ai exploit kit"}, {"repo": "d/cooking"}]
    gt.repo_facts = lambda r: {"license": None} if r == "b/nolic" else {"license": "MIT", "stars": 5000, "description": ""}
    assert sim.main() == 0
    out = capsys.readouterr().out
    assert "known/one: 이미 큐에 있음" in out
    assert "OK a/llm-tool stars=5000 MIT 자동승인" in out
    assert "b/nolic: 라이선스 없음/보관됨 -> 탈락" in out
    assert "c/hack: 보안·공격 필터 탈락 (단어 'exploit')" in out
    assert "d/cooking: AI 관련 아님 -> 탈락" in out
    assert out.endswith("통과한 후보 수: 1\n")


def test_sim_trending_failure_and_empty(sim, gt, capsys):
    gt.trending = lambda: (_ for _ in ()).throw(urllib.error.URLError(socket.timeout("timed out")))
    assert sim.main() == 1
    assert capsys.readouterr().out == "트렌딩 목록을 가져오지 못했습니다: 시간 초과\n"
    gt.trending = lambda: []
    assert sim.main() == 0
    assert "트렌딩 목록이 비었습니다" in capsys.readouterr().out


def test_sim_rate_limit_stops_instead_of_rejecting_all(sim, gt, capsys):
    """[버그] 레이트 리밋에 걸리면 남은 후보가 전부 'API 오류'로 찍히고 '통과 0' 이 확정처럼 나왔다"""
    gt.trending = lambda: [{"repo": f"x/r{i}"} for i in range(5)]

    def facts(repo):
        raise http_error(403, remaining="0")
    gt.repo_facts = facts
    assert sim.main() == 1
    out = capsys.readouterr().out
    assert out.count("레이트 리밋") == 2 and "x/r1" not in out
    assert "이 숫자는 확정이 아님" in out


def test_sim_readme_error_and_token_hidden(sim, gt, capsys):
    gt.trending = lambda: [{"repo": "a/agent"}, {"repo": "b/agent"}]
    gt.repo_facts = lambda r: (_ for _ in ()).throw(RuntimeError(f"bad token={GH_TOKEN}")) if r == "b/agent" else {"license": "MIT"}
    gt.readme = lambda r: (_ for _ in ()).throw(http_error(500))
    sim.main()
    out = capsys.readouterr().out
    assert "a/agent: README 조회 실패 HTTP 500" in out
    assert "b/agent: API 오류 bad token=***" in out
    assert GH_TOKEN not in out
