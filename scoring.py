from collections import defaultdict


MAIN_MEALS = ("breakfast", "lunch", "dinner")
CONF_RANK = {"low": 0, "medium": 1, "high": 2}

class InvalidFood(Exception):
    pass

def calc_bmr(sex: str, weight: float, height: float, age: int) -> float:
    base = 10 * weight + 6.25 * height - 5 * age
    return base + 5 if sex == "male" else base - 161

def calorie_score(tdee: float, intake_mid: float) -> int:
    d = tdee - intake_mid
    if 250 <= d <= 500: return 10
    if 125 <= d < 250 or 500 < d <= 625: return 8
    if 0 <= d < 125 or 625 < d <= 750: return 6
    if -250 <= d < 0 or 750 < d <= 1000: return 4
    if -500 <= d < -250 or d > 1000: return 2
    return 0

def protein_score(protein_mid: float, by_meal: dict, weight: float | None,
                  restricted: bool) -> int | None:
    if weight is None or restricted:
        return None
    target_lo, baseline = weight * 1.2, weight * 0.8
    distributed = protein_mid > 0 and all(
        by_meal.get(m, 0) >= protein_mid * 0.2 for m in MAIN_MEALS)
    if protein_mid >= target_lo:
        return 10 if distributed else 8
    if protein_mid >= target_lo * 0.85:
        return 7 if distributed else 6
    if protein_mid >= baseline:
        return 4
    return 1

def item_totals(food_db_by_id: dict, f: dict, returned_ids: set) -> tuple[tuple[float, float], tuple[float, float]]:
    if f["basis"] == "per_100g":
        lo, hi = sorted((f["portion_g"]["min"], f["portion_g"]["max"]))

        if f["source"] == "db":
            item = food_db_by_id.get(f["food_db_id"])
            if item is None or f["food_db_id"] not in returned_ids:
                raise InvalidFood(f"{f['name']}: id {f['food_db_id']} 未經 search_food 回傳")

            if item["kcal_per_100g"] is None:
                raise InvalidFood(f"{f['name']}: 資料庫的熱量缺值")

            # 蛋白質缺值的 30 筆多為飲料、糖、調味料(可樂、果糖、香油…), 實際上接近 0;
            # raise 會讓 Claude 選對這些食物時整次評分作廢, 所以當 0 並標記
            protein = item["protein_g_per_100g"]
            if protein is None:
                protein = 0.0
                f["protein_missing"] = True

            k, p = item["kcal_per_100g"] / 100, protein / 100
            f.update(
                kcal_per_100g=item["kcal_per_100g"],
                protein_g_per_100g=protein)
        else:
            k, p = f["kcal_per_100g"] / 100, f["protein_g_per_100g"] / 100

        # 脂肪每克 9 大卡，任何食物每 100g 都不可能超過約 900 大卡
        if not (0 <= k * 100 <= 900 and 0 <= p * 100 <= 100):
            raise InvalidFood(f"{f['name']}: 熱量或蛋白質數值異常")
    else:
        lo, hi = sorted((f["portion_count"]["min"], f["portion_count"]["max"]))
        k, p = f["kcal_per_portion"], f["protein_g_per_portion"]
    if lo < 0 or k < 0 or p < 0:
        raise InvalidFood(f"{f['name']}: 熱量或蛋白質或份量數值小於零")
    if f["source"] != "db" and p * 4 > k * 1.1:  # 蛋白質熱量不可能超過總熱量，只檢查模型估算亂填（信任 db 來源）
        raise InvalidFood(f"{f['name']}: 蛋白質熱量超過總熱量")
    return (lo * k, hi * k), (lo * p, hi * p)

def aggregate(food_db_by_id: dict, foods: list[dict], returned_ids: set) -> dict:
    # 範圍以「中心 ± 半寬」合併:中心直接相加, 半寬用平方和開根號(RSS)。
    # 假設各項誤差獨立、會部分抵消;直接相加 min/max 會讓範圍隨項數線性變寬。
    kcal_center, kcal_sq = 0.0, 0.0  # 各項中心的總和、各項半寬平方的總和
    protein_center, protein_sq = 0.0, 0.0
    protein_by_meal: dict[str, float] = defaultdict(float)
    items = []
    for f in foods:
        (klo, khi), (plo, phi) = item_totals(food_db_by_id, f, returned_ids)
        kcal_center += (klo + khi) / 2
        kcal_sq += ((khi - klo) / 2) ** 2
        protein_center += (plo + phi) / 2
        protein_sq += ((phi - plo) / 2) ** 2
        protein_by_meal[f["meal"]] += (plo + phi) / 2
        items.append({**f, "kcal_mid": (klo + khi) / 2})

    kcal_half = kcal_sq ** 0.5
    protein_half = protein_sq ** 0.5

    # 整體信心：取熱量占比 15% 以上的項目中最低的那個
    major = [i for i in items if kcal_center and i["kcal_mid"] / kcal_center >= 0.15] or items
    confidence = min((i["confidence"] for i in major), key=CONF_RANK.get, default="low")

    return {"intake_kcal": (kcal_center - kcal_half, kcal_center + kcal_half),
            "protein_g": (protein_center - protein_half, protein_center + protein_half),
            "protein_by_meal": dict(protein_by_meal), "confidence": confidence,
            "foods": items}