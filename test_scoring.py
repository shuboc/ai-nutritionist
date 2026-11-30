import pytest

from scoring import InvalidFood, aggregate, calorie_score, item_totals, protein_score


def make_food(**overrides) -> dict:
    food = {
        "basis": "per_100g",
        "portion_g": {"min": 10, "max": 20},
        "source": "db",
        "food_db_id": 'ID001',
        "name": "Some food",
    }
    food.update(overrides)
    return food

def make_portion_food(**overrides) -> dict:
    food = {
        "basis": "per_portion",
        "portion_count": {"min": 1, "max": 2},
        "source": "estimate",
        "kcal_per_portion": 100,
        "protein_g_per_portion": 10,
        "name": "Some portion food",
    }
    food.update(overrides)
    return food

def make_food_db_by_id(**overrides) -> dict:
    food_db_by_id = {
        "ID001": {
            "kcal_per_100g": 100,
            "protein_g_per_100g": 10,
        }
    }
    food_db_by_id["ID001"].update(overrides)
    return food_db_by_id

def make_returned_ids(ids = ("ID001",)) -> set:
    returned_ids = set(ids)
    return returned_ids

@pytest.mark.parametrize(
    "tdee, intake_mid, score",
    [
        (2000, 1500, 10),
        (2000, 1750, 10),
        (2000, 1499.9, 8),
        (2000, 1750.1, 8),
        (2000, 1875, 8),
        (2000, 1375, 8),
        (2000, 1875.1, 6),
        (2000, 1374.9, 6),
        (2000, 2000, 6),
        (2000, 1250, 6),
        (2000, 2000.1, 4),
        (2000, 1249.9, 4),
        (2000, 2250, 4),
        (2000, 1000, 4),
        (2000, 2250.1, 2),
        (2000, 999.9, 2),
        (2000, 2500, 2),
        (2000, 2500.1, 0),
    ]
)
def test_calorie_score(tdee, intake_mid, score):
    assert calorie_score(tdee, intake_mid) == score

@pytest.mark.parametrize(
    "protein_mid, by_meal, weight, restricted, score",
    [
        (50, {}, None, False, None),
        (50, {}, 50, True, None),
        (60, {"breakfast": 12, "lunch": 24, "dinner": 24}, 50, False, 10),
        (60, {"breakfast": 11.9, "lunch": 24, "dinner": 24.1}, 50, False, 8),
        (59.9, {"breakfast": 19.9, "lunch": 20, "dinner": 20}, 50, False, 7),
        (51, {"breakfast": 11, "lunch": 20, "dinner": 20}, 50, False, 7),
        (51, {"lunch": 20, "dinner": 31}, 50, False, 6),
        (50.9, {"breakfast": 10.9, "lunch": 20, "dinner": 20}, 50, False, 4),
        (40, {"breakfast": 10, "lunch": 15, "dinner": 15}, 50, False, 4),
        (39.9, {"breakfast": 9.9, "lunch": 15, "dinner": 15}, 50, False, 1),
    ]
)
def test_protein_score(protein_mid: float, by_meal: dict, weight: float | None,
                       restricted: bool, score: int | None):
    assert protein_score(protein_mid, by_meal, weight, restricted) == score


def test_item_totals():
    food = make_food()
    assert item_totals(make_food_db_by_id(), food, make_returned_ids()) == ((10, 20), (1, 2))
    assert food["kcal_per_100g"] == 100
    assert food["protein_g_per_100g"] == 10


def test_item_totals_per_portion():
    assert item_totals(make_food_db_by_id(), make_portion_food(), make_returned_ids()) == ((100, 200), (10, 20))


def test_item_totals_valid_kcal():
    assert item_totals(make_food_db_by_id(kcal_per_100g=900), make_food(), make_returned_ids()) == ((90, 180), (1, 2))
    assert item_totals(make_food_db_by_id(kcal_per_100g=0, protein_g_per_100g=0), make_food(), make_returned_ids()) == ((0, 0), (0, 0))
    assert item_totals(make_food_db_by_id(kcal_per_100g=0, protein_g_per_100g=0.1), make_food(), make_returned_ids()) == ((0, 0), pytest.approx((0.01, 0.02))) # regression: 綠茶


def test_item_totals_invalid_kcal():
    with pytest.raises(InvalidFood, match=r"熱量或蛋白質數值異常"):
        item_totals(make_food_db_by_id(kcal_per_100g=901), make_food(), make_returned_ids())
    with pytest.raises(InvalidFood, match=r"熱量或蛋白質數值異常"):
        item_totals(make_food_db_by_id(kcal_per_100g=-1), make_food(), make_returned_ids())


