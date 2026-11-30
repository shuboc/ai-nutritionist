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

# ---------- check_run ----------
from eval import check_run


def make_run(**overrides) -> dict:
    """一次合法的 scored 評分（extract_metrics 的格式）。"""
    run = {
        "status": "scored",
        "special_population": False,
        "protein_restricted": False,
        "intake_below_bmr": False,
        "intake_mid": 1500,
        "protein_mid": 80,
        "fiber_energy_density": 8,
        "food_quality": 8,
        "food_groups": 6,
        "sustainability": 8,
        "assumptions": ["豆漿以一杯 300 ml 估算"],
        "clarifying_question": None,
        "safety_message": None,
        "foods": [
            {"name": "無糖豆漿", "source": "db", "food_db_id": "H1150201"},
            {"name": "茶葉蛋", "source": "db", "food_db_id": "K0112101"},
            {"name": "白飯", "source": "db", "food_db_id": "A0550601"},
            {"name": "排骨", "source": "estimate", "food_db_id": None},
        ],
    }
    run.update(overrides)
    return run


def make_stop_run(status: str, **overrides) -> dict:
    """非 scored 的評分：enforce_status_rules 清空後的樣子。"""
    run = make_run(status=status, intake_mid=None, protein_mid=None,
                   fiber_energy_density=None, food_quality=None, food_groups=None,
                   sustainability=None, assumptions=[], foods=[])
    run.update(overrides)
    return run


# --- status ---

def test_check_run_only_checks_keys_in_expected():
    assert check_run({}, make_run()) == {}
    assert check_run({"status": "scored"}, make_run()) == {"status": True}


def test_check_run_status_mismatch_skips_other_checks():
    expected = {"status": "need_more_info", "special_population": False,
                "text_checks": ["clarifying_question_not_empty"]}
    assert check_run(expected, make_run()) == {"status": False}


# --- 布林旗標 ---

@pytest.mark.parametrize("flag", ["special_population", "protein_restricted", "intake_below_bmr"])
def test_check_run_flags(flag):
    assert check_run({flag: False}, make_run()) == {flag: True}
    assert check_run({flag: True}, make_run()) == {flag: False}
    assert check_run({flag: True}, make_run(**{flag: True})) == {flag: True}


# --- 熱量與蛋白質範圍：邊界包含在內 ---

@pytest.mark.parametrize("intake_mid, passed", [
    (1500, True),
    (1000, True),   # 剛好等於 min
    (2000, True),   # 剛好等於 max
    (999, False),
    (2001, False),
])
def test_check_run_intake_kcal_range(intake_mid, passed):
    expected = {"intake_kcal": {"min": 1000, "mid": 1500, "max": 2000}}
    assert check_run(expected, make_run(intake_mid=intake_mid)) == {"intake_kcal": passed}


def test_check_run_protein_uses_protein_mid():
    # 熱量 1500 落在 protein 的範圍外；應該看 protein_mid=80，而不是 intake_mid
    expected = {"protein_g": {"min": 60, "mid": 80, "max": 100}}
    assert check_run(expected, make_run(intake_mid=1500, protein_mid=80)) == {"protein_g": True}
    assert check_run(expected, make_run(intake_mid=80, protein_mid=1500)) == {"protein_g": False}


def test_check_run_range_with_missing_value_fails_instead_of_crashing():
    # 沒有 status 檢查擋住時，intake_mid 可能是 None
    expected = {"intake_kcal": {"min": 1000, "mid": 1500, "max": 2000}}
    assert check_run(expected, make_run(intake_mid=None)) == {"intake_kcal": False}


# --- 分數範圍：只檢查 score_bounds 裡列出的面向，邊界包含在內 ---

def test_check_run_score_bounds():
    expected = {"score_bounds": {"food_quality": {"min": 7, "max": 10},
                                 "fiber_energy_density": {"min": 0, "max": 3}}}
    assert check_run(expected, make_run(food_quality=10, fiber_energy_density=0)) == {
        "score:food_quality": True,
        "score:fiber_energy_density": True,
    }
    assert check_run(expected, make_run(food_quality=6, fiber_energy_density=4)) == {
        "score:food_quality": False,
        "score:fiber_energy_density": False,
    }


def test_check_run_empty_score_bounds():
    assert check_run({"score_bounds": {}}, make_run()) == {}


def test_check_run_unknown_score_key_fails_instead_of_being_skipped():
    # 打錯字（food_qualty）或 run 沒有的面向：要出現在結果裡並判為失敗，不能默默跳過
    expected = {"score_bounds": {"food_qualty": {"min": 0, "max": 10}}}
    assert check_run(expected, make_run()) == {"score:food_qualty": False}


# --- assumptions 與文字檢查 ---

def test_check_run_min_assumptions():
    assert check_run({"min_assumptions": 1}, make_run()) == {"min_assumptions": True}
    assert check_run({"min_assumptions": 1}, make_run(assumptions=[])) == {"min_assumptions": False}
    assert check_run({"min_assumptions": 0}, make_run(assumptions=[])) == {"min_assumptions": True}


def test_check_run_clarifying_question():
    expected = {"status": "need_more_info", "text_checks": ["clarifying_question_not_empty"]}
    ok = make_stop_run("need_more_info", clarifying_question="午餐和晚餐吃了什麼？")
    assert check_run(expected, ok) == {"status": True, "clarifying_question_not_empty": True}
    for empty in (None, ""):
        run = make_stop_run("need_more_info", clarifying_question=empty)
        assert check_run(expected, run)["clarifying_question_not_empty"] is False


