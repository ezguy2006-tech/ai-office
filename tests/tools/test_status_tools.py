"""도담 상따도감 · 복희 운세 status.py — 예약 작업 읽기 실패와 기록 파일 모양이 이상한 경우"""
import json
import subprocess
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest


def schtasks(monkeypatch, mod, stdout=b"", rc=0, stderr=b"", exc=None):
    def run(*a, **k):
        if exc:
            raise exc
        return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=rc)
    monkeypatch.setattr(mod.win_tasks.subprocess, "run", run)


KO = ('"작업 이름","예약된 작업 상태","마지막 실행 시간","마지막 결과","다음 실행 시간"\n'
      '"\\상따도감_장마감","준비","2026-11-04 15:40","1","2026-11-05 15:40"\n'
      '"\\AntiFortune_Daily_1115","준비","2026-11-05 11:15","0","2026-11-05 19:15"\n'
      '"\\Other","준비","","0",""\n').encode("cp949")


@pytest.fixture
def dodam(load_tool, tmp_path, monkeypatch):
    mod, ws = load_tool("도담 상따도감", "status.py")
    mod.PROJECT = tmp_path / "업무자동화"
    mod.LOGS, mod.OUT, mod.WORK = mod.PROJECT / "logs", mod.PROJECT / "stock_out", mod.PROJECT / "stock_work"
    return mod


@pytest.fixture
def bokhee(load_tool, tmp_path):
    mod, ws = load_tool("복희 운세", "status.py")
    mod.PROJECT = tmp_path / "안티운세"
    mod.PROJECT.mkdir()
    return mod


def test_dodam_tasks_formatted_as_before(dodam, monkeypatch, capsys):
    schtasks(monkeypatch, dodam, KO)
    dodam.tasks()
    out = capsys.readouterr().out
    assert out == ("■ 예약 작업 (상따도감)\n  상따도감_장마감 | 상태 준비 | 마지막 실행 2026-11-04 15:40 → 실패(오류로 종료) | 다음 2026-11-05 15:40\n\n")


def test_dodam_and_bokhee_report_why_tasks_cannot_be_read(dodam, bokhee, monkeypatch, capsys):
    """[버그] schtasks 가 실패(권한·시간 초과·빈 출력)하면 아무 표시 없이 '예약 작업 없음'처럼 보였다"""
    for mod in (dodam, bokhee):
        schtasks(monkeypatch, mod, b"", rc=1, stderr="액세스가 거부되었습니다.".encode("cp949"))
        mod.tasks()
        assert "예약 작업을 읽지 못했습니다: schtasks 종료 코드 1 — 액세스가 거부되었습니다." in capsys.readouterr().out
        schtasks(monkeypatch, mod, exc=subprocess.TimeoutExpired("schtasks", 60))
        mod.tasks()
        assert "60초 안에 끝나지 않았습니다" in capsys.readouterr().out
    schtasks(monkeypatch, dodam, '"작업 이름"\n"\\Other"\n'.encode("cp949"))
    dodam.tasks()
    assert "상따도감 예약 작업이 없습니다" in capsys.readouterr().out
    schtasks(monkeypatch, bokhee, '"작업 이름"\n"\\Other"\n'.encode("cp949"))
    bokhee.tasks()
    assert "AntiFortune 로 시작하는 예약 작업이 없습니다" in capsys.readouterr().out


def test_dodam_main_without_any_files(dodam, monkeypatch, capsys):
    schtasks(monkeypatch, dodam, KO)
    dodam.main(["--date", "2026-11-04"])
    out = capsys.readouterr().out
    assert "stock_2026-11-04.log 없음" in out and "■ 2026-11-04 산출물 (stock_out/2026-11-04)\n  없음" in out
    dodam.main(["log", "--date", "2026-11-04"])
    assert "없음" in capsys.readouterr().out


def test_bokhee_history_odd_entries_do_not_crash(bokhee, monkeypatch, capsys):
    """[버그] slot 이 없는 기록은 format(None,'<8') 로 TypeError, 항목이 글자·null 이면 AttributeError"""
    today = datetime.now().strftime("%Y-%m-%d")
    (bokhee.PROJECT / "history.json").write_text(json.dumps([
        {"date": today, "slot": None, "type": "zodiac", "title": "띠 운세"},
        {"date": today, "type": "hanja", "title": "한자"}, "이상한 항목", None, {"slot": "evening", "title": "날짜 없음"}], ensure_ascii=False), encoding="utf-8")
    bokhee.history(3)
    out = capsys.readouterr().out
    assert "최근 3일 발행 기록 (2건)" in out and f"{today} None     [zodiac] 띠 운세" in out


def test_bokhee_history_not_a_list_or_missing(bokhee, capsys):
    bokhee.history(3)
    assert "history.json 읽기 실패" in capsys.readouterr().out
    (bokhee.PROJECT / "history.json").write_text('{"a": 1}', encoding="utf-8")
    bokhee.history(3)
    assert "목록 형식이 아닙니다" in capsys.readouterr().out


def test_bokhee_duplicate_titles_and_main(bokhee, monkeypatch, capsys):
    d1 = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    d0 = datetime.now().strftime("%Y-%m-%d")
    (bokhee.PROJECT / "history.json").write_text(json.dumps([
        {"date": d1, "slot": "morning", "type": "t", "title": "같은 제목"}, {"date": d0, "slot": "evening", "type": "t", "title": "같은 제목"}]), encoding="utf-8")
    schtasks(monkeypatch, bokhee, KO)
    bokhee.main(["--days", "3"])
    out = capsys.readouterr().out
    assert f"⚠️ 같은 제목 {d1}에도 발행" in out and "AntiFortune_Daily_1115" in out and "오늘 산출물" in out
