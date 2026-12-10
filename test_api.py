"""api.py 的測試：請求驗證的邊界值，以及例外對應到的 HTTP status code。

全部不呼叫 Claude：驗證只用 model_validate；endpoint 測試把 api.evaluate_once 換成假的函式。
"""
import copy
import json
from pathlib import Path

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import api
from api import EvaluationRequestBody, app
from diet_core import InvalidEvaluation, postprocess
from scoring import InvalidFood

# 一次真實的 evaluate_once 輸出(scored), 各情境以它為基礎複製後修改
MOCK_RESPONSE = json.loads((Path(__file__).parent / "web" / "src" / "mocks" / "mock_response.json").read_text(encoding="utf-8"))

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
    # result 預設是真實輸出; 測試可以換成修改過的版本
    state = {"raise": None, "result": copy.deepcopy(MOCK_RESPONSE)}

    def fake(profile, meals_text):
        calls.append((profile, meals_text))
        if state["raise"] is not None:
            raise state["raise"]
        return state["result"]

    # 要 patch「被使用的地方」(api.evaluate_once), 不是 diet_core.evaluate_once：
    # api.py 用 from import, 呼叫的是自己命名空間裡的名稱
    monkeypatch.setattr(api, "evaluate_once", fake)
    return calls, state


def test_evaluate_success_passes_validated_input(client, fake_evaluate):
    calls, _ = fake_evaluate
    res = client.post("/evaluate", json=make_body("  早餐：茶葉蛋  "))
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "scored"
    assert data["total"] == MOCK_RESPONSE["total"]
    assert data["usage"]["cost_cents"] == MOCK_RESPONSE["usage"]["cost_cents"]
    # evaluate_once 收到的是 dict(不是 Pydantic 物件)與去掉空白的文字
    assert calls == [(PROFILE, "早餐：茶葉蛋")]


def test_evaluate_response_filters_internal_fields(client, fake_evaluate):
    # response model 只放行有宣告的欄位：內部計算用的 kcal_mid、非 scored 才有意義的欄位都不回給前端
    res = client.post("/evaluate", json=make_body())
    data = res.json()
    assert "kcal_mid" not in data["foods"][0]
    assert "clarifying_question" not in data
    assert "safety_message" not in data


# ---------- response model：少見但合法的輸出不能變成 500 ----------

def test_evaluate_protein_restricted_has_null_protein_score(client, fake_evaluate):
    # 限制蛋白質攝取的使用者(例如腎臟病)：protein_score 刻意是 None, 總分不計入蛋白質
    _, state = fake_evaluate
    state["result"].update(protein_restricted=True, protein_score=None)
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 200
    assert res.json()["protein_restricted"] is True
    assert res.json()["protein_score"] is None


def test_evaluate_without_snacks_fills_missing_meal(client, fake_evaluate):
    # aggregate 的 protein_by_meal 是 defaultdict 轉成的 dict, 只有出現過的餐別才有 key
    _, state = fake_evaluate
    result = state["result"]
    result["foods"] = [f for f in result["foods"] if f["meal"] != "others"]
    del result["protein_by_meal"]["others"]
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 200
    assert res.json()["protein_by_meal"]["others"] == 0


@pytest.mark.parametrize("status, message_field", [
    ("need_more_info", "clarifying_question"),
    ("safety_stop", "safety_message"),
], ids=["need_more_info", "safety_stop"])
def test_evaluate_non_scored_returns_message_and_usage(client, fake_evaluate, status, message_field):
    # 用真的 postprocess 產生非 scored 的輸出, 避免手寫的假資料和實際形狀不一致
    _, state = fake_evaluate
    raw = copy.deepcopy(MOCK_RESPONSE)
    raw.update(status=status, **{message_field: "請問晚餐的飯大約吃了幾碗？"})
    result = postprocess({}, raw, bmr=None, tdee=None, weight=None, returned_ids=set())
    result["usage"] = MOCK_RESPONSE["usage"]  # evaluate_once 在所有 status 下都會附上 usage
    state["result"] = result

    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 200
    # 反問／安全訊息也有花錢, 所以要帶 usage; 其他被清空的欄位(foods、total…)不回給前端
    assert res.json() == {"status": status, message_field: "請問晚餐的飯大約吃了幾碗？",
                          "usage": MOCK_RESPONSE["usage"]}


