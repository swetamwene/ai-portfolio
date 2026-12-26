import pytest

from app.fusion import reciprocal_rank_fusion


def test_scores_follow_the_formula():
    scores = dict(reciprocal_rank_fusion([["a", "b"], ["b"]], k=60))
    assert scores["a"] == pytest.approx(1 / 61)
    assert scores["b"] == pytest.approx(1 / 62 + 1 / 61)


def test_item_found_by_both_searches_beats_single_list_leaders():
    fused = reciprocal_rank_fusion([["v", "both"], ["t", "both"]])
    assert fused[0][0] == "both"


def test_ties_keep_first_seen_order():
    assert [item for item, _ in reciprocal_rank_fusion([["a"], ["b"]])] == ["a", "b"]


def test_repeats_within_one_list_count_once():
    assert dict(reciprocal_rank_fusion([["a", "a"]]))["a"] == pytest.approx(1 / 61)


def test_one_empty_search_keeps_the_other_order():
    assert [item for item, _ in reciprocal_rank_fusion([[3, 1, 2], []])] == [3, 1, 2]


def test_no_results():
    assert reciprocal_rank_fusion([[], []]) == []
