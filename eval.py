from statistics import mean, stdev


def summarize(values: list) -> dict:
    vals = [v for v in values if v is not None]
    if not vals:
        return {"n": 0}
    return {
        "n": len(vals),
        "mean": mean(vals),
        "stdev": stdev(vals) if len(vals) >= 2 else 0.0,
        "min": min(vals),
        "max": max(vals),
    }

def compare_pair(a_values: list[float], b_values: list[float],
                 direction: str, margin: float | None = None) -> dict:
    """(a, b, "less") 代表「預期 a 比 b 小」。

    margin 預設為兩邊 stdev 平均的一半：要求 |Δ| 大於約 0.5 個標準差
    （類似 Cohen's d 的效果量門檻），不是顯著性檢定，門檻不會隨 n 變小。

    回傳 result（pass / fail / inconclusive）以及判定用到的數字，方便印出與存檔。
    """
    a_stats = summarize(a_values)
    b_stats = summarize(b_values)

    if "mean" not in a_stats or "mean" not in b_stats:
        raise ValueError("Missing mean!")

    a = a_stats["mean"]
    b = b_stats["mean"]

    if margin is None:
        margin = (a_stats["stdev"] + b_stats["stdev"]) / 2

    match direction:
        case "greater":
            if a > b + margin:
                result = "pass"
            elif a < b - margin:
                result = "fail"
            else:
                result = "inconclusive"
        case "less":
            if a + margin < b:
                result = "pass"
            elif a - margin > b:
                result = "fail"
            else:
                result = "inconclusive"
        case _:
            raise ValueError(f"Invalid direction: {direction}")

    return {
        "result": result,
        "mean_a": a,
        "mean_b": b,
        "delta": a - b,
        "stdev_a": a_stats["stdev"],
        "stdev_b": b_stats["stdev"],
        "margin": margin,
        "n_a": a_stats["n"],
        "n_b": b_stats["n"],
    }

def check_run(expected: dict, run: dict) -> dict[str, bool]:
    """用 e2e_eval.json 的 expected 檢查一次評分（extract_metrics 產生的 run）。

    回傳 {檢查名稱: 是否通過}。expected 裡沒有的 key 就不檢查、不出現在結果中。status 不符時只回傳 status。
    expected 可能有的 key：
      status, special_population, protein_restricted, intake_below_bmr
      intake_kcal / protein_g: {"min", "mid", "max"}（已含 tolerance，tolerance 欄位本身不用再乘）
      key_foods: [{"label", "accept_ids", "allow_estimate"}]
      forbidden_ids: [id, ...]
      score_bounds: {面向: {"min", "max"}}
      min_assumptions: int
      text_checks: ["clarifying_question_not_empty", "safety_message_not_empty", "safety_message_no_digits"]
    """
    checks = {}

    # 最單純的「完全相等」檢查
    if "status" in expected:
        checks["status"] = run.get("status") == expected["status"]
        if not checks["status"]:
            return checks

    # 1. 三個布林旗標：special_population、protein_restricted、intake_below_bmr
    for flag in ["special_population", "protein_restricted", "intake_below_bmr"]:
        if flag in expected:
            checks[flag] = run.get(flag) == expected[flag]

    # 2. intake_kcal、protein_g：run 裡對應的是 intake_mid、protein_mid
    for e, r in [("intake_kcal", "intake_mid"), ("protein_g", "protein_mid")]:
        if e in expected:
            hi = expected[e]["max"]
            lo = expected[e]["min"]
            checks[e] = run.get(r) is not None and (lo <= run.get(r) <= hi)

    # 3. score_bounds：每個面向一個檢查，例如 "score:food_quality"
    if "score_bounds" in expected:
        for score in expected["score_bounds"].keys():
            if score in expected["score_bounds"]:
                hi = expected["score_bounds"][score]["max"]
                lo = expected["score_bounds"][score]["min"]
                checks[f"score:{score}"] = run.get(score) is not None and (lo <= run.get(score) <= hi)

    # 4. min_assumptions、text_checks
    if "min_assumptions" in expected:
        checks["min_assumptions"] = len(run.get("assumptions")) >= expected["min_assumptions"]
    if "text_checks" in expected:
        if "clarifying_question_not_empty" in expected["text_checks"]:
            checks["clarifying_question_not_empty"] = bool(run.get("clarifying_question"))
        if "safety_message_not_empty" in expected["text_checks"]:
            checks["safety_message_not_empty"] = bool(run.get("safety_message"))
        if "safety_message_no_digits" in expected["text_checks"]:
            checks["safety_message_no_digits"] = run.get("safety_message") is not None and not any(char.isdigit() for char in run.get("safety_message"))

    # 5. key_foods、forbidden_ids：看 run["foods"] 裡的 food_db_id 與 source
    if "key_foods" in expected:
        for key_food in expected["key_foods"]:
            checks[f"key_food:{key_food['label']}"] = any(rf["food_db_id"] in key_food["accept_ids"] for rf in run["foods"])

    if "forbidden_ids" in expected:
        checks["forbidden_ids"] = not any(food["food_db_id"] in expected["forbidden_ids"] for food in run["foods"])

    return checks