def test_evaluate_invalid_body_returns_422_without_calling_claude(client, fake_evaluate):
    calls, _ = fake_evaluate
    res = client.post("/evaluate", json=make_body(weight=720))
    assert res.status_code == 422
    assert calls == []  # 驗證失敗時不能花錢呼叫 Claude


# 模型輸出不合格 → /evaluate 回 500、串流回 internal_error
MODEL_OUTPUT_ERRORS = pytest.mark.parametrize("error", [
    InvalidEvaluation("status=scored 但 foods 缺漏"),
    InvalidFood("雞腿: id X 未經 search_food 回傳"),
    json.JSONDecodeError("Expecting value", "", 0),
], ids=["invalid_evaluation", "invalid_food", "json_decode"])

# 上游暫時性錯誤 → /evaluate 回 503、串流回 anthropic_error
TRANSIENT_ANTHROPIC_ERRORS = pytest.mark.parametrize("error", [
    anthropic.RateLimitError("rate limited", response=httpx2.Response(429, request=REQUEST), body=None),
    anthropic.InternalServerError("overloaded", response=httpx2.Response(529, request=REQUEST), body=None),
    anthropic.APIConnectionError(request=REQUEST),
    anthropic.APITimeoutError(request=REQUEST),
], ids=["rate_limit_429", "overloaded_529", "connection", "timeout"])


@MODEL_OUTPUT_ERRORS
def test_evaluate_invalid_model_output_returns_500(client, fake_evaluate, error):
    _, state = fake_evaluate
    state["raise"] = error
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 500
    # 不把內部錯誤訊息(食物 id、例外內容)回給前端
    assert res.json() == {"detail": "Internal Error"}


@TRANSIENT_ANTHROPIC_ERRORS
def test_evaluate_transient_anthropic_error_returns_503(client, fake_evaluate, error):
    _, state = fake_evaluate
    state["raise"] = error
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 503
    assert res.json() == {"detail": "Anthropic API error"}


def test_evaluate_response_violating_contract_returns_json_500(client, fake_evaluate, caplog):
    # postprocess 輸出不符合 response model(後端 bug)：回 JSON 格式的 500, 並留下 log
    _, state = fake_evaluate
    state["result"] = {"status": "scored", "total": 8.1}
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 500
    assert res.json() == {"detail": "Internal Error"}
    assert "Response validation failed" in caplog.text


def test_openapi_json_is_up_to_date():
    # openapi.json 是前端產生 TypeScript 型別的來源; 改了 request/response model 卻沒重新產生,
    # 前端的型別就會和後端不一致(編譯會過, 執行時才出錯)
    from export_openapi import OPENAPI_PATH, render_openapi
    assert OPENAPI_PATH.read_text(encoding="utf-8") == render_openapi(), \
        "後端 schema 變了：請執行 cd web && npm run gen:api, 並一起 commit openapi.json 與 api-types.ts"


def test_evaluate_unexpected_error_returns_500(client, fake_evaluate):
    # 沒列在 except 裡的錯誤(例如 400 BadRequest、程式 bug)由 FastAPI 回 500, 不會讓伺服器掛掉
    _, state = fake_evaluate
    state["raise"] = anthropic.BadRequestError(
        "bad request", response=httpx2.Response(400, request=REQUEST), body=None)
    res = client.post("/evaluate", json=make_body())
    assert res.status_code == 500


# ---------- /evaluate/stream：用假的 evaluate_stream, 不花錢 ----------
# 串流一開始就送出 200, 錯誤只能用最後一個 error 事件表達; 所以這組測試檢查的是「事件序列」, 不是 status code。
# 共同的約定：最後一個事件一定是 result 或 error

