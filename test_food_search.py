import pytest

from food_search import rrf_merge


def test_rrf_merge():
    foods = [{"id": str(i), "name": str(i)} for i in range(4)]

    # id 0, 1 RRF 同分，similarity 較大的 1 會排在 0 前面
    # id 2, 3 RRF 同分，有 similarity 的 id 2 會排在沒有 similarity 的 id 3 前面
    search_res = [{**foods[0], "matched_status": "name_full"}, {**foods[1], "matched_status": "alias_full"}, {**foods[3], "matched_status": "alias_full"}]
    semantic_res = [{**foods[1], "similarity": 0.5}, {**foods[0], "similarity": 0.3}, {**foods[2], "similarity": 0.1}]

    # 同分的時候比較 similarity
    res = rrf_merge([search_res, semantic_res], limit=3)

    # limit == 3，把第四名的 id 3 截掉
    assert len(res) == 3
    assert "3" not in [r["id"] for r in res]

    assert res[0]["id"] == "1"
    assert res[0]["rrf_score"] == pytest.approx(0.0325)
    assert res[0]["matched_status"] == "alias_full"
    assert res[0]["similarity"] == pytest.approx(0.5)

    assert res[1]["id"] == "0"
    assert res[1]["rrf_score"] == pytest.approx(0.0325)
    assert res[1]["matched_status"] == "name_full"
    assert res[1]["similarity"] == pytest.approx(0.3)

    assert res[2]["id"] == "2"
    assert res[2]["rrf_score"] == pytest.approx(0.0159)
    assert res[2]["similarity"] == pytest.approx(0.1)
    assert "matched_status" not in res[2]

    # 不修改輸入物件
    for i in range(len(search_res)):
        assert "similarity" not in search_res[i]

    for i in range(len(semantic_res)):
        assert "matched_status" not in semantic_res[i]
