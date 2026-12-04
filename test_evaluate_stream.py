"""evaluate_stream / evaluate_once 的 tool loop 測試。

全部不呼叫 Claude 與 Voyage：把 diet_core 裡的 chat_with_retry、run_tools、postprocess 換成假的,
只驗證 loop 本身——事件順序、usage 累加、何時停止、錯誤怎麼往外拋。
"""
import json
from types import SimpleNamespace

import pytest

import diet_core
from diet_core import InvalidEvaluation, evaluate_once, evaluate_stream

PROFILE = {"sex": "male", "age": 37, "weight": 72, "height": 168, "activity": "light"}


# ---------- 假的 Claude response ----------
# evaluate_stream 只讀 response 的 stop_reason / content / usage 這三個屬性,
# 用 SimpleNamespace 做出「長得夠像」的物件即可(duck typing), 不用建真的 anthropic Message

def fake_usage(input_tokens=100, output_tokens=50):
    return SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                           cache_creation_input_tokens=0, cache_read_input_tokens=None)


def tool_use_response(*tool_inputs, name="search_food"):
    blocks = [SimpleNamespace(type="tool_use", id=f"toolu_{i}", name=name, input=inp)
              for i, inp in enumerate(tool_inputs)]
    return SimpleNamespace(stop_reason="tool_use", content=blocks, usage=fake_usage())


def end_turn_response(result: dict):
    block = SimpleNamespace(type="text", text=json.dumps(result))
    return SimpleNamespace(stop_reason="end_turn", content=[block], usage=fake_usage())


@pytest.fixture
def fake_claude(monkeypatch):
    """依序回傳指定的 responses; 回傳的 calls 記錄每次 chat_with_retry 收到的 kwargs。"""
    calls = []

    def setup(*responses):
        queue = list(responses)

        def fake_chat(messages, **kwargs):
            calls.append(kwargs)
            return queue.pop(0)

        # patch「被使用的地方」：evaluate_stream 在 diet_core 模組裡查這些名字
        monkeypatch.setattr(diet_core, "chat_with_retry", fake_chat)
        # 真的 run_tools 會呼叫 Voyage embedding(花錢、要網路), 換成回空結果
        monkeypatch.setattr(diet_core, "run_tools", lambda response, returned_ids: [])
        # postprocess 的計分邏輯由 test_scoring 負責, 這裡原樣傳回模型輸出
        monkeypatch.setattr(diet_core, "postprocess", lambda db, result, *args: result)
        return calls

    return setup


# ---------- 正常流程 ----------

def test_events_in_order_and_usage_summed(fake_claude):
    calls = fake_claude(
        tool_use_response({"queries": ["雞腿", "白飯"], "limit": 5}),
        end_turn_response({"status": "scored"}),
    )

    events = list(evaluate_stream(PROFILE, "午餐：雞腿便當"))

    assert [e["type"] for e in events] == ["chat", "search", "chat", "result"]
    assert [e["round"] for e in events if e["type"] == "chat"] == [1, 2]
    assert events[1]["queries"] == ["雞腿", "白飯"]

    usage = events[-1]["data"]["usage"]
    assert usage["api_calls"] == 2
    assert usage["input_tokens"] == 200   # 兩次呼叫各 100
    assert usage["output_tokens"] == 100
    assert usage["cache_read_input_tokens"] == 0  # SDK 給 None 時要當 0 累加
    assert len(calls) == 2


def test_one_search_event_per_tool_use_block(fake_claude):
    # Claude 可能在同一個 response 裡平行發出多個 tool_use
    fake_claude(
        tool_use_response({"queries": ["雞腿"], "limit": 5}, {"queries": ["青菜"], "limit": 5}),
        end_turn_response({"status": "scored"}),
    )

    searches = [e for e in evaluate_stream(PROFILE, "x") if e["type"] == "search"]

    assert [e["queries"] for e in searches] == [["雞腿"], ["青菜"]]


def test_malformed_tool_input_skips_search_event_but_loop_continues(fake_claude):
    # 沒有 queries 的 tool input 交給 run_tools 回 is_error, 讓 Claude 自己修正; 進度事件不能讓流程中斷
    fake_claude(
        tool_use_response({"limit": 5}),
        end_turn_response({"status": "scored"}),
    )

    events = list(evaluate_stream(PROFILE, "x"))

    assert [e["type"] for e in events] == ["chat", "chat", "result"]


def test_evaluate_once_returns_result_data(fake_claude):
    fake_claude(end_turn_response({"status": "need_more_info"}))

    result = evaluate_once(PROFILE, "x")

    assert result["status"] == "need_more_info"
    assert result["usage"]["api_calls"] == 1


# ---------- 停止條件 ----------

def test_last_call_disables_tools(fake_claude):
    # 最後一次呼叫用 tool_choice=none, 逼 Claude 一定要給出答案
    calls = fake_claude(*[tool_use_response({"queries": ["x"], "limit": 5})] * 4,
                        end_turn_response({"status": "scored"}))

    list(evaluate_stream(PROFILE, "x"))

    assert [c["tool_choice"]["type"] for c in calls] == ["auto"] * 4 + ["none"]


def test_too_many_api_calls_raises(fake_claude):
    calls = fake_claude(*[tool_use_response({"queries": ["x"], "limit": 5})] * 5)

    with pytest.raises(InvalidEvaluation, match="超過 5 次"):
        list(evaluate_stream(PROFILE, "x"))
    assert len(calls) == 5


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_unexpected_stop_reason_raises_and_stops(fake_claude, stop_reason):
    bad = SimpleNamespace(stop_reason=stop_reason, content=[], usage=fake_usage())
    calls = fake_claude(bad, end_turn_response({"status": "scored"}))

    events = []
    with pytest.raises(InvalidEvaluation, match=stop_reason):
        for event in evaluate_stream(PROFILE, "x"):
            events.append(event)

    # 丟例外之前只送出第一個 chat 事件, 也沒有再呼叫 API
    assert [e["type"] for e in events] == ["chat"]
    assert len(calls) == 1


# ---------- evaluate_once 的防呆 ----------

def test_evaluate_once_raises_runtime_error_when_stream_has_no_result(monkeypatch):
    monkeypatch.setattr(diet_core, "evaluate_stream", lambda profile, meals_text: iter([{"type": "chat", "round": 1}]))

    with pytest.raises(RuntimeError, match="沒有產生 result"):
        evaluate_once(PROFILE, "x")
