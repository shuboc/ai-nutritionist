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

    def setup(*responses, failing_queries=()):
        queue = list(responses)

        def fake_chat(messages, **kwargs):
            calls.append(kwargs)
            return queue.pop(0)

        # patch「被使用的地方」：evaluate_stream 在 diet_core 模組裡查這些名字
        monkeypatch.setattr(diet_core, "chat_with_retry", fake_chat)
        # 真的 run_tools 會呼叫 Voyage embedding(花錢、要網路), 換成假的：每個 query 回一筆同名候選;
        # 沒有 queries(格式錯誤)或 query 在 failing_queries 裡的 tool 當作執行失敗, output 是 None
        def fake_run_tools(response, returned_ids):
            outputs = []
            for block in response.content:
                queries = block.input.get("queries")
                if queries is None or set(queries) & set(failing_queries):
                    outputs.append(None)
                else:
                    outputs.append([{"query": q, "results": [{"name": q}]} for q in queries])
            return [], outputs

        monkeypatch.setattr(diet_core, "run_tools", fake_run_tools)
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

    # search_results 在 tool 執行完、下一次呼叫 Claude(chat round 2)之前送出
    assert [e["type"] for e in events] == ["chat", "search", "search_results", "chat", "result"]
    assert [e["round"] for e in events if e["type"] == "chat"] == [1, 2]
    # search 和 search_results 都帶 tool_use block 的 id, 前端靠它配對(和 Messages API 配對 tool_use / tool_result 的方式相同)
    assert events[1] == {"type": "search", "tool_use_id": "toolu_0", "queries": ["雞腿", "白飯"]}
    assert events[2] == {"type": "search_results", "tool_use_id": "toolu_0",
                         "results": [{"query": "雞腿", "results": [{"name": "雞腿"}]},
                                     {"query": "白飯", "results": [{"name": "白飯"}]}]}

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

    events = list(evaluate_stream(PROFILE, "x"))

    # 所有 tool 一起執行(run_tools), 所以兩個 search 都在前面; 前端依 tool_use_id 配對, 不依賴先後順序
    assert [e["type"] for e in events] == ["chat", "search", "search", "search_results", "search_results", "chat", "result"]
    assert [(e["tool_use_id"], e["queries"]) for e in events[1:3]] == [("toolu_0", ["雞腿"]), ("toolu_1", ["青菜"])]
    assert [(e["tool_use_id"], e["results"][0]["query"]) for e in events[3:5]] == [("toolu_0", "雞腿"), ("toolu_1", "青菜")]


def test_search_event_lists_only_queries_the_tool_runs(fake_claude):
    # handle_search_food 只查前 15 個 query; 進度顯示多出來的 query, 它們不會有結果, 畫面上會憑空消失
    queries = [f"q{i}" for i in range(16)]
    fake_claude(
        tool_use_response({"queries": queries, "limit": 5}),
        end_turn_response({"status": "scored"}),
    )

    search = next(e for e in evaluate_stream(PROFILE, "x") if e["type"] == "search")

    assert search["queries"] == [f"q{i}" for i in range(15)]


def test_failed_tool_sends_no_search_results(fake_claude):
    # tool 失敗時 Claude 收到 is_error 自己處理; 前端沒有候選可以顯示, 也不算串流錯誤
    fake_claude(
        tool_use_response({"queries": ["雞腿"], "limit": 5}),
        end_turn_response({"status": "scored"}),
        failing_queries=["雞腿"],
    )

    events = list(evaluate_stream(PROFILE, "x"))

    assert [e["type"] for e in events] == ["chat", "search", "chat", "result"]


def test_search_results_only_for_search_food(fake_claude):
    # 其他 tool 的輸出不是候選清單, 不能當成 search_results 送給前端
    fake_claude(
        tool_use_response({"queries": ["雞腿"]}, name="other_tool"),
        end_turn_response({"status": "scored"}),
    )

    events = list(evaluate_stream(PROFILE, "x"))

    assert [e["type"] for e in events] == ["chat", "chat", "result"]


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


# ---------- run_tools ----------
# blocks 送給 Claude(JSON 字串); outputs 是同一份結果的原始 dict, 給進度事件用。
# outputs 和 tool_use blocks 一一對應, 失敗的 tool 是 None

def test_run_tools_returns_raw_outputs_aligned_with_blocks(monkeypatch):
    def fake_run_tool(name, tool_input, returned_ids):
        if tool_input["queries"] == ["壞掉"]:
            raise RuntimeError("Voyage down")
        return [{"query": tool_input["queries"][0], "results": []}]

    monkeypatch.setattr(diet_core, "run_tool", fake_run_tool)
    message = tool_use_response({"queries": ["雞腿"]}, {"queries": ["壞掉"]})

    blocks, outputs = diet_core.run_tools(message, set())

    assert outputs == [[{"query": "雞腿", "results": []}], None]
    assert [b["is_error"] for b in blocks] == [False, True]
    assert json.loads(blocks[0]["content"]) == [{"query": "雞腿", "results": []}]
