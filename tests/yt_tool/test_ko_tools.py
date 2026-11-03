"""소재 조사 계열 (정민 정치·소라 핫이슈): mine / search / check / radar"""
import json

import pytest

from conftest import KO_TOOLS
from fake_yt import days_ago, radar_html


def seed_search(fake, query="국감"):
    for vid, ch, views, ago, dur in [("a1", "A", 50000, 0, 40), ("a2", "A", 3000, 1, 2000), ("b1", "B", 7000, 0, 100),
                                     ("old", "A", 9_999_999, 30, 30)]:
        fake.video(vid, title=f"제목 {vid}", channel=f"채널{ch}", channel_url=f"https://www.youtube.com/@{ch}",
                   view_count=views, upload_date=days_ago(ago), duration=dur)
    fake.pages["https://www.youtube.com/watch?v=bad"] = RuntimeError("비공개")
    fake.search(query, ["a1", "bad", "a2", "b1", "old"], this_week=True)
    fake.channel_tab("https://www.youtube.com/@A/shorts", [{"view_count": v} for v in (500, 1000, 1500)])
    fake.channel_tab("https://www.youtube.com/@A/videos", [])
    fake.channel_tab("https://www.youtube.com/@B/shorts", [])
    fake.channel_tab("https://www.youtube.com/@B/videos", [])


