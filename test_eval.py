import pytest

from eval import compare_pair


# compare_pair(a, b, direction) 的語意：(a, b, "less") 代表「預期 a 比 b 小」
@pytest.mark.parametrize("a, b, direction, margin, expected", [
    # 基本三種結果
    ([0.9, 1.0, 1.1], [0.7, 0.8, 0.9], "greater", None, "pass"),
    ([0.9, 1.0, 1.1], [0.9, 1.0, 1.1], "greater", None, "inconclusive"),
    ([0.9, 1.0, 1.1], [1.1, 1.2, 1.3], "greater", None, "fail"),
    ([0.7, 0.8, 0.9], [0.9, 1.0, 1.1], "less", None, "pass"),
    ([0.9, 1.0, 1.1], [0.9, 1.0, 1.1], "less", None, "inconclusive"),
    ([1.1, 1.2, 1.3], [0.9, 1.0, 1.1], "less", None, "fail"),

    # 領域情境：P01b（青菜沒吃）的 fiber 應少於 P01a
    pytest.param([6, 6, 6], [8, 8, 8], "less", None, "pass", id="P01-fiber-less"),
    # 領域情境：P02b（加珍奶）的熱量應高於 P02a
    pytest.param([2300, 2350, 2400], [1600, 1650, 1700], "greater", None, "pass",
                 id="P02-kcal-greater"),

    # 整數分數 stdev 為 0：margin 變成 0，完全相同才是 inconclusive
    pytest.param([7, 7, 7], [7, 7, 7], "less", None, "inconclusive", id="stdev0-equal"),
    pytest.param([7, 7, 7], [8, 8, 8], "less", None, "pass", id="stdev0-diff1"),

    # 差距剛好等於 margin：用的是嚴格不等式，應為 inconclusive
    pytest.param([1, 1, 1], [2, 2, 2], "less", 1, "inconclusive", id="diff-equals-margin-less"),
    pytest.param([2, 2, 2], [1, 1, 1], "greater", 1, "inconclusive", id="diff-equals-margin-greater"),
    pytest.param([3, 3, 3], [1, 1, 1], "less", 1, "fail", id="diff-exceeds-margin-fail"),

    # 手動指定 margin 會覆寫預設值（預設 margin 下這組是 pass）
    pytest.param([0.7, 0.8, 0.9], [0.9, 1.0, 1.1], "less", 5, "inconclusive", id="margin-override-large"),
    # margin=0：任何差異都算（預設 margin 下這組是 inconclusive）
    pytest.param([7, 7, 8], [7, 8, 8], "less", 0, "pass", id="margin-override-zero"),

    # 失敗的 run 以 None 表示，應被忽略而不是當成 0
    pytest.param([6, None, 6], [8, 8, None], "less", None, "pass", id="none-ignored"),
])
def test_compare_pair(a, b, direction, margin, expected):
    assert compare_pair(a, b, direction, margin)["result"] == expected


def test_compare_pair_returns_numbers():
    # a: mean 6, stdev 1；b: mean 8.5, stdev ≈0.707 → 預設 margin ≈ 0.854
    res = compare_pair([5, 6, 7], [8, 9], "less")
    assert res == {
        "result": "pass",
        "mean_a": pytest.approx(6),
        "mean_b": pytest.approx(8.5),
        "delta": pytest.approx(-2.5),   # a - b
        "stdev_a": pytest.approx(1.0),
        "stdev_b": pytest.approx(0.5 ** 0.5),
        "margin": pytest.approx((1.0 + 0.5 ** 0.5) / 2),
        "n_a": 3,
        "n_b": 2,
    }


def test_compare_pair_numbers_ignore_none_and_keep_manual_margin():
    res = compare_pair([6, None, 6], [8, 8, None], "less", margin=3)
    assert res["result"] == "inconclusive"   # |Δ|=2 < margin=3
    assert res["margin"] == 3
    assert (res["n_a"], res["n_b"]) == (2, 2)

def test_compare_pair_invalid_direction():
    with pytest.raises(ValueError, match="Invalid direction"):
        compare_pair([1, 2], [3, 4], "less_or_equal")

def test_compare_pair_missing_mean():
    with pytest.raises(ValueError, match="Missing mean"):
        compare_pair([None, None], [3, 4], "less")
    with pytest.raises(ValueError, match="Missing mean"):
        compare_pair([1, 2], [None, None], "less")