"""세나 승진인스타/tools/make_reel.py — ffmpeg·제미나이·타입캐스트는 부르지 않는다 (결재 확인·검사·오류 안내만)"""
import json
import subprocess
import wave

import pytest


@pytest.fixture
def reel_env(load_tool):
    mod, ws = load_tool("세나 승진인스타", "make_reel.py")
    d = ws / "reels" / "2026-11-05_테스트"
    d.mkdir(parents=True)
    return mod, ws, d


def write_reel(d, cuts=None, **extra):
    p = d / "reel.json"
    p.write_text(json.dumps({"title": "t", "cuts": cuts if cuts is not None else [{"narration": "안녕", "caption": "자막"}], **extra}, ensure_ascii=False), encoding="utf-8")
    return p


def approve(ws, reel, decision="승인", **extra):
    (ws / "결재").mkdir(exist_ok=True)
    rec = {"decision": decision, "by": "한결", "fix": "", "files": [{"path": reel.relative_to(ws).as_posix(), "mtime": reel.stat().st_mtime * 1000}], **extra}
    (ws / "결재" / "20261105_100000_승인.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")


def test_missing_reel_json(reel_env):
    mod, _, d = reel_env
    with pytest.raises(SystemExit, match="reel.json 이 없습니다"):
        mod.main([str(d / "없음.json")])


def test_not_approved_stops_with_exit_1(reel_env, capsys):
    mod, _, d = reel_env
    reel = write_reel(d)
    with pytest.raises(SystemExit) as e:
        mod.main([str(reel)])
    assert e.value.code == 1
    out = capsys.readouterr().out
    assert "팀장 결재 기록이 없습니다" in out and "영상 제작을 멈춥니다" in out


def test_approval_records_broken_or_odd_are_skipped_not_trusted(reel_env):
    """[버그] 결재 기록이 깨진 JSON 이면 JSONDecodeError 로 멈췄다 (승인으로 인정해서도 안 된다)"""
    mod, ws, d = reel_env
    reel = write_reel(d)
    (ws / "결재").mkdir()
    (ws / "결재" / "20261105_9_깨짐.json").write_text("{깨짐", encoding="utf-8")
    (ws / "결재" / "20261105_8_배열.json").write_text("[1,2]", encoding="utf-8")
    (ws / "결재" / "20261105_7_파일없음.json").write_text(json.dumps({"decision": "승인", "files": None}), encoding="utf-8")
    ok, why = mod.approved(reel)
    assert not ok and "결재 기록이 없습니다" in why


def test_approval_rules(reel_env):
    mod, ws, d = reel_env
    reel = write_reel(d)
    approve(ws, reel)
    ok, why = mod.approved(reel)
    assert ok and "한결 팀장 승인" in why
    approve(ws, reel, decision="반려", fix="훅 약함")
    # 같은 이름 파일을 덮어쓴 것이므로 가장 최근 기록은 반려
    ok, why = mod.approved(reel)
    assert not ok and "반려" in why and "훅 약함" in why
    approve(ws, reel)  # 승인으로 되돌린 뒤 reel.json 을 고치면 다시 결재가 필요
    reel.write_text(reel.read_text(encoding="utf-8") + " ", encoding="utf-8")
    import os
    os.utime(reel, (reel.stat().st_atime, reel.stat().st_mtime + 60))
    ok, why = mod.approved(reel)
    assert not ok and "다시 결재를 받아야 합니다" in why


@pytest.mark.parametrize("cuts,msg", [
    (None, "cuts"), ([], "cuts"), ("컷", "cuts"),
    ([{"narration": "나레이션만"}], "컷 1 에 narration"), ([{"narration": " ", "caption": "c"}], "컷 1"),
    (["문자열"], "컷 1"), ([{"narration": "ok", "caption": "c"}, {"caption": "c"}], "컷 2"),
])
def test_reel_json_shape_is_checked_before_work(reel_env, cuts, msg):
    """[버그] cuts 가 없거나 narration·caption 이 빠지면 사진·음성을 만든 뒤 중간에 KeyError 로 멈췄다"""
    mod, ws, d = reel_env
    p = d / "reel.json"
    p.write_text(json.dumps({"title": "t", **({} if cuts is None else {"cuts": cuts})}, ensure_ascii=False), encoding="utf-8")
    approve(ws, p)
    with pytest.raises(SystemExit, match=msg):
        mod.main([str(p)])


def test_load_reel_unreadable(reel_env):
    mod, _, d = reel_env
    (d / "reel.json").write_text("{깨짐", encoding="utf-8")
    with pytest.raises(SystemExit, match="reel.json 을 읽지 못했습니다"):
        mod.load_reel(d / "reel.json")


def test_duration_errors_are_readable(reel_env, tmp_path, monkeypatch):
    """[버그] ffmpeg 가 없거나 길이를 못 읽으면 AttributeError('NoneType'…)"""
    mod, _, _ = reel_env
    wav = tmp_path / "a.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 16000)
    assert mod.duration(wav) == 2.0
    mp4 = tmp_path / "a.mp4"
    mp4.write_bytes(b"")

    def no_ffmpeg(*a, **k):
        raise FileNotFoundError("ffmpeg")
    monkeypatch.setattr(mod.subprocess, "run", no_ffmpeg)
    with pytest.raises(RuntimeError, match="ffmpeg 를 찾지 못했습니다"):
        mod.duration(mp4)
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Invalid data"))
    with pytest.raises(RuntimeError, match="파일 길이를 읽지 못했습니다"):
        mod.duration(mp4)
    monkeypatch.setattr(mod.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "  Duration: 00:01:02.50, start"))
    assert mod.duration(mp4) == 62.5


def test_run_without_executable(reel_env, monkeypatch):
    mod, _, _ = reel_env

    def boom(*a, **k):
        raise FileNotFoundError("x")
    monkeypatch.setattr(mod.subprocess, "run", boom)
    with pytest.raises(RuntimeError, match="실행 파일을 찾지 못했습니다: ffmpeg"):
        mod.run(["ffmpeg", "-version"])


def test_make_video_reports_missing_inputs_before_ffmpeg(reel_env, tmp_path):
    mod, _, d = reel_env
    reel = {"cuts": [{"narration": "a", "caption": "b"}, {"narration": "c", "caption": "d"}]}
    mod.FONT_SRC = tmp_path / "없는글꼴.otf"
    with pytest.raises(RuntimeError, match="글꼴 파일이 없습니다"):
        mod.make_video(reel, d, tmp_path / "work")
    mod.FONT_SRC = mod.FONT_BLACK_SRC = tmp_path / "f.otf"
    mod.FONT_SRC.write_bytes(b"x")
    (d / "images").mkdir()
    (d / "images" / "cut1.jpg").write_bytes(b"x")
    with pytest.raises(RuntimeError) as e:
        mod.make_video(reel, d, tmp_path / "work")
    msg = str(e.value)
    assert "사진·나레이션을 먼저 만드세요" in msg and "cut1.wav" in msg and "cut2.jpg" in msg and "cut1.jpg" not in msg


def test_runtime_errors_become_clean_exit_message(reel_env, monkeypatch):
    mod, ws, d = reel_env
    reel = write_reel(d)
    approve(ws, reel)
    monkeypatch.setattr(mod, "make_images", lambda *a: (_ for _ in ()).throw(RuntimeError("사진 생성 실패")))
    with pytest.raises(SystemExit, match="중단: 사진 생성 실패"):
        mod.main([str(reel), "--only", "images"])
