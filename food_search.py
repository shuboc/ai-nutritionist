from collections import defaultdict


def rrf_merge(ranked_lists: list[list[dict]], k: int = 60, limit: int = 5) -> list[dict]:
    """ranked_lists 的每個列表都已經排好序；用 id 辨識同一筆食物，回傳融合後的前 limit 筆"""
    scores = defaultdict(float)
    items = defaultdict(dict)
    for ranked in ranked_lists:
        for rank, item in enumerate(ranked, start=1):
            scores[item["id"]] += 1 / (k + rank)
            if item["id"] not in items:
                # Copy instead of reference to avoid modifying the original item
                items[item["id"]] = item.copy()
            if "matched_status" in item and "matched_status" not in items[item["id"]]:
                items[item["id"]]["matched_status"] = item["matched_status"]
            if "similarity" in item and "similarity" not in items[item["id"]]:
                items[item["id"]]["similarity"] = item["similarity"]

    # 依分數高低排序(同分比較 similarity)，取前 limit 筆
    merged = sorted(scores.items(), key=lambda x: (x[1], items[x[0]].get("similarity", 0)), reverse=True)[:limit]
    return [
        {**items[food_id],
        "rrf_score": round(rrf_score, 4)}
        for food_id, rrf_score in merged
    ]