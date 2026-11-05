"""분석·점검 도구 테스트 공통: 도구와 shared/ 를 임시 폴더로 복사해 불러온다 (저장소의 data/ 와 결재/ 를 건드리지 않게)."""
import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests" / "yt_tool"))
from fake_yt import FakeYouTube  # noqa: E402

SHARED_MODULES = ("yt_common", "common", "ig_common", "gh_common", "win_tasks")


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
def load_tool(tmp_path, monkeypatch):
    """load_tool('복희 운세', 'compare.py') → (모듈, 직원 폴더 경로)"""
    def load(workspace, filename):
        ws = tmp_path / "repo" / "workspaces" / workspace
        (ws / "tools").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "workspaces" / workspace / "tools" / filename, ws / "tools" / filename)
        if not (tmp_path / "repo" / "shared").exists():
            shutil.copytree(REPO / "shared", tmp_path / "repo" / "shared", ignore=shutil.ignore_patterns("__pycache__"))
        monkeypatch.setattr(sys, "path", list(sys.path))
        for m in SHARED_MODULES:
            sys.modules.pop(m, None)
        spec = importlib.util.spec_from_file_location(f"tool_{abs(hash(workspace + filename))}", ws / "tools" / filename)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, ws
    return load
