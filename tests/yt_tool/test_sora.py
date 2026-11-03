"""소라 핫이슈 전용 명령: log / used / radar(1군·사용 표시) / transcript"""
import json

import pytest

from fake_yt import days_ago, radar_html
from test_ko_tools import RADAR


@pytest.fixture
def sora(load_tool):
    t = load_tool("소라 핫이슈")
    t.SOURCE_LOG.write_text(json.dumps([
        {"id": 7, "title": "카리나 직캠", "artist": "에스파", "source_url": "https://www.youtube.com/watch?v=r2abcdefghi",
         "my_uploaded_at": days_ago(1, "%Y-%m-%d"), "format_type": "B"},
        {"id": 3, "title": "옛 소재", "artist": "누구", "source_url": "https://x.com/a", "video_id": "zzzzzzzzzzz",
         "my_uploaded_at": "2020-01-01", "format_type": "A"},
    ], ensure_ascii=False), encoding="utf-8")
    return t


def test_log_recent_only(sora, capsys):
    sora.main(["log"])
    out = capsys.readouterr().out
    assert out.startswith("최근 7일 업로드 1편 (소스 로그 기준)\n\n")
    assert "| B | 에스파 | 카리나 직캠" in out and "옛 소재" not in out


def test_log_missing_file_is_empty(sora, capsys):
    sora.SOURCE_LOG.unlink()
    sora.main(["log"])
    assert capsys.readouterr().out == "최근 7일 업로드 0편 (소스 로그 기준)\n\n"


@pytest.mark.parametrize("url,expect", [
    ("https://youtu.be/r2abcdefghi", "이미 사용 (재사용 금지): #7"),
    ("https://www.youtube.com/shorts/zzzzzzzzzzz", "이미 사용 (재사용 금지): #3"),
    ("https://x.com/a/", "이미 사용 (재사용 금지): #3"),
    ("https://new.example/clip", "미사용 소스 → 사용 가능"),
])
def test_used(sora, capsys, url, expect):
    sora.main(["used", url])
    assert capsys.readouterr().out.startswith(expect)


def test_check_includes_source_log(sora, capsys):
    sora.MINE.write_text("", encoding="utf-8")
    sora.main(["check", "카리나"])
    assert capsys.readouterr().out == "[1/1] (소스로그) 카리나 직캠 / 에스파\n"


def test_radar_group1_marks_used_source(sora, radar, capsys):
    radar(radar_html(RADAR))
    sora.main(["radar"])
    out = capsys.readouterr().out
    assert "장르 1군 · 2개 중 상위 30 (구독자 대비 배수 순)" in out
    assert "아이돌 무대 ⛔이미 쓴 소스" in out
    assert "[90.0x · +89,000] 주진우 국감 발언" in out and "축구 골" not in out


def test_radar_sort_rise_genre_all(sora, radar, capsys):
    radar(radar_html(RADAR))
    sora.main(["radar", "--sort", "rise", "--genre", "all", "--kind", "all"])
    out = capsys.readouterr().out
    assert out.index("아이돌 무대") < out.index("주진우 국감 발언") < out.index("축구 골")
    assert "(직전 대비 상승 순)" in out


def test_transcript_falls_back_to_next_language(sora, fake, capsys):
    fake.video("cap", title="자막 영상", automatic_captions={"en": [{"ext": "json3", "url": "cap-en"}]},
               subtitles={"ko": [{"ext": "vtt", "url": "x"}, {"ext": "json3", "url": "cap-ko"}]})
    fake.captions = {"cap-ko": RuntimeError("HTTP Error 429"),
                     "cap-en": {"events": [{"tStartMs": 1500, "segs": [{"utf8": "hello"}]}, {"segs": None}]}}
    sora.main(["transcript", "https://www.youtube.com/watch?v=cap"])
    out = capsys.readouterr().out
    assert "자막 받기 실패 (ko): HTTP Error 429" in out
    assert out.endswith("[   1.5s] hello\n")


def test_transcript_no_captions_and_missing_video(sora, fake, capsys):
    fake.video("nocap")
    sora.main(["transcript", "https://www.youtube.com/watch?v=nocap"])
    assert capsys.readouterr().out.endswith("자막 없음 → 영상 내용은 설명·댓글·관련 보도로만 확인 가능 (대본에 [확인필요] 표시)\n")
    fake.pages["https://www.youtube.com/watch?v=gone"] = RuntimeError("삭제됨")
    sora.main(["transcript", "https://www.youtube.com/watch?v=gone"])
    assert capsys.readouterr().out == "영상 정보를 가져오지 못했습니다\n"
