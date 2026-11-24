
def get_hit_at_k(answer: dict, results: list[dict]) -> int:
    for res in results:
        if res["id"] in answer["answer_ids"]:
            return 1
    return 0

def get_rr(answer: dict, results: list[dict]) -> float:
    for rank, res in enumerate(results, start=1):
        if res["id"] in answer["answer_ids"]:
            return 1.0 / rank
    return 0.0
