import pytest
from retrieval_metrics import get_rr, get_hit_at_k

@pytest.mark.parametrize(
    "answer, results, expected_hit, expected_rr",
    [
        ({"answer_ids": ["a"]}, [{"id": "a"}, {"id": "x"}, {"id": "y"}], 1, 1),
        ({"answer_ids": ["a"]}, [{"id": "x"}, {"id": "a"}, {"id": "y"}], 1, 1/2),
        ({"answer_ids": ["a"]}, [{"id": "x"}, {"id": "y"}, {"id": "a"}], 1, 1/3),
        ({"answer_ids": ["a"]}, [{"id": "x"}, {"id": "y"}, {"id": "z"}], 0, 0),
        ({"answer_ids": ["a"]}, [], 0, 0),
        ({"answer_ids": ["a", "b"]}, [{"id": "a"}, {"id": "b"}, {"id": "x"}], 1, 1),
        ({"answer_ids": ["a", "b"]}, [{"id": "x"}, {"id": "b"}, {"id": "a"}], 1, 0.5),

    ]
)
def test_rank_at_k(answer, results, expected_hit, expected_rr):
    assert get_hit_at_k(answer, results) == pytest.approx(expected_hit)
    assert get_rr(answer, results) == pytest.approx(expected_rr)