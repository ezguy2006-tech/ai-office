"""run_post.py (실제 게시 안 함 — 가짜 auto_post.py 만 실행) · status.py"""
import subprocess
from types import SimpleNamespace

import pytest

from conftest import INA, TOKEN, load


@pytest.fixture
def run_post(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    m = load(INA / "run_post.py")
    m.INSTA_DIR = str(tmp_path / "없는 폴더")  # 혹시 기본값으로 불려도 진짜 폴더로 가지 않게
    return m


@pytest.fixture
def fake_insta(tmp_path):
    d = tmp_path / "insta"
    d.mkdir()
    return d


@pytest.mark.parametrize("argv", [[], ["d"], ["a", "b"]])
def test_run_post_bad_arguments(run_post, fake_insta, argv):
    """[버그] 인자가 없으면 IndexError, 잘못된 계정 글자도 그대로 auto_post 에 넘겼다"""
    with pytest.raises(SystemExit, match="사용법: python -X utf8 tools/run_post.py <a\\|b\\|c>"):
        run_post.main(argv, insta_dir=str(fake_insta))


def test_run_post_missing_auto_post(run_post, fake_insta):
    with pytest.raises(SystemExit, match="auto_post.py 를 찾지 못했습니다"):
        run_post.main(["a"], insta_dir=str(fake_insta))


def test_run_post_runs_given_script_with_account(run_post, fake_insta):
    (fake_insta / "auto_post.py").write_text(
        "import os, sys\nopen('ran.txt', 'w').write(sys.argv[1] + '|' + os.getcwd())\n", encoding="utf-8")
    run_post.main(["b"], insta_dir=str(fake_insta))
    assert (fake_insta / "ran.txt").read_text() == f"b|{fake_insta}"


def test_run_post_traceback_hides_token(run_post, fake_insta, monkeypatch, capsys):
    monkeypatch.setenv("IG_TOKEN_SEONGGIHU2", TOKEN)
    (fake_insta / "auto_post.py").write_text(
        "import os\nraise RuntimeError('upload failed url=https://g/?access_token=' + os.environ['IG_TOKEN_SEONGGIHU2'])\n",
        encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        run_post.main(["a"], insta_dir=str(fake_insta))
    assert e.value.code == 1
    err = capsys.readouterr().err
    assert "RuntimeError: upload failed url=https://g/?access_token=***" in err and TOKEN not in err


def test_run_post_sys_exit_message_scrubbed(run_post, fake_insta, monkeypatch):
    monkeypatch.setenv("IG_TOKEN_KISSVERY968", TOKEN)
    (fake_insta / "auto_post.py").write_text(f"import sys\nsys.exit('토큰 {TOKEN} 거부됨')\n", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        run_post.main(["c"], insta_dir=str(fake_insta))
    assert e.value.code == "토큰 *** 거부됨"


# ---------- status.py ----------

@pytest.fixture
def status(tmp_path, monkeypatch):
    m = load(INA / "status.py")
    m.PROJECT = tmp_path
    m.LOG = tmp_path / "auto_post_log.txt"
    return m


def schtasks(monkeypatch, status, stdout=b"", rc=0, stderr=b"", exc=None):
    def run(*a, **k):
        if exc:
            raise exc
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=rc)
    monkeypatch.setattr(status.win_tasks.subprocess, "run", run)


def test_status_tasks_and_runs(status, monkeypatch, tmp_path, capsys):
    csv_text = ('"작업 이름","예약된 작업 상태","마지막 실행 시간","마지막 결과","다음 실행 시간"\n'
                '"\\InstaAuto_A_1830","준비","2026-11-02 18:30","0","2026-11-03 18:30"\n'
                '"\\Other","준비","","0",""\n')
    schtasks(monkeypatch, status, csv_text.encode("cp949"))
    status.LOG.write_text(
        "[auto_post] a: topic id=12 '첫 주제'\n게시 완료 media_id=999\n"
        f"[auto_post] b: topic id=3 \"둘\"\nRuntimeError: upload failed https://graph/?access_token={TOKEN}&x=1\n",
        encoding="utf-8")
    (tmp_path / "topics_a.json").write_text('[{"used": true}, {"used": false}]', encoding="utf-8")
    status.main([])
    out = capsys.readouterr().out
    assert "InstaAuto_A_1830 | 준비 | 마지막 2026-11-02 18:30 → 성공 | 다음 2026-11-03 18:30" in out
    assert "Other" not in out
    assert "주제 12 '첫 주제' → ✅ 게시 media_id=999" in out
    assert "access_token=***" in out and TOKEN not in out  # [버그] 로그의 토큰을 그대로 보여 줬다
    assert "a @seonggihu2 (깃허브 무료 AI 스킬): 미사용 1 / 전체 2" in out
    assert "b: 읽기 실패" in out


def test_status_schtasks_failures_are_explicit(status, monkeypatch, capsys):
    """[버그] schtasks 가 실패(종료 코드≠0, 빈 출력)해도 빈 목록만 보여 줘서 '예약 작업 없음'과 구별이 안 됐다"""
    schtasks(monkeypatch, status, b"", rc=1, stderr="액세스가 거부되었습니다.".encode("cp949"))
    status.tasks()
    assert capsys.readouterr().out == "예약 작업을 읽지 못했습니다: schtasks 종료 코드 1 — 액세스가 거부되었습니다.\n\n"
    schtasks(monkeypatch, status, exc=subprocess.TimeoutExpired("schtasks", 60))
    status.tasks()
    assert "60초 안에 끝나지 않았습니다" in capsys.readouterr().out
    schtasks(monkeypatch, status, exc=FileNotFoundError("schtasks"))
    status.tasks()
    assert "예약 작업을 읽지 못했습니다: schtasks" in capsys.readouterr().out


def test_status_no_insta_tasks_and_no_log(status, monkeypatch, capsys):
    schtasks(monkeypatch, status, '"작업 이름","마지막 결과"\n"\\Other","0"\n'.encode("cp949"))
    status.main(["--runs", "2"])
    out = capsys.readouterr().out
    assert "InstaAuto 로 시작하는 예약 작업이 없습니다" in out
    assert "auto_post_log.txt 없음" in out
