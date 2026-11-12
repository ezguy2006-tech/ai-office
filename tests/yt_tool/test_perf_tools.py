"""성과 분석 계열 (하루 일본기술·유키 노후머니·복희 운세): perf / search / check / transcript"""
import json

import pytest

from conftest import PERF_TOOLS
from fake_yt import days_ago


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_perf_table_and_json(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.channel_tab(f"{t.my}/shorts", [{"id": "s1", "title": "쇼츠 A"}, {"id": "s2", "title": "쇼츠 B"}, {"id": "s3", "title": "실패"}])
    fake.channel_tab(f"{t.my}/videos", [{"id": "l1", "title": "롱폼"}])
    fake.video("s1", view_count=100, like_count=5, duration=25, upload_date="20261101", channel_follower_count=17)
    fake.video("s2", view_count=300, like_count=0, duration=30, upload_date="20261102")
    fake.pages["https://www.youtube.com/watch?v=s3"] = RuntimeError("비공개")
    fake.video("l1", view_count=0, like_count=0, duration=1300, upload_date="20261020")
    t.main(["perf"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"구독자 17 · 저장 {t.PERF}"
    assert out[2] == "■ 쇼츠 2편 · 총 조회 400 · 평균 200 · 중앙값 200"
    assert out[3] == "      300 · 좋아요   0 (0.0%) · 30초 · 20261102 · 쇼츠 B · https://youtu.be/s2"
    assert out[4] == "      100 · 좋아요   5 (5.0%) · 25초 · 20261101 · 쇼츠 A · https://youtu.be/s1"
    assert out[5] == "  ※ 표본 2편 — 표본 부족(5편 미만, 결론을 내리지 말고 추세만 참고)"  # 표본이 적으면 경고가 붙는다
    assert out[7] == "■ 롱폼 1편 · 총 조회 0 · 평균 0 · 중앙값 0"
    saved = json.loads(t.PERF.read_text(encoding="utf-8"))
    assert saved["subs"] == 17 and [v["id"] for v in saved["videos"]] == ["s1", "s2", "l1"]
    # perf 상세 조회에는 언어 옵션이 없어야 한다 (좋아요·구독자 수가 비는 문제)
    assert all("extractor_args" not in o for u, o in fake.calls if "watch?v=" in u)


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_perf_channel_unreachable(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.pages[f"{t.my}/shorts"] = RuntimeError("x")
    fake.pages[f"{t.my}/videos"] = RuntimeError("x")
    t.main(["perf"])
    assert capsys.readouterr().out == f"구독자 None · 저장 {t.PERF}\n\n"


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_perf_video_without_title(name, load_tool, fake, capsys):
    """[버그 수정] 목록에 제목이 비어 있는 영상이 있으면 r['title'][:60] 에서 TypeError 로 멈췄다"""
    t = load_tool(name)
    fake.channel_tab(f"{t.my}/shorts", [{"id": "s1"}])
    fake.channel_tab(f"{t.my}/videos", [])
    fake.video("s1", view_count=10)
    t.main(["perf"])
    assert " ·  · https://youtu.be/s1" in capsys.readouterr().out


def seed(fake):
    for vid, ch, views, ago, dur in [("a1", "A", 50000, 0, 40), ("b1", "B", 7000, 0, 100), ("c1", "C", 120, 1, 30),
                                     ("long", "A", 999999, 0, 5000), ("old", "A", 888888, 4000, 30)]:
        fake.video(vid, title=f"제목 {vid}", channel=f"채널{ch}", channel_url=f"https://www.youtube.com/@{ch}",
                   view_count=views, upload_date=days_ago(ago), duration=dur)
    fake.search("組子", ["a1", "b1", "c1", "long", "old"])
    fake.channel_tab("https://www.youtube.com/@A/shorts", [{"view_count": 1000}])
    fake.channel_tab("https://www.youtube.com/@A/videos", [])
    for ch in "BC":  # 채널 중앙값을 모르는 영상이 둘 → 배수 0 으로 같아진다
        fake.channel_tab(f"https://www.youtube.com/@{ch}/shorts", [])
        fake.channel_tab(f"https://www.youtube.com/@{ch}/videos", [])


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_search_sorted_by_views_with_tied_ratio(name, load_tool, fake, capsys):
    """[버그 수정] 배수가 같은 영상이 둘 이상이면 sorted() 가 dict 끼리 비교하다 TypeError 로 멈췄다"""
    t = load_tool(name)
    seed(fake)
    t.main(["search", "組子"])
    out = capsys.readouterr().out
    assert out.startswith(f"검색어: 組子 · 최근 {365 * 3}일 · 900초 이하 · 3개 (조회수 순)\n\n")
    assert out.index("제목 a1") < out.index("제목 b1") < out.index("제목 c1")
    assert "[50.0x] 제목 a1" in out and "[?x] 제목 b1" in out
    assert "제목 long" not in out and "제목 old" not in out  # 길이·기간 필터
    assert not any("sp=" in u for u, _ in fake.calls)  # 이 계열은 '이번 주' 필터 없음


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_search_max_dur_and_limit(name, load_tool, fake, capsys):
    t = load_tool(name)
    seed(fake)
    t.main(["search", "組子", "--max-dur", "6000", "--limit", "1"])
    out = capsys.readouterr().out
    assert "6000초 이하 · 1개" in out and "제목 a1" in out  # 검색 순서상 첫 영상


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_search_empty(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.search("없음", [])
    t.main(["search", "없음"])
    assert capsys.readouterr().out == f"검색어: 없음 · 최근 {365 * 3}일 · 900초 이하 · 0개 (조회수 순)\n\n"


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_check_without_perf_file(name, load_tool, capsys):
    t = load_tool(name)
    t.main(["check", "組子"])
    assert capsys.readouterr().out == ("※ data/내채널_성과.json 이 없어 먼저 perf 를 실행하면 내 채널 제목까지 검사합니다.\n"
                                       "겹침 없음 → 신규\n")


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_check_my_titles_local_and_meta(name, load_tool, capsys):
    t = load_tool(name)
    t.PERF.write_text(json.dumps({"videos": [{"title": "組子 職人の技"}, {"title": "Kumiko"}]}, ensure_ascii=False), encoding="utf-8")
    final = t.PROJECT / "05-final"
    final.mkdir()
    (final / "組子 完成.mp4").write_text("")
    (final / "組子 메모.txt").write_text("")  # mp4 만 센다
    meta = t.PROJECT / "meta.json"
    meta.write_text(json.dumps({"item1_組子": {"title": "組子"}}, ensure_ascii=False), encoding="utf-8")
    t.LOCAL_DIRS = [final]
    t.META_FILES = [meta, t.PROJECT / "깨진.json"]
    t.main(["check", "組子 KUMIKO"])
    out = capsys.readouterr().out.splitlines()
    assert sorted(out) == sorted([
        "[1/2] (메타 meta.json) item1_組子: {\"title\": \"組子\"}",
        "[1/2] (내 채널) Kumiko",  # 대소문자 무시
        "[1/2] (완성본) 組子 完成",
        "[1/2] (내 채널) 組子 職人の技",
    ])
    assert out == sorted(out, reverse=True)  # 점수가 같으면 글자 역순 (기존 정렬 그대로)


def test_check_yuki_reads_episode_packages(load_tool, capsys):
    t = load_tool("유키 노후머니")
    (t.PROJECT / "EP01_upload.md").write_text("# 年金 手取り\n本文", encoding="utf-8")
    t.main(["check", "年金"])
    assert capsys.readouterr().out.splitlines()[-1] == "[1/1] (에피소드 EP01_upload) # 年金 手取り 本文"


def test_check_bokhee_reads_publish_history(load_tool, capsys):
    t = load_tool("복희 운세")
    t.HISTORY.write_text(json.dumps([{"date": "2026-10-30", "slot": "morning", "title": "말띠 운세 TOP12"}], ensure_ascii=False), encoding="utf-8")
    t.main(["check", "말띠"])
    assert capsys.readouterr().out.splitlines()[-1] == "[1/1] (발행기록 2026-10-30 morning) 말띠 운세 TOP12"


def test_transcript_bokhee_korean_first(load_tool, fake, capsys):
    """복희는 한국어 채널이라 한국어 자막을 먼저 찾는다 (예전에는 일본어 자동번역 자막이 먼저 잡혔다)"""
    t = load_tool("복희 운세")
    fake.video("cap", title="말띠 운세", view_count=10,
               subtitles={"ja": [{"ext": "json3", "url": "cap-ja"}], "ko": [{"ext": "json3", "url": "cap-ko"}]})
    fake.captions = {"cap-ja": {"events": [{"tStartMs": 0, "segs": [{"utf8": "うま"}]}]},
                     "cap-ko": {"events": [{"tStartMs": 0, "segs": [{"utf8": "말띠"}]}]}}
    t.main(["transcript", "https://www.youtube.com/watch?v=cap"])
    assert capsys.readouterr().out.splitlines()[-2:] == ["[자막 언어: ko]", "[   0.0s] 말띠"]


@pytest.mark.parametrize("name", ["하루 일본기술", "유키 노후머니"])
def test_transcript_japanese_first_then_fallback(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.video("cap", title="組子", view_count=1234, description="説明",
               subtitles={"ja": [{"ext": "json3", "url": "cap-ja"}], "en": [{"ext": "json3", "url": "cap-en"}]})
    fake.captions = {"cap-ja": RuntimeError("HTTP Error 429"), "cap-en": {"events": [{"tStartMs": 0, "segs": [{"utf8": "hi"}]}]}}
    t.main(["transcript", "https://www.youtube.com/watch?v=cap"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "組子 · 채널 · 30초 · 조회 1,234"
    assert "자막 받기 실패 (ja): HTTP Error 429" in out
    assert out[-2:] == ["[자막 언어: en]", "[   0.0s] hi"]


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_transcript_errors(name, load_tool, fake, capsys):
    t = load_tool(name)
    fake.pages["https://www.youtube.com/watch?v=gone"] = RuntimeError("삭제됨")
    t.main(["transcript", "https://www.youtube.com/watch?v=gone"])
    assert capsys.readouterr().out == "영상 정보를 가져오지 못했습니다: 삭제됨\n"
    fake.video("nocap")
    t.main(["transcript", "https://www.youtube.com/watch?v=nocap"])
    assert capsys.readouterr().out.endswith("자막 없음 → 설명·영상 제목·관련 자료로만 확인 (대본에 [확인필요] 표시)\n")


@pytest.mark.parametrize("name", PERF_TOOLS)
def test_help_lists_commands_and_options(name, load_tool, capsys):
    t = load_tool(name)
    with pytest.raises(SystemExit):
        t.main(["search", "--help"])
    out = capsys.readouterr().out
    assert "usage:" in out and "--max-dur MAX_DUR" in out and "--days DAYS" in out
