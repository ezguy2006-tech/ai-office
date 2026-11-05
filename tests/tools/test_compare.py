"""복희 운세/tools/compare.py"""
import io
import json
import sys

import pytest


@pytest.fixture
def cmp_(load_tool, fake):
    mod, ws = load_tool("복희 운세", "compare.py")
    mod.DATA = ws / "data"
    mod.DATA.mkdir(exist_ok=True)
    return mod, ws, fake


def write(mod, data, name="비교_2026-11-02.json"):
    (mod.DATA / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def vid(i, **kw):
    return {"id": f"v{i}", "date": "20261101", "ts": 1793000000, "dur": 9, "views": 100 * i, "likes": 5 * i, "comments": 0,
            "subs": 50, "title": f"영상{i}", **kw}


def test_report_normal(cmp_, capsys):
    mod, _, _ = cmp_
    write(mod, {"somun": {"channel": "소문만복", "videos": [vid(1), vid(2), vid(3)]},
                "mine": {"channel": "오늘도복마니", "videos": [vid(1)]}})
    mod.main(["report"])
    out = capsys.readouterr().out
    assert "기준 파일: 비교_2026-11-02" in out and "■ 소문만복 · 구독 50 · 쇼츠 3개 (20261101~20261101)" in out
    assert "조회 중앙값 200 · 평균 200 · 최고 300 · 최저 100" in out and "길이 중앙값 9초" in out


def test_report_empty_channel_and_missing_values_do_not_crash(cmp_, capsys):
    """[버그] 수집된 영상이 없으면 v[0]·dates[0] 에서 IndexError, 길이 값이 None 이면 median 이 TypeError"""
    mod, _, _ = cmp_
    write(mod, {"somun": {"channel": "소문만복", "videos": [{"id": "x", "error": "상세 조회 실패"}]},
                "mine": {"channel": "오늘도복마니", "videos": [vid(1, dur=None, date=None, ts=None, likes=None, views=None)]}})
    mod.main(["report"])
    out = capsys.readouterr().out
    assert "■ 소문만복 · 수집된 쇼츠 없음" in out
    assert "길이 중앙값 ?" in out and "쇼츠 1개\n" in out


def test_unknown_command_and_default_and_corrupt_file(cmp_, capsys):
    mod, _, _ = cmp_
    with pytest.raises(SystemExit, match="알 수 없는 명령: 보고서"):
        mod.main(["보고서"])
    with pytest.raises(SystemExit, match="먼저 collect"):
        mod.main([])  # 인자 없이 = report, 수집 파일이 없을 때
    (mod.DATA / "비교_2026-11-02.json").write_text("{깨짐", encoding="utf-8")
    with pytest.raises(SystemExit, match="깨져 있습니다"):
        mod.main(["report"])


def test_collect_saves_partial_and_refuses_empty(cmp_, capsys):
    mod, ws, fake = cmp_
    # 두 채널 모두 실패 → 빈 파일을 저장하지 않는다
    with pytest.raises(SystemExit, match="두 채널 모두 수집하지 못했습니다"):
        mod.main(["collect"])
    assert list(mod.DATA.glob("비교_*.json")) == []
    # 한 채널만 성공 → 그 채널만 저장, 영상 하나의 상세 실패는 error 로 남김
    fake.pages[mod.CHANNELS["mine"]] = {"channel": "오늘도복마니", "entries": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}]}
    fake.video("a", view_count=10, duration=9, upload_date="20261101")
    mod.main(["collect"])
    out = capsys.readouterr().out
    assert "somun: 채널 목록을 읽지 못했습니다" in out and "오늘도복마니: 2개 수집" in out
    saved = json.loads(next(mod.DATA.glob("비교_*.json")).read_text(encoding="utf-8"))
    assert list(saved) == ["mine"] and saved["mine"]["videos"][1]["error"] == "상세 조회 실패"


def test_thumbs_without_pillow_is_explained(cmp_, monkeypatch):
    mod, _, _ = cmp_
    write(mod, {"somun": {"videos": []}, "mine": {"videos": []}})
    monkeypatch.setitem(sys.modules, "PIL", None)
    with pytest.raises(SystemExit, match="Pillow 가 필요합니다"):
        mod.main(["thumbs"])


def test_thumbs_survive_failed_downloads(cmp_, capsys):
    """[버그] 썸네일 하나를 못 받으면 예외로 그림을 아예 못 만들었다"""
    PIL = pytest.importorskip("PIL")
    from PIL import Image
    mod, _, _ = cmp_
    write(mod, {"somun": {"videos": [vid(1), vid(2)]}, "mine": {"videos": [vid(3)]}})
    buf = io.BytesIO()
    Image.new("RGB", (640, 360), "red").save(buf, "JPEG")

    def download(url):
        if "/vi/v2/" in url or "/vi/v3/" in url:
            raise OSError("404")
        return buf.getvalue()
    mod._download = download
    mod.main(["thumbs"])
    out = capsys.readouterr().out
    assert "썸네일 2개는 받지 못해 비워 둠" in out
    assert (mod.DATA / "thumbs" / "비교_2026-11-02.jpg").exists() and PIL
