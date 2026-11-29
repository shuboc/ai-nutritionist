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