def test_item_totals_invalid_protein_g():
    with pytest.raises(InvalidFood, match=r"熱量或蛋白質數值異常"):
        item_totals(make_food_db_by_id(protein_g_per_100g=101), make_food(), make_returned_ids())
    with pytest.raises(InvalidFood, match=r"熱量或蛋白質數值異常"):
        item_totals(make_food_db_by_id(protein_g_per_100g=-1), make_food(), make_returned_ids())
    with pytest.raises(InvalidFood, match=r"蛋白質熱量超過總熱量"):
        item_totals(make_food_db_by_id(), make_food(source="estimate", kcal_per_100g=100, protein_g_per_100g=100), make_returned_ids())


def test_item_totals_invalid_portion():
    with pytest.raises(InvalidFood, match=r"熱量或蛋白質或份量數值小於零"):
        item_totals(make_food_db_by_id(), make_food(portion_g={"min": -1, "max": 1}), make_returned_ids())


def test_item_totals_food_not_in_returned_ids():
    with pytest.raises(InvalidFood, match=r"未經 search_food 回傳"):
        item_totals(make_food_db_by_id(), make_food(), make_returned_ids([]))


def test_item_totals_missing_kcal_per_100g_in_db():
    with pytest.raises(InvalidFood, match=r"資料庫的熱量缺值"):
        item_totals(make_food_db_by_id(kcal_per_100g=None), make_food(), make_returned_ids())


def test_item_totals_missing_protein_g_per_100g_in_db_counts_as_zero():
    # regression: N06 的可樂(O0600101, 51 kcal, 蛋白質缺值)原本讓整次評分作廢
    food = make_food()
    totals = item_totals(make_food_db_by_id(kcal_per_100g=51, protein_g_per_100g=None),
                         food, make_returned_ids())
    assert totals == (pytest.approx((5.1, 10.2)), (0, 0))
    assert food["protein_g_per_100g"] == 0
    assert food["protein_missing"] is True


def test_item_totals_protein_present_not_marked_missing():
    food = make_food()
    item_totals(make_food_db_by_id(), food, make_returned_ids())
    assert "protein_missing" not in food


def test_aggregate():
    food_db_by_id = {}
    # 兩項食物，熱量範圍分別是 100–106 和 200–208，中心是 103 和 204，半寬是 3 和 4。
    # RSS 合併後半寬應該是 5（3-4-5 直角三角形），範圍是 302–312。
    foods = [{
        "basis": "per_100g",
        "portion_g": {"min": 100, "max": 106},
        "kcal_per_100g": 100,
        "protein_g_per_100g": 10,
        "meal": "lunch",
        "confidence": "high",
        "source": "estimate",
    }, {
        "basis": "per_100g",
        "portion_g": {"min": 200, "max": 208},
        "kcal_per_100g": 100,
        "protein_g_per_100g": 10,
        "meal": "dinner",
        "confidence": "medium",
        "source": "estimate",
    }, {
        "basis": "per_100g",
        "portion_g": {"min": 5, "max": 10},
        "kcal_per_100g": 0,
        "protein_g_per_100g": 0,
        "meal": "breakfast",
        "confidence": "low", # 測試熱量占比低的低信心項目不會影響整體信心
        "source": "estimate",
    }]
    returned_ids = set()

    expected = {
        "intake_kcal": (302, 312),
        "protein_g": (30.2, 31.2),
        "protein_by_meal": {
            "breakfast": 0,
            "lunch": 10.3,
            "dinner": 20.4,
        },
       "confidence": "medium",
    }

    actual = aggregate(food_db_by_id, foods, returned_ids)

    assert actual["intake_kcal"] == pytest.approx(expected["intake_kcal"])
    assert actual["protein_g"] == pytest.approx(expected["protein_g"])
    assert actual["protein_by_meal"] == pytest.approx(expected["protein_by_meal"])
    assert actual["confidence"] == expected["confidence"]


def test_aggregate_empty_foods():
    expected = {
        "intake_kcal": (0, 0),
        "protein_g": (0, 0),
        "protein_by_meal": {},
        "confidence": "low",
    }

    actual = aggregate({}, [], set())

    assert actual["intake_kcal"] == pytest.approx(expected["intake_kcal"])
    assert actual["protein_g"] == pytest.approx(expected["protein_g"])
    assert actual["protein_by_meal"] == pytest.approx(expected["protein_by_meal"])
    assert actual["confidence"] == expected["confidence"]