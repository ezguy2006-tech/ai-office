"""데이 유튜브분석/tools/channels.py"""
import json

import pytest


@pytest.fixture
def ch(load_tool, fake):
    mod, ws = load_tool("데이 유튜브분석", "channels.py")
    return mod, ws, fake


def snap(mod, date, channels, **extra):
    mod.SNAP.mkdir(parents=True, exist_ok=True)
    (mod.SNAP / f"{date}.json").write_text(json.dumps({"date": date, "time": "09:00", "channels": channels, **extra}, ensure_ascii=False), encoding="utf-8")


def channel(videos, subs=10):
    return {"name": "채널", "subs": subs, "n_shorts": len(videos), "n_videos": 0, "videos": videos}


def test_report_video_without_title_does_not_crash(ch, capsys):
    """[버그] 제목이 비어 있는 영상이 상위 3개에 들면 None[:50] 으로 TypeError"""
    mod, _, _ = ch
    snap(mod, "2026-11-02", {"@a": channel([
        {"id": "v1", "kind": "쇼츠", "title": None, "upload_date": "20261101", "views": 100, "likes": None, "comments": None}])})
    mod.main(["report", "--date", "2026-11-02"])
    out = capsys.readouterr().out
    assert "(제목 없음) · 조회 100 · 좋아요 ? · 댓글 ?" in out and "첫 스냅샷" in out


def test_report_compares_with_previous(ch, capsys):
    mod, _, _ = ch
    snap(mod, "2026-11-01", {"@a": channel([{"id": "v1", "kind": "쇼츠", "title": "t", "views": 40}], subs=8)})
    snap(mod, "2026-11-02", {"@a": channel([{"id": "v1", "kind": "쇼츠", "title": "t", "views": 100, "upload_date": "20261101"}], subs=10)})
    mod.main(["report", "--date", "2026-11-02"])
    out = capsys.readouterr().out
    assert "구독자 10 (+2)" in out and "(+60 전일 대비)" in out and "비교 대상 2026-11-01" in out


@pytest.mark.parametrize("bad", ["2026/11/02", "어제", "2026-13-40"])
def test_report_bad_date_is_explained(ch, capsys, bad):
    """날짜를 잘못 쓰면 '스냅샷이 없습니다'라고만 나와 원인을 알 수 없었다 — 형식을 알려 준다"""
    mod, _, _ = ch
    mod.main(["report", "--date", bad])
    assert "날짜 형식이 올바르지 않습니다" in capsys.readouterr().out


def test_report_missing_corrupt_and_corrupt_previous(ch, capsys):
    mod, _, _ = ch
    mod.main(["report", "--date", "2026-11-02"])
    assert "스냅샷이 없습니다" in capsys.readouterr().out
    mod.SNAP.mkdir(parents=True, exist_ok=True)
    (mod.SNAP / "2026-11-02.json").write_text('{"깨짐', encoding="utf-8")
    mod.main(["report", "--date", "2026-11-02"])
    assert "깨져 있습니다" in capsys.readouterr().out
    # 직전 스냅샷만 깨진 경우는 '비교 없음'으로 계속
    (mod.SNAP / "2026-11-01.json").write_text("깨짐", encoding="utf-8")
    snap(mod, "2026-11-02", {"@a": channel([])})
    mod.main(["report", "--date", "2026-11-02"])
    assert "비교 대상 없음(첫 스냅샷)" in capsys.readouterr().out


def test_snapshot_saves_and_survives_broken_cache(ch, capsys):
    mod, _, fake = ch
    mod.DATA.mkdir(parents=True, exist_ok=True)
    mod.CACHE.write_text("{쓰다 꺼짐", encoding="utf-8")  # [버그] 깨진 캐시 때문에 snapshot 이 계속 멈춤
    base = "https://www.youtube.com/@today-teojim"
    fake.channel_tab(f"{base}/shorts", [{"id": "s1", "title": "쇼츠 제목"}, {"title": "id 없음"}])
    fake.channel_tab(f"{base}/videos", [])
    fake.video("s1", view_count=500, like_count=7, channel_follower_count=33, upload_date="20261101", duration=20)
    mod.main(["snapshot"])
    out = capsys.readouterr().out
    assert "(영상 1/1개 수집)" in out
    saved = json.loads(next(mod.SNAP.glob("*.json")).read_text(encoding="utf-8"))
    ch1 = saved["channels"]["@today-teojim"]
    assert ch1["subs"] == 33 and ch1["videos"][0]["title"] == "쇼츠 제목" and ch1["videos"][0]["views"] == 500
    assert saved["channels"]["@todaybokmani"]["videos"] == []  # 못 읽은 채널은 빈 목록
    assert json.loads(mod.CACHE.read_text(encoding="utf-8"))["s1"]["duration"] == 20
    assert [p.name for p in mod.DATA.iterdir() if ".tmp-" in p.name] == []
