"""yt_tool 테스트 공통: 직원 폴더의 yt_tool.py 를 임시 폴더로 복사해 불러온다 (저장소의 data/ 를 건드리지 않게)."""
import importlib.util
import shutil
import sys
import urllib.request
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
from fake_yt import FakeYouTube, fake_urlopen  # noqa: E402

KO_TOOLS = ["정민 정치", "소라 핫이슈"]
PERF_TOOLS = ["하루 일본기술", "유키 노후머니", "복희 운세"]
CHANNELS = {"정민 정치": "@yeouido_translator", "소라 핫이슈": "@today-teojim", "하루 일본기술": "@wazanokuni",
            "유키 노후머니": "@RougoMoneyClinic", "복희 운세": "@todaybokmani"}


@pytest.fixture
def fake():
    f = FakeYouTube()
    saved = sys.modules.get("yt_dlp")
    f.install()
    yield f
    if saved is None:
        sys.modules.pop("yt_dlp", None)
    else:
        sys.modules["yt_dlp"] = saved


@pytest.fixture
def radar(monkeypatch):
    """radar(html 또는 예외) 로 쇼츠레이더 응답을 정한다"""
    def set_(html_or_exc):
        monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen(html_or_exc))
    return set_


@pytest.fixture
def load_tool(tmp_path, fake, monkeypatch):
    """load_tool('정민 정치') → 모듈. PROJECT 는 tmp_path/project 로 바꿔 둔다 (윈도우 실제 폴더를 읽지 않게)."""
    def load(name):
        tools = tmp_path / "repo" / "workspaces" / name / "tools"
        tools.mkdir(parents=True)
        shutil.copy(REPO / "workspaces" / name / "tools" / "yt_tool.py", tools / "yt_tool.py")
        if not (tmp_path / "repo" / "shared").exists():
            shutil.copytree(REPO / "shared", tmp_path / "repo" / "shared", ignore=shutil.ignore_patterns("__pycache__"))
        monkeypatch.setattr(sys, "path", list(sys.path))
        sys.modules.pop("yt_common", None)
        spec = importlib.util.spec_from_file_location(f"yt_tool_{abs(hash(name))}", tools / "yt_tool.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        project = tmp_path / "project"
        project.mkdir(exist_ok=True)
        mod.PROJECT = project
        for attr in ("LOCAL_DIRS", "META_FILES"):
            if hasattr(mod, attr):
                setattr(mod, attr, [])
        if hasattr(mod, "SOURCE_LOG"):
            mod.SOURCE_LOG = project / "source_log.json"
        if hasattr(mod, "HISTORY"):
            mod.HISTORY = project / "history.json"
        mod.my = f"https://www.youtube.com/{CHANNELS[name]}"
        return mod
    return load