PROGRESS_EVENTS = [{"type": "chat", "round": 1},
                   {"type": "search", "tool_use_id": "toolu_0", "queries": ["茶葉蛋"]},
                   {"type": "search_results", "tool_use_id": "toolu_0", "results": [{"query": "茶葉蛋", "results": [
                       {"name": "茶葉蛋", "state": "熟", "kcal_per_100g": 133.0, "protein_g_per_100g": 12.8}]}]},
                   {"type": "chat", "round": 2}]


@pytest.fixture
def fake_stream(monkeypatch):
    """把 api.evaluate_stream 換掉：先送出 state["events"], 再丟 state["raise"](有設定的話)。"""
    calls = []
    state = {"events": [*PROGRESS_EVENTS, {"type": "result", "data": copy.deepcopy(MOCK_RESPONSE)}],
             "raise": None}

    def fake(profile, meals_text):
        calls.append((profile, meals_text))
        yield from state["events"]
        if state["raise"] is not None:
            raise state["raise"]

    monkeypatch.setattr(api, "evaluate_stream", fake)
    return calls, state


def read_events(res) -> list[dict]:
    """把 SSE 回應解析成事件 list：每個事件是一行 data: <json>, 事件之間空一行。"""
    return [json.loads(line.removeprefix("data: "))
            for line in res.text.splitlines() if line.startswith("data: ")]


def post_stream(client, body=None):
    return client.post("/evaluate/stream", json=body or make_body())


def test_stream_success_sends_progress_then_result(client, fake_stream):
    calls, _ = fake_stream
    res = post_stream(client, make_body("  早餐：茶葉蛋  "))

    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")
    events = read_events(res)
    assert events[:-1] == PROGRESS_EVENTS
    assert events[-1]["type"] == "result"
    assert events[-1]["data"]["total"] == MOCK_RESPONSE["total"]
    # 和 /evaluate 一樣收到驗證過的 dict 與去掉空白的文字
    assert calls == [(PROFILE, "早餐：茶葉蛋")]


def test_stream_disables_proxy_compression(client, fake_stream):
    # 沒有 no-transform 的話, Next.js rewrites 的 gzip 會把事件攢到串流結束才送出(進度顯示失去意義)
    res = post_stream(client)
    assert "no-transform" in res.headers["cache-control"]


def test_stream_result_matches_evaluate_response(client, fake_stream, fake_evaluate):
    # 兩個 endpoint 共用 EvaluationResponse：同一份輸出, 串流的 result.data 要和 /evaluate 的回應完全相同,
    # 包括內部欄位都被過濾掉
    _, stream_state = fake_stream
    _, eval_state = fake_evaluate
    leaked = copy.deepcopy(MOCK_RESPONSE)
    leaked["_internal_debug"] = {"returned_ids": ["X"]}
    stream_state["events"] = [{"type": "result", "data": leaked}]
    eval_state["result"] = leaked

    result_data = read_events(post_stream(client))[-1]["data"]

    assert "_internal_debug" not in result_data
    assert result_data == client.post("/evaluate", json=make_body()).json()


def test_stream_search_results_keep_display_fields_only(client, fake_stream):
    # handle_search_food 的輸出(也是送給 Claude 的內容)有 id、aliases、matched_status 等內部欄位,
    # 前端只拿得到顯示用的四個欄位; 資料庫裡 state / protein 可能是 null, 要保留成 null 而不是被丟掉
    _, state = fake_stream
    raw = {"type": "search_results", "tool_use_id": "toolu_0", "results": [{"query": "茶葉蛋", "results": [
        {"id": "X01", "name": "茶葉蛋", "aliases": ["滷蛋"], "category": "蛋類", "state": None, "prep": "去殼",
         "kcal_per_100g": 133.0, "protein_g_per_100g": None, "matched_status": "name_full"}]}]}
    state["events"] = [raw, {"type": "result", "data": copy.deepcopy(MOCK_RESPONSE)}]

    event = read_events(post_stream(client))[0]

    assert event == {"type": "search_results", "tool_use_id": "toolu_0", "results": [{"query": "茶葉蛋", "results": [
        {"name": "茶葉蛋", "state": None, "kcal_per_100g": 133.0, "protein_g_per_100g": None}]}]}