@pytest.mark.parametrize("name", KO_TOOLS)
def test_mine_saves_all_titles(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.channel_tab(f"{t.my}/shorts", [{"title": "쇼츠1"}, {"title": "쇼츠2"}])
    fake.channel_tab(f"{t.my}/videos", [{"title": "롱폼1"}])
    t.main(["mine"])
    assert t.MINE.read_text(encoding="utf-8") == "쇼츠1\n쇼츠2\n롱폼1"
    assert capsys.readouterr().out == f"내 채널 업로드 3편 → {t.MINE}\n"


def test_mine_error_handling_differs_by_folder(load_tool, fake, capsys):
    """정민은 탭 오류를 그대로 내고(기존 동작), 소라는 그 탭만 건너뛴다"""
    jm = load_tool("정민 정치")
    fake.pages[f"{jm.my}/shorts"] = RuntimeError("차단")
    with pytest.raises(RuntimeError):
        jm.main(["mine"])
    sora = load_tool("소라 핫이슈")
    fake.pages[f"{sora.my}/shorts"] = RuntimeError("차단")
    fake.channel_tab(f"{sora.my}/videos", [])
    sora.main(["mine"])
    assert "내 채널 업로드 0편" in capsys.readouterr().out


@pytest.mark.parametrize("name", KO_TOOLS)
def test_search_sorts_by_channel_ratio_and_filters_old(name, load_tool, fake, capsys):
    t = load_tool(name)
    seed_search(fake)
    t.main(["search", "국감"])
    out = capsys.readouterr().out
    assert out.startswith("검색어: 국감 · 최근 2일 · 3개 (채널 평균 대비 배수 순)\n\n")
    assert out.index("제목 a1") < out.index("제목 a2") < out.index("제목 b1")  # 50x > 3x > ?x
    assert "[50.0x] 제목 a1" in out and "[?x] 제목 b1" in out and "제목 old" not in out
    assert "(채널 중앙값 1,000)" in out and "(채널 중앙값 ?)" in out
    # 30분 넘는 영상 표시는 정민만
    assert ("원본 생중계/풀영상" in out) == (name == "정민 정치")
    assert json.loads(t.CACHE.read_text(encoding="utf-8")) == {"https://www.youtube.com/@A": 1000, "https://www.youtube.com/@B": None}
    assert any("sp=EgIIAw%253D%253D" in u for u, _ in fake.calls)  # '이번 주' 필터 유지


@pytest.mark.parametrize("name", KO_TOOLS)
def test_search_empty_result(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.search("없음", [], this_week=True)
    t.main(["search", "없음", "--days", "5"])
    assert capsys.readouterr().out == "검색어: 없음 · 최근 5일 · 0개 (채널 평균 대비 배수 순)\n\n"


@pytest.mark.parametrize("name", KO_TOOLS)
def test_check_finds_overlap_in_my_titles_and_local_files(name, load_tool, capsys):
    t = load_tool(name)
    t.MINE.write_text("주진우 국감 질의\n다른 제목", encoding="utf-8")
    local = t.PROJECT / "올리기전"
    local.mkdir()
    (local / "주진우 영장 기각.mp4").write_text("")
    (local / "무시.png").write_text("")
    t.LOCAL_DIRS = [local, t.PROJECT / "없는폴더"]
    t.main(["check", "주진우 영장 a"])  # 1글자 단어는 빼고 센다
    out = capsys.readouterr().out
    assert out.splitlines() == ["[2/2] (로컬) 주진우 영장 기각", "[1/2] 주진우 국감 질의"]


@pytest.mark.parametrize("name", KO_TOOLS)
def test_check_no_overlap_fetches_mine_first(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.channel_tab(f"{t.my}/shorts", [{"title": "전혀 다른 영상"}])
    fake.channel_tab(f"{t.my}/videos", [])
    t.main(["check", "새로운 소재"])
    out = capsys.readouterr().out
    assert out.endswith("겹침 없음 → 신규\n") and "내 채널 업로드 1편" in out


RADAR = [
    {"id": "r1abcdefghi", "t": "주진우 국감 발언", "g": "뉴스·정치·사건", "k": "쇼츠", "f": "직캠", "c": "채널1", "sub": 500,
     "v": 90000, "pv": 1000, "d": days_ago(0, "%Y-%m-%d"), "s": 40},
    {"id": "r2abcdefghi", "t": "아이돌 무대", "g": "연예·예능·아이돌", "k": "쇼츠", "f": "팬캠", "c": "채널2", "sub": 200000,
     "v": 400000, "pv": 10000, "d": days_ago(1, "%Y-%m-%d"), "s": 20},
    {"id": "r3abcdefghi", "t": "축구 골", "g": "스포츠", "k": "롱폼", "c": "채널3", "sub": None, "v": 5000,
     "d": days_ago(0, "%Y-%m-%d"), "s": 600},
    {"id": "r4abcdefghi", "t": "옛날 뉴스", "g": "뉴스·정치·사건", "k": "쇼츠", "sub": 10, "v": 10,
     "d": days_ago(10, "%Y-%m-%d"), "s": 10},
]


def test_radar_jeongmin_default_genre_and_keyword(load_tool, radar, capsys):
    t = load_tool("정민 정치")
    radar(radar_html(RADAR))
    t.main(["radar", "--keyword", "주진우"])
    out = capsys.readouterr().out
    assert "장르 뉴스·정치·사건 · all · 1개 중 상위 30 (구독자 대비 배수 순)" in out
    assert "[90.0x] 주진우 국감 발언" in out  # 구독자 500 → 최소 1000 으로 나눔
    assert "옛날 뉴스" not in out and "아이돌" not in out


def test_radar_jeongmin_sort_views_all_genres(load_tool, radar, capsys):
    t = load_tool("정민 정치")
    radar(radar_html(RADAR))
    t.main(["radar", "--genre", "all", "--sort", "views", "--days", "3"])
    out = capsys.readouterr().out
    assert out.index("아이돌 무대") < out.index("주진우 국감 발언") < out.index("축구 골")
    assert "(조회수 순)" in out


@pytest.mark.parametrize("name", KO_TOOLS)
def test_radar_down_prints_guidance(name, load_tool, radar, capsys):
    t = load_tool(name)
    radar(ConnectionRefusedError(111, "Connection refused"))
    t.main(["radar"])
    out = capsys.readouterr().out
    assert out.startswith("쇼츠레이더(http://127.0.0.1:8792/youtube)에 연결하지 못했습니다:")
    assert ("search 로 대신 찾으세요" in out) == (name == "정민 정치")


@pytest.mark.parametrize("name", KO_TOOLS)
def test_radar_no_matching_videos(name, load_tool, radar, capsys):
    t = load_tool(name)
    radar(radar_html([]))
    t.main(["radar"])
    out = capsys.readouterr().out
    assert "0개 중 상위 30" in out and "watch?v=" not in out
