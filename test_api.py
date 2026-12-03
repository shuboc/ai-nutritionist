"""api.py 的測試：請求驗證的邊界值，以及例外對應到的 HTTP status code。

全部不呼叫 Claude：驗證只用 model_validate；endpoint 測試把 api.evaluate_once 換成假的函式。
"""
import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import api
from api import EvaluationRequestBody, app
from diet_core import InvalidEvaluation
from scoring import InvalidFood

PROFILE = {"sex": "male", "age": 37, "weight": 72, "height": 168, "activity": "light"}


def make_body(meals_text: str = "早餐：茶葉蛋", **profile_overrides) -> dict:
    return {"profile": {**PROFILE, **profile_overrides}, "meals_text": meals_text}


# ---------- 請求驗證：範圍只擋「不可能是真人」的值 ----------

@pytest.mark.parametrize("body", [
    make_body(),
    # 未成年要能送到 Claude：prompt 會標記 special_population（e2e 的 SP03 是 16 歲）
    make_body(age=10, weight=32, height=140),
    make_body(age=16, weight=60, height=170),
    # 嚴重過輕的成人要能送到 Claude：可能觸發 safety_stop，API 擋掉的話安全訊息送不到
    make_body(weight=38, height=155),
    # 重度肥胖者正是減重 app 的使用者
    make_body(weight=210),
    # 邊界值本身算合法（ge / le）
    make_body(weight=20),
    make_body(weight=300),
    make_body(meals_text="蛋" * 500),
], ids=["typical", "child_10y", "SP03_16y", "underweight_adult", "weight_210",
        "weight_min_20", "weight_max_300", "meals_500_chars"])
def test_request_accepts_real_users(body):
    EvaluationRequestBody.model_validate(body)


@pytest.mark.parametrize("body", [
    make_body(weight=7),          # 72 漏打一位數
    make_body(weight=720),        # 多打一個 0
    make_body(weight=19.9),
    make_body(height=1.68),       # 單位填成公尺
    make_body(age=0),
    make_body(age=37.5),          # age 是 int
    make_body(sex="other"),       # BMR 公式只有男女兩種
    make_body(activity="extreme"),
    make_body(meals_text="蛋" * 501),
], ids=["weight_typo_7", "weight_typo_720", "weight_below_20", "height_in_meters",
        "age_0", "age_float", "sex_unknown", "activity_unknown", "meals_501_chars"])
def test_request_rejects_impossible_values(body):
    with pytest.raises(ValidationError):
        EvaluationRequestBody.model_validate(body)


def test_request_rejects_extra_profile_fields():
    # Profile 是 Strict(extra="forbid")：打錯欄位名稱(例如 wieght)要報錯, 不能默默忽略
    with pytest.raises(ValidationError):
        EvaluationRequestBody.model_validate(make_body(wieght=72))


@pytest.mark.parametrize("meals_text", ["", "   ", "\n\t "])
def test_request_rejects_blank_meals(meals_text):
    with pytest.raises(ValidationError):
        EvaluationRequestBody.model_validate(make_body(meals_text))


def test_request_strips_meals_before_length_check():
    # 先去掉頭尾空白再檢查長度：500 字加上頭尾空白仍然合法, 送進 prompt 的是去掉空白的版本
    body = EvaluationRequestBody.model_validate(make_body("  " + "蛋" * 500 + "\n"))
    assert body.meals_text == "蛋" * 500


# ---------- endpoint：用假的 evaluate_once, 不花錢 ----------

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


@pytest.fixture
def client():
    # raise_server_exceptions=False：沒接住的例外也照真實伺服器一樣回 500, 而不是在測試裡直接 raise
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def fake_evaluate(monkeypatch):
    """把 api 模組裡的 evaluate_once 換掉, 記錄收到的參數; 測試可以指定要丟的例外。"""
    calls = []
    state = {"raise": None}

    def fake(profile, meals_text):
        calls.append((profile, meals_text))
        if state["raise"] is not None:
            raise state["raise"]
        return {"status": "scored", "total": 8.1}

    # 要 patch「被使用的地方」(api.evaluate_once), 不是 diet_core.evaluate_once：
    # api.py 用 from import, 呼叫的是自己命名空間裡的名稱
    monkeypatch.setattr(api, "evaluate_once", fake)
    return calls, state


def test_evaluate_success_passes_validated_input(client, fake_evaluate):
    calls, _ = fake_evaluate
    res = client.post("/evaluate", json=make_body("  早餐：茶葉蛋  "))
    assert res.status_code == 200
    assert res.json() == {"status": "scored", "total": 8.1}
    # evaluate_once 收到的是 dict(不是 Pydantic 物件)與去掉空白的文字
    assert calls == [(PROFILE, "早餐：茶葉蛋")]


def test_evaluate_invalid_body_returns_422_without_calling_claude(client, fake_evaluate):
    calls, _ = fake_evaluate
    res = client.post("/evaluate", json=make_body(weight=720))
    assert res.status_code == 422
    assert calls == []  # 驗證失敗時不能花錢呼叫 Claude


@pytest.mark.parametrize("error", [
    InvalidEvaluation("status=scored 但 foods 缺漏"),
    InvalidFood("雞腿: id X 未經 search_food 回傳"),
    json.JSONDecodeError("Expecting value", "", 0),
], ids=["invalid_evaluation", "invalid_food", "json_decode"])
def test_evaluate_invalid_model_output_returns_500(client, fake_evaluate, error):
    _, state = fake_evaluate
    state["raise"] = error
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 500
    # 不把內部錯誤訊息(食物 id、例外內容)回給前端
    assert res.json() == {"detail": "Internal Error"}


@pytest.mark.parametrize("error", [
    anthropic.RateLimitError("rate limited", response=httpx2.Response(429, request=REQUEST), body=None),
    anthropic.InternalServerError("overloaded", response=httpx2.Response(529, request=REQUEST), body=None),
    anthropic.APIConnectionError(request=REQUEST),
    anthropic.APITimeoutError(request=REQUEST),
], ids=["rate_limit_429", "overloaded_529", "connection", "timeout"])
def test_evaluate_transient_anthropic_error_returns_503(client, fake_evaluate, error):
    _, state = fake_evaluate
    state["raise"] = error
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 503
    assert res.json() == {"detail": "Anthropic API error"}


def test_evaluate_unexpected_error_returns_500(client, fake_evaluate):
    # 沒列在 except 裡的錯誤(例如 400 BadRequest、程式 bug)由 FastAPI 回 500, 不會讓伺服器掛掉
    _, state = fake_evaluate
    state["raise"] = anthropic.BadRequestError(
        "bad request", response=httpx2.Response(400, request=REQUEST), body=None)
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 500