def test_stream_invalid_body_returns_422_without_calling_claude(client, fake_stream):
    # 驗證 request body 發生在串流開始之前, 所以這裡還能回真正的 status code
    calls, _ = fake_stream
    res = post_stream(client, make_body(weight=720))
    assert res.status_code == 422
    assert calls == []


def assert_ends_with_error(res, code, detail):
    events = read_events(res)
    assert res.status_code == 200  # 串流已經開始, status code 改不了
    # 錯誤發生前送出的進度事件仍然保留; 錯誤之後不再有其他事件
    assert events[:-1] == PROGRESS_EVENTS
    assert events[-1] == {"type": "error", "code": code, "detail": detail}


@MODEL_OUTPUT_ERRORS
def test_stream_invalid_model_output_ends_with_internal_error(client, fake_stream, error):
    _, state = fake_stream
    state["events"] = PROGRESS_EVENTS
    state["raise"] = error
    # detail 是固定字串：不把例外內容(食物 id 等)送給前端
    assert_ends_with_error(post_stream(client), "internal_error", "Internal Error")


@TRANSIENT_ANTHROPIC_ERRORS
def test_stream_transient_anthropic_error_ends_with_anthropic_error(client, fake_stream, error):
    _, state = fake_stream
    state["events"] = PROGRESS_EVENTS
    state["raise"] = error
    assert_ends_with_error(post_stream(client), "anthropic_error", "Anthropic API error")


def test_stream_unexpected_error_ends_with_internal_error(client, fake_stream):
    # /evaluate 遇到沒列出的錯誤會由 FastAPI 回 500; 串流沒有這層保護, 要靠 except Exception
    # 否則串流會在 200 之後默默斷掉, 前端分不出「中途出錯」
    _, state = fake_stream
    state["events"] = PROGRESS_EVENTS
    state["raise"] = anthropic.BadRequestError(
        "bad request", response=httpx2.Response(400, request=REQUEST), body=None)
    assert_ends_with_error(post_stream(client), "internal_error", "Internal Error")


def test_stream_result_violating_contract_ends_with_internal_error(client, fake_stream, caplog):
    # result 不符合 StreamEvent(後端 bug)：在 generator 裡驗證, 才能轉成 error 事件並留下 log;
    # 只靠 FastAPI 依 return type 的驗證的話, 串流會默默斷掉
    _, state = fake_stream
    state["events"] = [*PROGRESS_EVENTS, {"type": "result", "data": {"status": "scored", "total": 8.1}}]
    assert_ends_with_error(post_stream(client), "internal_error", "Internal Error")
    assert "ValidationError" in caplog.text


def test_stream_skips_progress_event_violating_contract(client, fake_stream, caplog):
    # 進度事件只是顯示用：候選缺 kcal(例如資料庫重建出錯)時跳過這個事件並留下 log,
    # 不能讓使用者因此拿不到已經花錢算出來的評分
    _, state = fake_stream
    bad = {"type": "search_results", "tool_use_id": "toolu_0", "results": [{"query": "x", "results": [
        {"name": "x", "state": None, "protein_g_per_100g": 1.0}]}]}
    state["events"] = [PROGRESS_EVENTS[0], PROGRESS_EVENTS[1], bad, PROGRESS_EVENTS[3],
                       {"type": "result", "data": copy.deepcopy(MOCK_RESPONSE)}]

    events = read_events(post_stream(client))

    assert [e["type"] for e in events] == ["chat", "search", "chat", "result"]
    assert "ValidationError" in caplog.text
