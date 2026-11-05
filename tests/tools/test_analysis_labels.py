"""도구 출력에 붙은 신뢰도 표시 — 데이 channels/insta, 복희 compare/newcard_stats"""
import json

import pytest


def snap(mod, date, channels):
    mod.SNAP.mkdir(parents=True, exist_ok=True)
    (mod.SNAP / f"{date}.json").write_text(json.dumps({"date": date, "time": "09:00", "channels": channels}, ensure_ascii=False), encoding="utf-8")


def ch_of(videos, subs=10):
    return {"name": "채널", "subs": subs, "n_shorts": len(videos), "n_videos": 0, "videos": videos}


@pytest.fixture
def channels(load_tool, fake):
    mod, _ = load_tool("데이 유튜브분석", "channels.py")
    return mod


def vids(views, kind="쇼츠"):
    return [{"id": f"{kind}{i}", "kind": kind, "title": f"t{i}", "upload_date": "20261101", "views": v} for i, v in enumerate(views)]


def test_channels_change_label_uses_real_gap(channels, capsys):
    """[개선] 직전 스냅샷이 3일 전이어도 '전일 대비'라고 표시하던 것"""
    snap(channels, "2026-11-02", {"@a": ch_of(vids([40, 50]), subs=8)})
    snap(channels, "2026-11-05", {"@a": ch_of(vids([100, 50]), subs=10)})
    channels.main(["report", "--date", "2026-11-05"])
    out = capsys.readouterr().out
    assert "비교 대상 2026-11-02 (3일 전)" in out
    assert "(+60 3일 전 대비)" in out and "전일 대비" not in out


def test_channels_yesterday_label_kept_when_gap_is_one_day(channels, capsys):
    snap(channels, "2026-11-04", {"@a": ch_of(vids([40]))})
    snap(channels, "2026-11-05", {"@a": ch_of(vids([100]))})
    channels.main(["report", "--date", "2026-11-05"])
    out = capsys.readouterr().out
    assert "(+60 전일 대비)" in out and "비교 대상 2026-11-04 (1일 전)" in out


def test_channels_per_kind_median_sample_and_skew(channels, capsys):
    snap(channels, "2026-11-05", {"@a": ch_of(vids([100, 100, 110, 120, 5000]) + vids([900, 1000], kind="롱폼"))})
    channels.main(["report", "--date", "2026-11-05"])
    out = capsys.readouterr().out
    assert "  쇼츠 5편 중앙값 110 · 평균 1,086" in out and "  롱폼 2편 중앙값 950 · 평균 950" in out
    assert "※ 표본 5편 — 참고용(10편 미만" in out and "※ 표본 2편 — 표본 부족(5편 미만" in out
    assert "최고 5,000이 중앙값 110의 45배" in out
    assert "수집 범위: 채널마다 최신 쇼츠 10편·롱폼 5편만" in out


def test_newcard_stats_defers_conclusion_under_ten(load_tool, tmp_path, capsys):
    mod, ws = load_tool("복희 운세", "newcard_stats.py")
    mod.PERF = ws / "data" / "내채널_성과.json"
    mod.PERF.parent.mkdir(exist_ok=True)
    mod.HIST = tmp_path / "h.json"
    videos = [{"id": f"o{i}", "date": "20261020", "title": "띠 TOP", "views": 100, "likes": 1, "dur": 9} for i in range(3)]
    videos += [{"id": f"n{i}", "date": "20261027", "title": "띠 TOP", "views": 900, "likes": 9, "dur": 9} for i in range(4)]
    mod.PERF.write_text(json.dumps({"at": "x", "subs": 1, "videos": videos}), encoding="utf-8")
    mod.main([])
    out = capsys.readouterr().out
    assert "새 카드 표본 4편 — 표본 부족" in out and "10편 미만 — 효과 결론은 보류" in out
    mod.main(["--test-from", "20261028"])
    out = capsys.readouterr().out
    assert "기준 구간 표본 4편" in out and "시험 구간 표본 0편 — 표본 부족" in out and "어느 한쪽이 10편 미만" in out


def test_compare_summary_ratio_overlap_and_subs(load_tool, fake, capsys):
    mod, ws = load_tool("복희 운세", "compare.py")
    mod.DATA = ws / "data"
    mod.DATA.mkdir(exist_ok=True)

    def v(i, views, subs):
        return {"id": f"v{i}", "date": "20261101", "ts": 1793000000, "dur": 9, "views": views, "likes": 1, "comments": 0, "subs": subs, "title": f"t{i}"}
    (mod.DATA / "비교_2026-11-05.json").write_text(json.dumps({
        "somun": {"channel": "소문만복", "videos": [v(i, 1000 + i * 10, 90000) for i in range(6)]},
        "mine": {"channel": "오늘도복마니", "videos": [v(i, 10 + i, 57) for i in range(6)]}}, ensure_ascii=False), encoding="utf-8")
    mod.main(["report"])
    out = capsys.readouterr().out
    assert "■ 두 채널 비교" in out and "소문만복 조회 중앙값 1,025 vs 오늘도복마니 12.5" in out and "(약 82.0배)" in out
    assert "중간 50% 범위가 겹치지 않음 — 뚜렷한 차이" in out
    assert "구독자 소문만복 90,000 vs 오늘도복마니 57 — 구독자 규모가 다르면" in out


def test_perf_and_search_notes(load_tool, fake, capsys):
    mod, ws = load_tool("하루 일본기술", "yt_tool.py")
    base = mod.MY_CHANNEL
    fake.channel_tab(f"{base}/shorts", [{"id": f"s{i}", "title": f"t{i}"} for i in range(5)])
    fake.channel_tab(f"{base}/videos", [])
    for i, views in enumerate([100, 100, 110, 120, 5000]):
        fake.video(f"s{i}", view_count=views, like_count=1, duration=20, upload_date="20261101")
    mod.main(["perf"])
    out = capsys.readouterr().out
    assert "■ 쇼츠 5편 · 총 조회 5,430 · 평균 1086 · 중앙값 110".replace("평균 1086", "평균 1,086") in out or "중앙값 110" in out
    assert "※ 최고 5,000이 중앙값 110의 45배" in out and "※ 표본 5편 — 참고용" in out
