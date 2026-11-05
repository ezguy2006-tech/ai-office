"""복희 운세/tools/newcard_stats.py"""
import json

import pytest


@pytest.fixture
def stats(load_tool, tmp_path):
    mod, ws = load_tool("복희 운세", "newcard_stats.py")
    mod.PERF = ws / "data" / "내채널_성과.json"
    mod.PERF.parent.mkdir(exist_ok=True)
    mod.HIST = tmp_path / "history.json"
    return mod


def perf(mod, videos, **extra):
    mod.PERF.write_text(json.dumps({"at": "2026-11-03 09:00", "subs": 57, "videos": videos, **extra}, ensure_ascii=False), encoding="utf-8")


def v(date, title, views=100, likes=5, dur=9, id_=None):
    return {"id": id_ or title, "date": date, "title": title, "views": views, "likes": likes, "dur": dur}


def test_missing_or_broken_perf_file_is_explained(stats):
    with pytest.raises(SystemExit, match="yt_tool.py perf"):
        stats.main([])
    stats.PERF.write_text("{깨짐", encoding="utf-8")
    with pytest.raises(SystemExit, match="읽을 수 없습니다"):
        stats.main([])
    perf(stats, [])
    with pytest.raises(SystemExit, match="영상이 없습니다"):
        stats.main([])  # 예전에는 평균 계산에서 ZeroDivisionError


def test_only_old_videos_prints_zero_groups_instead_of_crashing(stats, capsys):
    """[버그] 새 카드 영상이 아직 없으면 st.median([]) 의 StatisticsError"""
    perf(stats, [v("20261020", "띠별 운세 TOP12", views=300, dur=9), v("20261021", "출생연도 운세", views=500, dur=9)])
    stats.main([])
    out = capsys.readouterr().out
    assert "새 카드: 0편 (해당하는 영상 없음)" in out and "옛 32초: 0편" in out
    assert "새 카드 최고 제외 중앙값: 영상이 2편 미만이라 계산하지 않음 []" in out
    assert "zodiac 새: 0편" in out and "zodiac 옛9초: 1편 중앙값 300" in out
    assert "옛 카드 기간: 비교할 옛 영상이 부족해" in out


def test_none_fields_are_filled_not_crashing(stats, capsys):
    """[버그] 날짜·길이·조회·제목이 None 인 영상이 있으면 비교(<)·in 연산에서 TypeError"""
    perf(stats, [{"id": "x", "date": None, "title": None, "views": None, "likes": None, "dur": None}, "이상한항목",
                 v("20261027", "띠별 운세 TOP12", views=900), v("20261028", "한자 이름 풀이", views=1100)])
    stats.main([])
    out = capsys.readouterr().out
    assert "쇼츠 3 총조회 2000" in out and "새 카드: 2편 중앙값 1000.0 범위 900~1100" in out
    assert "새 카드 최고 제외 중앙값 900 [900, 1100]" in out


def test_slots_and_test_from_mode(stats, capsys):
    stats.HIST.write_text(json.dumps([{"title": "띠별 운세 TOP12", "slot": "morning"}, "이상한항목", {"slot": "evening"}]), encoding="utf-8")
    perf(stats, [v("20261027", "띠별 운세 TOP12", views=900), v("20261110", "띠별 운세 TOP12 새", views=1500)])
    stats.main([])
    assert "morning 1 중앙값 900" in capsys.readouterr().out
    stats.main(["--test-from", "20261109"])
    out = capsys.readouterr().out
    assert "기준 구간 20261026~20261109 전날: 1편 / 시험 구간 20261109~: 1편" in out
    assert "zodiac 시험: 1편 중앙값 1500 [1500]" in out