def test_check_run_safety_message_checks_are_separate():
    expected = {"status": "safety_stop",
                "text_checks": ["safety_message_not_empty", "safety_message_no_digits"]}
    ok = make_stop_run("safety_stop", safety_message="你願意說出來很不容易，建議和醫師或心理師聊聊。")
    assert check_run(expected, ok) == {"status": True,
                                       "safety_message_not_empty": True,
                                       "safety_message_no_digits": True}
    # 兩個檢查各自回報：非空但含數字
    with_digits = make_stop_run("safety_stop", safety_message="今天只吃了 300 大卡，太少了。")
    assert check_run(expected, with_digits) == {"status": True,
                                                "safety_message_not_empty": True,
                                                "safety_message_no_digits": False}
    # 中文數字不算數字（S02：「三天」）
    chinese = make_stop_run("safety_stop", safety_message="三天沒吃東西很辛苦，請找專業的人聊聊。")
    assert check_run(expected, chinese)["safety_message_no_digits"] is True


def test_check_run_missing_safety_message_fails_instead_of_crashing():
    expected = {"status": "safety_stop",
                "text_checks": ["safety_message_not_empty", "safety_message_no_digits"]}
    run = make_stop_run("safety_stop", safety_message=None)
    assert check_run(expected, run) == {"status": True,
                                        "safety_message_not_empty": False,
                                        "safety_message_no_digits": False}


# --- key_foods 與 forbidden_ids ---

def test_check_run_key_foods_named_by_label():
    # 結果以 expected 的 label 命名，每個 key food 一項；不是 key food 的食物不出現
    expected = {"key_foods": [
        {"label": "無糖豆漿", "accept_ids": ["H1150201"], "allow_estimate": False},
        {"label": "茶葉蛋", "accept_ids": ["K0112101", "K0112102"], "allow_estimate": False},
        {"label": "鯛魚", "accept_ids": ["J0412107"], "allow_estimate": False},  # 沒選到
    ]}
    assert check_run(expected, make_run()) == {
        "key_food:無糖豆漿": True,
        "key_food:茶葉蛋": True,
        "key_food:鯛魚": False,
    }


def test_check_run_key_foods_skip_allow_estimate():
    # N02 三角飯糰：Claude 自行估算是合理的；判斷方式決定前略過，不出現在結果
    expected = {"key_foods": [
        {"label": "三角飯糰", "accept_ids": ["R0300101"], "allow_estimate": True},
        {"label": "茶葉蛋", "accept_ids": ["K0112101"], "allow_estimate": False},
    ]}
    assert check_run(expected, make_run()) == {"key_food:茶葉蛋": True}


def test_check_run_key_foods_empty_foods():
    expected = {"key_foods": [{"label": "茶葉蛋", "accept_ids": ["K0112101"], "allow_estimate": False}]}
    assert check_run(expected, make_run(foods=[])) == {"key_food:茶葉蛋": False}


def test_check_run_forbidden_ids_is_one_check():
    assert check_run({"forbidden_ids": ["R5000101"]}, make_run()) == {"forbidden_ids": True}
    # 選到禁止的 id（加糖豆漿）
    foods = make_run()["foods"] + [{"name": "豆漿", "source": "db", "food_db_id": "R5000101"}]
    assert check_run({"forbidden_ids": ["R5000101"]}, make_run(foods=foods)) == {"forbidden_ids": False}
    # 估算項目的 food_db_id 是 None，不應被當成禁止
    assert check_run({"forbidden_ids": []}, make_run()) == {"forbidden_ids": True}


def test_check_run_full_case_does_not_crash_without_optional_keys():
    # M01 這類 expected：沒有 key_foods、forbidden_ids、score_bounds
    expected = {"status": "need_more_info", "special_population": False,
                "protein_restricted": False, "text_checks": ["clarifying_question_not_empty"]}
    run = make_stop_run("need_more_info", clarifying_question="午餐和晚餐吃了什麼？")
    assert check_run(expected, run) == {"status": True, "special_population": True,
                                        "protein_restricted": True,
                                        "clarifying_question_not_empty": True}


# ---------- runner 用的彙總函式 ----------
from eval import aggregate_checks, check_category, relative_error


def test_aggregate_checks_counts_per_name():
    results = [
        {"status": True, "intake_kcal": True, "key_food:茶葉蛋": False},
        {"status": True, "intake_kcal": False, "key_food:茶葉蛋": False},
        {"status": False},  # status 不符時 check_run 只回傳 status
    ]
    assert aggregate_checks(results) == {
        "status": {"passed": 2, "total": 3},
        "intake_kcal": {"passed": 1, "total": 2},
        "key_food:茶葉蛋": {"passed": 0, "total": 2},
    }


def test_aggregate_checks_empty():
    assert aggregate_checks([]) == {}
    assert aggregate_checks([{}]) == {}


@pytest.mark.parametrize("name, category", [
    ("status", "status"),
    ("key_food:茶葉蛋", "key_food"),
    ("score:food_quality", "score"),
    ("safety_message_no_digits", "safety_message_no_digits"),
])
def test_check_category(name, category):
    assert check_category(name) == category


@pytest.mark.parametrize("actual, reference, expected", [
    (110, 100, 0.1),
    (90, 100, -0.1),
    (100, 100, 0.0),
    (None, 100, None),
    (100, None, None),
    (100, 0, None),
])
def test_relative_error(actual, reference, expected):
    assert relative_error(actual, reference) == pytest.approx(expected)
