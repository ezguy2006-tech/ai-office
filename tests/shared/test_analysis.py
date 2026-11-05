"""shared/analysis.py — 숫자에 '믿을 수 있는 정도'를 붙이는 계산"""
import analysis as an


def test_clean_drops_non_numbers():
    assert an.clean([1, None, "3", True, 2.5, [], 0]) == [1, 2.5, 0]
    assert an.clean(None) == []


def test_grade_boundaries():
    assert [an.grade(n) for n in (0, 4, 5, 9, 10, 50)] == ["표본 부족", "표본 부족", "참고용", "참고용", "충분", "충분"]


def test_sample_note_gives_advice():
    assert an.sample_note(12) == "표본 12편 — 충분"
    assert an.sample_note(7) == "표본 7편 — 참고용(10편 미만, 단정하지 말고 참고용으로)"
    assert an.sample_note(3, "개") == "표본 3개 — 표본 부족(5개 미만, 결론을 내리지 말고 추세만 참고)"


def test_fmt_num_keeps_halves_visible():
    assert (an.fmt_num(1025.0), an.fmt_num(12.5), an.fmt_num(0), an.fmt_num(None), an.fmt_num(1086.4)) == ("1,025", "12.5", "0", "?", "1,086.4")


def test_describe():
    assert an.describe([]) is None and an.describe([None, "x"]) is None
    d = an.describe([10, 20, 30, 100])
    assert (d["n"], d["median"], d["mean"], d["min"], d["max"]) == (4, 25, 40, 10, 100)
    assert d["top_share"] == 100 / 160
    assert an.describe([0, 0])["top_share"] is None  # 합이 0 이면 비중을 말할 수 없다


def test_skew_note_only_when_one_video_dominates():
    assert an.skew_note([100, 110, 120, 130, 140]) is None            # 고르게 분포
    assert an.skew_note([1, 100]) is None                              # 3편 미만은 말하지 않는다
    assert an.skew_note([0, 0, 500]) is None                           # 중앙값이 0 이면 배수를 계산할 수 없다
    note = an.skew_note([100, 100, 110, 120, 5000])
    assert "최고 5,000이 중앙값 110의 45배" in note and "중앙값을 기준으로" in note
    assert an.skew_note([100, 100, 100, 499]) is None and an.skew_note([100, 100, 100, 500]) is not None  # 5배 경계


def test_gap_and_change_label_never_claims_yesterday_falsely():
    assert an.gap_days("2026-11-05", "2026-11-02") == 3
    assert an.gap_days("2026-11-05", "이상") is None and an.gap_days(None, "2026-11-02") is None
    assert an.change_label(1) == "전일 대비"
    assert an.change_label(3) == "3일 전 대비"
    assert an.change_label(None) == "직전 스냅샷 대비"
    assert an.change_label(0) == "같은 날 이전 스냅샷 대비"


def test_times_and_overlap():
    assert an.times(10, 4) == 2.5 and an.times(None, 4) is None and an.times(5, 0) is None
    assert an.overlap([1, 2], [3, 4]) is None                          # 표본이 너무 적음
    low, high = [10, 11, 12, 13, 14, 15], [100, 110, 120, 130, 140, 150]
    assert an.overlap(low, high) is False
    assert an.overlap(low, [12, 13, 14, 15, 16, 17]) is True


def test_compare_note():
    assert an.compare_note("가", [], "나", [1, 2]) is None
    low, high = [10, 11, 12, 13, 14, 15], [100, 110, 120, 130, 140, 150]
    note = an.compare_note("소문만복", high, "내 채널", low)
    assert "소문만복 조회 중앙값 125 vs 내 채널 12.5" in note and "(약 10.0배)" in note
    assert "소문만복 표본 6편 — 참고용" in note and "중간 50% 범위가 겹치지 않음 — 뚜렷한 차이" in note
    same = an.compare_note("가", [10, 11, 12, 13, 14, 15], "나", [11, 12, 13, 14, 15, 16])
    assert "범위가 겹침 — 차이가 우연일 수 있음" in same
