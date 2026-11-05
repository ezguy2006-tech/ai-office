"""shared/yt_common.py 단위 테스트"""
import pytest

from conftest import REPO  # noqa: F401  (sys.path 준비)


@pytest.fixture
def yc(fake, monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(REPO / "shared"))
    sys.modules.pop("yt_common", None)
    import yt_common
    return yt_common


def test_norm_ko_keeps_only_hangul_latin_digits(yc):
    assert yc.norm_ko("주진우, 국감!! (2026)") == "주진우국감2026"
    assert yc.norm_ko("組子") == ""  # 한자는 지운다 (소재 조사 계열 기존 동작)
    assert yc.norm_ko(None) == ""


def test_norm_word_keeps_japanese(yc):
    assert yc.norm_word("組子・職人 2026_年") == "組子職人2026年"


def test_ratio_text(yc):
    assert yc.ratio_text(0) == "?x"
    assert yc.ratio_text(3.04) == "3.0x"
    assert yc.ratio_text(100.5) == ">100x"


def test_channel_median_uses_cache_and_survives_errors(yc, fake):
    yt = yc.YT(*yc.ko_options())
    cache = {"https://c/cached": 42}
    assert yc.channel_median(yt, "https://c/cached", cache) == 42
    assert fake.calls == []  # 캐시에 있으면 묻지 않는다
    fake.pages["https://c/x/shorts"] = RuntimeError("막힘")
    fake.channel_tab("https://c/x/videos", [{"view_count": 10}, {"view_count": None}, {"view_count": 30}])
    assert yc.channel_median(yt, "https://c/x", cache) == 20
    assert cache["https://c/x"] == 20
    fake.pages["https://c/y/shorts"] = RuntimeError("막힘")
    fake.pages["https://c/y/videos"] = RuntimeError("막힘")
    assert yc.channel_median(yt, "https://c/y", cache) is None


def test_yt_options_keep_original_split(yc, fake):
    """소재 조사 계열은 목록·상세 모두 언어 옵션, 성과 분석 계열은 상세에 언어 옵션이 없어야 한다"""
    flat, detail = yc.ko_options("ko")
    assert flat["extract_flat"] and detail["extractor_args"]["youtube"]["lang"] == ["ko"]
    flat, full = yc.perf_options("ja")
    assert flat["extractor_args"]["youtube"]["lang"] == ["ja"] and "extractor_args" not in full
    yt = yc.YT(flat, full)
    fake.channel_tab("https://c/list", [{"id": i} for i in range(50)])
    assert len(yt.flat("https://c/list", end=30)["entries"]) == 30
    assert fake.calls[-1][1]["playlistend"] == 30
    assert yt.detail("https://없는영상") is None  # 상세 오류는 None


def test_load_radar_parses_embedded_json(yc, radar):
    from fake_yt import radar_html
    radar(radar_html([{"id": "x"}], updated="2026-11-03 15:00") + "<script>var other=1;</script>")
    d = yc.load_radar()
    assert d["meta"]["갱신"] == "2026-11-03 15:00" and d["vids"] == [{"id": "x"}]


def test_broken_cache_file_does_not_stop_search(yc, tmp_path):
    """[버그] 채널 평균 캐시가 쓰다 꺼져 깨지면 json.loads 가 매번 실패해 search 가 계속 멈췄다"""
    cache = tmp_path / "_캐시.json"
    cache.write_text('{"https://c/a": 12', encoding="utf-8")
    yt = yc.YT(*yc.ko_options())
    assert yc.channel_medians(yt, [{"channel_url": "https://c/a"}], cache) == {"https://c/a": None}
    import json
    assert json.loads(cache.read_text(encoding="utf-8")) == {"https://c/a": None}  # 새로 만들어 저장됨
    cache.write_text("[1, 2]", encoding="utf-8")  # 모양이 다른 JSON 도 무시
    assert yc.channel_medians(yt, [], cache) == {}


def test_perf_titles_ignores_broken_perf_file(yc, tmp_path, capsys):
    f = tmp_path / "성과.json"
    f.write_text("{깨짐", encoding="utf-8")
    assert yc.perf_titles(f) == [] and "perf 를 실행하면" in capsys.readouterr().out
    import json
    f.write_text(json.dumps({"videos": [{"title": "가"}, "이상", {"id": "x"}]}), encoding="utf-8")
    assert yc.perf_titles(f) == ["(내 채널) 가", "(내 채널) None"]
