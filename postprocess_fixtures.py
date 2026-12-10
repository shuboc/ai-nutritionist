"""postprocess() 測試用的假資料。

模擬 Claude 經過 tool loop 後輸出的 JSON(已 json.loads), 以及這次 search_food 回傳過的 id。
食物 id 與營養數值取自 data/food_db.json:
    I0402402 去皮清肉(肉雞)       117 kcal / 23.3 g  (生重)
    A0550601 白飯                182 kcal /  3.1 g  (熟)
    K0123201 荷包蛋(加油1小匙)    192 kcal / 13.0 g  (已含油)
    I0302301 豬後腿瘦肉           120 kcal / 21.1 g  (存在於資料庫, 但這次沒有查過)
    N0300101 果糖                297 kcal / None    (蛋白質缺值)

用法:
    from postprocess_fixtures import make_result, VALID_FOODS, RETURNED_IDS, EDGE_CASES, EXPECTED_VALID
"""
import copy

# 這次評分中 search_food 實際回傳過的 id(I0302301 刻意不放進來)
RETURNED_IDS = {"I0402402", "A0550601", "K0123201", "N0300101"}

# ---- 正常情況:三筆 db + 兩筆 estimate(per_100g、per_portion 各一) ----
VALID_FOODS = [
    {"name": "雞胸肉", "source": "db", "basis": "per_100g", "food_db_id": "I0402402", "meal": "lunch",
     "portion_g": {"min": 100, "max": 130}, "confidence": "high"},  # 熟重約 80-100g, 換算為生重
    {"name": "白飯", "source": "db", "basis": "per_100g", "food_db_id": "A0550601", "meal": "dinner",
     "portion_g": {"min": 150, "max": 200}, "confidence": "high"},
    {"name": "荷包蛋", "source": "db", "basis": "per_100g", "food_db_id": "K0123201", "meal": "breakfast",
     "portion_g": {"min": 50, "max": 60}, "confidence": "high"},
    {"name": "炒青菜用油", "source": "estimate", "basis": "per_100g", "meal": "dinner",
     "portion_g": {"min": 4, "max": 8}, "kcal_per_100g": 884, "protein_g_per_100g": 0,
     "confidence": "medium"},
    {"name": "超商即食雞胸肉", "source": "estimate", "basis": "per_portion", "meal": "lunch",
     "portion_unit": "包", "portion_count": {"min": 1, "max": 1},
     "kcal_per_portion": 120, "protein_g_per_portion": 25, "confidence": "high"},
]

# VALID_FOODS 的預期加總(中心 ± RSS 半寬), 由下方 _expected() 獨立計算, 不依賴 diet_agent.py
EXPECTED_VALID = None  # 檔案載入時填入

# ---- 邊界情況:各自在 VALID_FOODS 之外「多加一筆」, 預期行為由你決定 ----
EDGE_CASES = {
    # id 存在於資料庫, 但這次 search_food 沒有回傳過 -> 疑似 hallucination 或沿用舊資料
    "id_not_returned": {"name": "豬肉絲", "source": "db", "basis": "per_100g", "food_db_id": "I0302301", "meal": "dinner",
                        "portion_g": {"min": 40, "max": 70}},
    # id 根本不存在於資料庫
    "id_not_in_db": {"name": "竹筍", "source": "db", "basis": "per_100g", "food_db_id": "X9999999", "meal": "dinner",
                     "portion_g": {"min": 80, "max": 120}},
    # 資料庫查得到, 但 protein_g_per_100g 是 None
    "protein_missing": {"name": "果糖(加在優格上)", "source": "db", "basis": "per_100g", "food_db_id": "N0300101",
                        "meal": "breakfast", "portion_g": {"min": 5, "max": 10}},
}


def make_result(foods: list[dict], **overrides) -> dict:
    """組出一份 status=scored 的 Claude 輸出。每次呼叫都深拷貝, 避免 postprocess 修改到共用的 fixture。"""
    result = {
        "status": "scored",
        "clarifying_question": None,
        "safety_message": None,
        "scope": "full_day",
        "assumptions": ["雞胸肉熟重約 80-100g, 換算為生重約 100-130g"],
        "special_population": False,
        "protein_restricted": False,
        "foods": copy.deepcopy(foods),
        "scores": {k: {"reason": "測試用", "score": 8}
                   for k in ["food_groups", "fiber_energy_density", "food_quality", "sustainability"]},
        "summary": "測試用總評",
        "strengths": [],
        "improvements": [],
    }
    result.update(overrides)
    return result


def _expected() -> dict:
    # 每項: (kcal_lo, kcal_hi, protein_lo, protein_hi), 依上方註解的資料庫數值手動展開
    items = [
        (100 * 1.17, 130 * 1.17, 100 * 0.233, 130 * 0.233),  # 雞胸肉
        (150 * 1.82, 200 * 1.82, 150 * 0.031, 200 * 0.031),  # 白飯
        (50 * 1.92, 60 * 1.92, 50 * 0.13, 60 * 0.13),        # 荷包蛋
        (4 * 8.84, 8 * 8.84, 0.0, 0.0),                      # 油
        (120.0, 120.0, 25.0, 25.0),                          # 超商雞胸(每份)
    ]

    def combine(pairs):
        center = sum((lo + hi) / 2 for lo, hi in pairs)
        half = sum(((hi - lo) / 2) ** 2 for lo, hi in pairs) ** 0.5
        return round(center - half), round(center + half)

    return {
        "intake_kcal": combine([(a, b) for a, b, _, _ in items]),
        "protein_g": combine([(c, d) for _, _, c, d in items]),
        "protein_by_meal": {  # 各項蛋白質中心值, 依 meal 加總
            "lunch": round((100 + 130) / 2 * 0.233 + 25, 1),
            "dinner": round((150 + 200) / 2 * 0.031, 1),
            "breakfast": round((50 + 60) / 2 * 0.13, 1),
        },
    }


EXPECTED_VALID = _expected()

if __name__ == "__main__":
    print("RETURNED_IDS:", RETURNED_IDS)
    print("EXPECTED_VALID:", EXPECTED_VALID)
    print("EDGE_CASES:", list(EDGE_CASES))
