"""인스타 도구 테스트 공통.
- requests.get 을 가짜로 바꿔 끼우고, 진짜 네트워크(requests·urllib)는 테스트 중 아예 막는다.
- .env 를 읽지 않게 dotenv.load_dotenv 를 막고, IG_TOKEN_* 환경변수를 비운 뒤 테스트가 정한 값만 넣는다.
"""
import importlib.util
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

import pytest
import requests

REPO = Path(__file__).resolve().parents[2]
INA = REPO / "workspaces" / "인아 인스타그램" / "tools"
DAY = REPO / "workspaces" / "데이 유튜브분석" / "tools"
TOKEN = "IGQWRtestSECRETtoken1234567890"  # 출력에 절대 나오면 안 되는 값


class FakeResponse:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self._text = text

    def json(self):
        if self._text is not None or self._body is None:
            return json.loads(self._text or "")  # 빈 문자열 → ValueError(JSONDecodeError)
        return self._body


class FakeGraph:
    """route(경로 일부, 응답 또는 예외). 먼저 넣은 것부터 맞춰 본다. 맞는 게 없으면 404 오류 JSON."""

    def __init__(self):
        self.routes = []
        self.calls = []

    def route(self, part, resp):
        self.routes.append((part, resp))

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {}), timeout))
        for part, resp in self.routes:
            if part in url:
                if isinstance(resp, BaseException):
                    raise resp
                return resp
        return FakeResponse(404, {"error": {"message": f"no route {url}", "code": 100}})


def ok(body):
    return FakeResponse(200, body)


def graph_error(code, message, status=400, type_="OAuthException"):
    return FakeResponse(status, {"error": {"message": message, "type": type_, "code": code}})


def leaky_connection_error():
    """실제 requests 연결 오류처럼 메시지에 access_token 이 든 URL 이 들어 있는 예외"""
    return requests.ConnectionError(
        f"HTTPSConnectionPool(host='graph.instagram.com', port=443): Max retries exceeded with url: "
        f"/v25.0/me?fields=id&access_token={TOKEN} (Caused by NewConnectionError('Failed'))")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("테스트 중 실제 네트워크 호출 시도")
    monkeypatch.setattr(requests, "get", blocked)
    monkeypatch.setattr(requests.Session, "request", blocked)
    monkeypatch.setattr(urllib.request, "urlopen", blocked)
    import dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **k: False)
    for k in list(os.environ):
        if k.startswith("IG_TOKEN_"):
            monkeypatch.delenv(k)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", list(sys.argv))


@pytest.fixture
def graph(monkeypatch):
    g = FakeGraph()
    monkeypatch.setattr(requests, "get", g.get)
    return g


@pytest.fixture
def tokens(monkeypatch):
    def set_(*keys):
        for k in keys:
            monkeypatch.setenv(f"IG_TOKEN_{k}", TOKEN)
    return set_


def load(path, tmp_path=None):
    """파일을 모듈로 불러온다. tmp_path 를 주면 tmp 로 복사해서 (모듈이 자기 옆에 data/ 를 만드는 경우)"""
    if tmp_path is not None:
        dst = tmp_path / "ws" / path.parent.parent.name / "tools" / path.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, dst)
        if not (tmp_path / "shared").exists():  # 도구가 parents[3]/shared 의 공통 코드를 쓴다
            shutil.copytree(REPO / "shared", tmp_path / "shared", ignore=shutil.ignore_patterns("__pycache__"))
        path = dst
    spec = importlib.util.spec_from_file_location(f"t_{path.stem}_{abs(hash(str(path)))}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def assert_no_token(*texts):
    for t in texts:
        assert TOKEN not in str(t), "토큰 값이 출력에 노출됨"
