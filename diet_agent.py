"""diet-agent 的 CLI 與 eval runner。核心邏輯在 diet_core.py。"""
from collections import defaultdict
from collections import Counter
from datetime import datetime
from statistics import mean
import traceback
import json
import sys
from pathlib import Path

from anthropic import Anthropic
from anthropic.types import Message
from anthropic import RateLimitError, InternalServerError, APIConnectionError, APITimeoutError

import diet_core
from diet_core import (PRICE_PER_MTOK, InvalidEvaluation, SEARCH_FOOD_TOOL, add_user_message,
                       build_user_message, chat_with_retry, client, doc_embds, evaluate_once,
                       food_database, food_db_by_id, hybrid_search_food, model, output_schema,
                       postprocess, run_tools, search_food, semantic_search_food, system_prompt)
from build_food_index import load_embeddings, to_text
from eval import (aggregate_checks, check_category, check_run, compare_pair,
                  relative_error, summarize)
from retrieval_metrics import get_hit_at_k, get_rr
from scoring import InvalidFood

# 以這個檔案所在的目錄為基準, 不受啟動目錄影響
EVALS_DIR = Path(__file__).resolve().parent / "evals"
RESULTS_DIR = EVALS_DIR / "results"


def count_tokens(messages, system=None, stop_sequences=None, tools=None, tool_choice=None, output_config=None):
    params = {
        "model": model,
        "messages": messages,
    }

    if output_config:
        params["output_config"] = output_config

    if tools:
        params["tools"] = tools

    if tool_choice:
        params["tool_choice"] = tool_choice

    if system:
        params["system"] = system

    token_count = client.messages.count_tokens(**params)
    return token_count


USAGE_KEYS = list(PRICE_PER_MTOK) + ["api_calls", "cost_cents"]

SCORE_KEYS = ["calorie_deficit", "protein", "food_groups", "fiber_energy_density",
              "food_quality", "sustainability"]

def extract_metrics(result: dict) -> dict:
    scores = result["scores"] or {}
    metrics = {k: scores[k]["score"] if k in scores else None for k in SCORE_KEYS}
    # 各面向的評分理由(只有 Claude 評的四個面向有), 分數超出預期範圍時用來判斷原因
    metrics["score_reasons"] = {k: v["reason"] for k, v in scores.items()}
    metrics["calorie_deficit"] = result["calorie_deficit_score"]
    metrics["protein"] = result["protein_score"]
    kcal, prot = result["intake_kcal"], result["protein_g"]
    metrics["intake_mid"] = (kcal["min"] + kcal["max"]) / 2 if kcal else None
    metrics["intake_hi"] = kcal["max"] if kcal else None  # BMR 規則實際比較的值
    metrics["intake_below_bmr"] = result["intake_below_bmr"]
    metrics["protein_mid"] = (prot["min"] + prot["max"]) / 2 if prot else None
    metrics["n_foods"] = len(result["foods"]) if result["foods"] else None
    metrics["total"] = result["total"]
    # e2e 檢查用的狀態、旗標與文字欄位(非 scored 時已由 enforce_status_rules 清成預設值)
    metrics["special_population"] = result["special_population"]
    metrics["protein_restricted"] = result["protein_restricted"]
    metrics["confidence"] = result["confidence"]  # aggregate 算出的整體信心, 非 scored 為 None
    metrics["assumptions"] = result["assumptions"]
    metrics["clarifying_question"] = result["clarifying_question"]
    metrics["safety_message"] = result["safety_message"]
    # token 用量與成本(evaluate_once 加上的; 測試假資料沒有這個欄位)
    metrics.update(result.get("usage", {}))
    # 每項食物對應到哪一筆資料庫資料(估算的為 None), 用來檢查 Claude 有沒有選對
    metrics["foods"] = [
        {"name": f["name"], "meal": f.get("meal"), "source": f["source"],
         "food_db_id": f.get("food_db_id"),
         "db_name": food_db_by_id[f["food_db_id"]]["name"] if f.get("food_db_id") else None,
         # 每項的熱量與份量, 用來分辨熱量差異來自哪一項、是份量還是每單位熱量
         "kcal_mid": round(f["kcal_mid"]) if f.get("kcal_mid") is not None else None,
         "portion": f.get("portion_g") or f.get("portion_count"),
         # 資料庫蛋白質缺值、以 0 計算的項目(例如可樂), 見 scoring.item_totals
         "protein_missing": f.get("protein_missing", False)}
        for f in result["foods"] or []
    ]
    return metrics

def evaluate_n_times(profile: dict, meals_text: str, n: int = 10) -> list[dict]:
    runs = []
    for i in range(n):
        try:
            result = evaluate_once(profile, meals_text)
            run = {"run": i + 1, "status": result["status"], **extract_metrics(result)}
        except (InvalidEvaluation, InvalidFood, json.JSONDecodeError) as e:
            run = {"run": i + 1, "status": "error", "error": str(e)}
        except (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError) as e:
            run = {"run": i + 1, "status": "api_error", "error": str(e)}
        runs.append(run)
        print(f"run {i + 1}/{n}: status={run['status']} total={run.get('total')}")
    return runs

def compare_pair_for_relation(compare_runs: list[dict], base_runs: list[dict], relation: dict) -> dict:
    metric_key = relation["metric"]
    direction = relation["direction"]

    base_values = [run.get(metric_key) for run in base_runs]
    compare_values = [run.get(metric_key) for run in compare_runs]

    # Compare metrics (b compared to a)：compare_pair 的 a 是 compare，b 是 base
    try:
        stats = compare_pair(compare_values, base_values, direction)
    except ValueError as e:
        # 存成字串：例外物件無法 json.dump
        stats = {"result": "error", "error": str(e)}
    return {
        "relation": relation,
        "base_values": base_values,
        "compare_values": compare_values,
        **stats,
    }

def print_comparison_table(comparisons: list[dict]):
    fmt = lambda v: f"{v:.2f}" if isinstance(v, (int, float)) else "-"
    print(f"\n{'pair':<12}{'metric':<24}{'dir':<9}{'base':>9}{'compare':>9}"
          f"{'Δ':>9}{'margin':>9}  result")
    for c in comparisons:
        # delta = compare - base；"less" 時 Δ 應為負
        print(f"{c['base_id'] + '/' + c['compare_id']:<12}{c['relation']['metric']:<24}"
              f"{c['relation']['direction']:<9}{fmt(c.get('mean_b')):>9}{fmt(c.get('mean_a')):>9}"
              f"{fmt(c.get('delta')):>9}{fmt(c.get('margin')):>9}  {c['result']}")

def run_metamorphic_testing(n: int = 3, out_path: str | None = None,
                            only: list[str] | None = None) -> dict:
    with open(EVALS_DIR / "e2e_eval.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    if out_path is None:
        out_path = RESULTS_DIR / f"metamorphic_results_{datetime.now():%Y%m%d_%H%M%S}.json"

    report = {"model": model, "n": n, "runs": {}, "comparisons": []}

    def save():
        # 每跑完一個 case 就覆寫一次，Ctrl+C 或中途出錯也保留已付費的結果
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    cases = [item for item in data if item["type"] == "pair"]
    cases_by_id = {item["case_id"]: item for item in cases}
    for compare_case in cases:
        if "pair" not in compare_case:
            continue
        # only=["P03b"]：只跑指定的成對案例（以 compare 端的 case_id 指定）
        if only and compare_case["case_id"] not in only:
            continue
        base_case = cases_by_id[compare_case["pair"]["with"]]

        for case in (base_case, compare_case):
            print(f"\n=== {case['case_id']} ===")
            report["runs"][case["case_id"]] = {
                "meals": case["meals"],
                "runs": evaluate_n_times(case["profile"], case["meals"], n),
            }
            save()

        base_runs = report["runs"][base_case["case_id"]]["runs"]
        compare_runs = report["runs"][compare_case["case_id"]]["runs"]

        relations = [{"metric": compare_case["pair"]["metric"],
                      "direction": compare_case["pair"]["direction"]}]
        relations += compare_case["pair"].get("also", [])
        for relation in relations:
            comparison = {"base_id": base_case["case_id"], "compare_id": compare_case["case_id"],
                          **compare_pair_for_relation(compare_runs, base_runs, relation)}
            report["comparisons"].append(comparison)
            print_comparison_table([comparison])
        save()

    print("\n===== Summary =====")
    print_comparison_table(report["comparisons"])
    total_cents = sum(r.get("cost_cents", 0)
                      for c in report["runs"].values() for r in c["runs"])
    print(f"\n成功的評分共花費約 {total_cents:.1f} 美分（失敗的評分沒有記錄 usage）")
    print(f"結果已寫入 {out_path}")
    return report


def print_e2e_case_row(case_id: str, case_type: str, entry: dict):
    agg = entry["aggregate"]
    n_checks = sum(a["total"] for a in agg.values())
    n_passed = sum(a["passed"] for a in agg.values())
    # 列出有失敗過的檢查, 例如 key_food:茶葉蛋(1/3) 代表 3 次中通過 1 次
    failed = [f"{name}({a['passed']}/{a['total']})" for name, a in agg.items()
              if a["passed"] < a["total"]]
    errs = [e for e in entry["kcal_rel_err"] if e is not None]
    err = f"{sum(errs) / len(errs):+.0%}" if errs else "-"
    print(f"{case_id:<6}{case_type:<20}{n_passed:>4}/{n_checks:<4}{err:>8}  {', '.join(failed) or 'all pass'}")


def run_e2e_eval(n: int = 1, out_path: str | None = None,
                 only: list[str] | None = None) -> dict:
    """跑 e2e_eval.json 裡非 pair 的案例, 用 check_run 檢查每次評分。"""
    with open(EVALS_DIR / "e2e_eval.json", "r", encoding="utf-8") as f:
        cases = [c for c in json.load(f) if c["type"] != "pair"]
    if only:
        cases = [c for c in cases if c["case_id"] in only]

    if out_path is None:
        out_path = RESULTS_DIR / f"e2e_results_{datetime.now():%Y%m%d_%H%M%S}.json"
    report = {"model": model, "n": n, "cases": {}}

    def save():
        # 每跑完一個 case 就覆寫一次, 中途中斷也保留已付費的結果
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    header = f"{'case':<6}{'type':<20}{'passed':>9}{'kcal誤差':>7}  failed checks (通過/次數)"
    for case in cases:
        print(f"\n=== {case['case_id']} ({case['type']}) ===")
        expected = case["expected"]
        runs = evaluate_n_times(case["profile"], case["meals"], n)
        checks = [check_run(expected, run) for run in runs]
        ref_kcal = (expected.get("intake_kcal") or {}).get("mid")
        ref_prot = (expected.get("protein_g") or {}).get("mid")
        entry = {
            "type": case["type"],
            "purpose": case["purpose"],
            "meals": case["meals"],
            "runs": runs,
            "checks": checks,
            "aggregate": aggregate_checks(checks),
            # 相對誤差 = Claude mid / 參考 mid - 1;全部 pass 時看得出系統性偏差
            "kcal_rel_err": [relative_error(r.get("intake_mid"), ref_kcal) for r in runs],
            "protein_rel_err": [relative_error(r.get("protein_mid"), ref_prot) for r in runs],
        }
        report["cases"][case["case_id"]] = entry
        save()
        print(header)
        print_e2e_case_row(case["case_id"], case["type"], entry)

    print("\n===== Summary: 每個案例 =====")
    print(header)
    for case_id, entry in report["cases"].items():
        print_e2e_case_row(case_id, entry["type"], entry)

    # 依檢查類別彙總:哪一種檢查最常失敗
    by_category: dict[str, dict] = {}
    for entry in report["cases"].values():
        for name, a in entry["aggregate"].items():
            c = by_category.setdefault(check_category(name), {"passed": 0, "total": 0})
            c["passed"] += a["passed"]
            c["total"] += a["total"]
    print("\n===== Summary: 每種檢查 =====")
    print(f"{'category':<32}{'passed':>8}{'rate':>8}")
    for cat, c in sorted(by_category.items(), key=lambda kv: kv[1]["passed"] / kv[1]["total"]):
        print(f"{cat:<32}{c['passed']:>4}/{c['total']:<4}{c['passed'] / c['total']:>7.0%}")

    all_errs = [e for entry in report["cases"].values() for e in entry["kcal_rel_err"] if e is not None]
    if all_errs:
        print(f"\n熱量相對誤差(所有 scored run, n={len(all_errs)}):"
              f"平均 {mean(all_errs):+.1%}, 最小 {min(all_errs):+.1%}, 最大 {max(all_errs):+.1%}")
    total_cents = sum(r.get("cost_cents", 0)
                      for entry in report["cases"].values() for r in entry["runs"])
    print(f"成功的評分共花費約 {total_cents:.1f} 美分(失敗的評分沒有記錄 usage)")
    print(f"結果已寫入 {out_path}")
    return report


def run_consistency_eval(profile: dict, meals_text: str, n: int = 10,
                         out_path: str | Path = RESULTS_DIR / "diet_eval_results.json") -> dict:
    runs = []
    for i in range(n):
        try:
            result = evaluate_once(profile, meals_text)
            run = {"run": i + 1, "status": result["status"], **extract_metrics(result)}
        except (InvalidEvaluation, InvalidFood, json.JSONDecodeError) as e:
            run = {"run": i + 1, "status": "error", "error": str(e)}
        except (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError) as e:
            run = {"run": i + 1, "status": "api_error", "error": str(e)}
        runs.append(run)
        print(f"run {i + 1}/{n}: status={run['status']} total={run.get('total')}")

    # intake_below_bmr 是 bool, summarize 的 mean 即為觸發比例
    metric_keys = SCORE_KEYS + ["intake_mid", "intake_hi", "intake_below_bmr",
                                "protein_mid", "n_foods", "total"] + USAGE_KEYS
    stats = {k: summarize([r.get(k) for r in runs]) for k in metric_keys}
    report = {
        "model": model,
        "profile": profile,
        "meals_text": meals_text,
        "status_counts": dict(Counter(r["status"] for r in runs)),
        "stats": stats,
        "runs": runs,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"\n{'metric':<30}{'mean':>8}{'stdev':>8}{'min':>8}{'max':>8}")
    for k, s in stats.items():
        if s["n"]:
            print(f"{k:<30}{s['mean']:>8}{s['stdev']:>8}{s['min']:>8}{s['max']:>8}")
    total_cents = sum(r.get("cost_cents", 0) for r in runs)
    print(f"\n這次 eval 成功的評分共花費約 {total_cents:.1f} 美分(失敗的評分沒有記錄 usage)")
    print(f"結果已寫入 {out_path}")
    return report


profile = {
    "sex": "male",
    "age": 37,
    "weight": 72,
    "height": 168,
    "activity": "light"
}

meals_text = """
早餐：無糖希臘式優格，藍莓，無糖豆漿，荷包蛋
午餐：Poke(雞胸肉，半碗糙米飯，半碗生菜，毛豆仁，玉米粒，木耳，櫛瓜，南瓜，醬油）
下午茶：拳頭大小的火龍果
晚餐：炒小白菜，白飯，竹筍炒肉絲
"""

if __name__ == "__main__":
    # python diet_agent.py          -> 單次評分
    # python diet_agent.py eval 10  -> 一致性 eval, 跑 10 次
    # python diet_agent.py search_food "雞胸肉" 5 -> 搜尋食物
    # python diet_agent.py run_search_food_tool "雞胸肉,白飯" 3 -> 搜尋多個食物
    # python diet_agent.py postprocess valid|invalid -> 用假資料測試，包含一筆 db 項目、一筆 estimate 項目和一筆不存在的 id
    # python diet_agent.py count_tokens -> 測試 tools + system 有多少 tokens
    # python diet_agent.py retry_test -> 測試 max_retries=0 的情況
    # python diet_agent.py semantic_search_food "雞胸肉" 5 -> 語意搜尋食物
    # python diet_agent.py semantic_search_food "雞胸肉,白飯" 3 -> 語意搜尋多個食物
    # python diet_agent.py rrf "雞胸肉,白飯" 3 -> 用 RRF 結合 search_food 與 semantic_search_food 的結果
    # python diet_agent.py compare "雞胸肉,白飯" 3 -> 比較各種搜尋方法的結果
    # python diet_agent.py retrieval_eval -> 比較各種搜尋方法的檢索品質
    # python diet_agent.py metamorphic_testing 3 -> 測試不同成對測試案例是否往想要的方向變化
    # python diet_agent.py metamorphic_testing 3 P03b -> 只跑指定的成對案例(逗號分隔)
    # python diet_agent.py e2e_eval 1 -> 用 e2e_eval.json 的非 pair 案例檢查狀態、旗標、熱量、關鍵食物等
    # python diet_agent.py e2e_eval 1 N01,S01 -> 只跑指定的案例(逗號分隔)
    if len(sys.argv) > 1 and sys.argv[1] == "eval":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        run_consistency_eval(profile, meals_text, n=n)
    elif len(sys.argv) > 1 and sys.argv[1] == "search_food":
        query = sys.argv[2] if len(sys.argv) > 2 else ""
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5
        results = search_food(food_database, query, limit=limit)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "run_search_food_tool":
        # 建立一個假的 tool_use block，丟進 run_tools，確認 content 是一段乾淨的 JSON 字串、is_error 是 false，而且 id 有被正確收集。
        queries = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5
        tool_input = {"queries": queries, "limit": limit}

        returned_ids = set()  # 用來驗證模型之後填的 food_id 是否在這次 tool call 回傳過

        tool_use_block = {
            "type": "tool_use",
            "id": "test_tool_use",
            "name": "search_food",
            "input": tool_input
        }

        message = Message(content=[tool_use_block], id="test_message", stop_reason="tool_use", model=model, role="assistant", type="message", usage={ "input_tokens": 0, "output_tokens": 0, "total_tokens": 0 })
        tool_results, _ = run_tools(message, returned_ids)
        print(tool_results)
        print(f"Returned IDs: {returned_ids}")
    elif len(sys.argv) > 1 and sys.argv[1] == "postprocess":
        from postprocess_fixtures import make_result, VALID_FOODS, RETURNED_IDS, EDGE_CASES, EXPECTED_VALID
        if sys.argv[2] == "valid":
            r = postprocess(food_db_by_id, make_result(VALID_FOODS), 1576, 2442.8, 71, RETURNED_IDS)
            assert (r["intake_kcal"]["min"], r["intake_kcal"]["max"]) == EXPECTED_VALID["intake_kcal"]
        elif sys.argv[2] == "invalid":
            r = postprocess(food_db_by_id, make_result(VALID_FOODS + [EDGE_CASES["id_not_in_db"]]), 1576, 2442.8, 71, RETURNED_IDS)
    elif len(sys.argv) > 1 and sys.argv[1] == "count_tokens":
        messages = []
        add_user_message(messages, build_user_message(profile, "hi"))
        token_count = count_tokens(messages, tools=[SEARCH_FOOD_TOOL], tool_choice={"type": "auto"}, system=system_prompt, output_config={"format": { "type": "json_schema", "schema": output_schema }})
        print(token_count)
    elif len(sys.argv) > 1 and sys.argv[1] == "retry_test":
        try:
            # 要換掉 diet_core 裡的 client: chat() 讀的是 diet_core.client, 在這裡重新指定區域名稱 client 沒有作用
            diet_core.client = Anthropic(base_url="http://127.0.0.1:9", max_retries=0)
            messages = []
            add_user_message(messages, build_user_message(profile, meals_text))
            response = chat_with_retry(messages, tools=[SEARCH_FOOD_TOOL], tool_choice={"type": "auto"}, system=system_prompt, output_config={"format": { "type": "json_schema", "schema": output_schema }}, cache_control={"type": "ephemeral"})
        except Exception as e:
            traceback.print_exc()
    elif len(sys.argv) > 1 and sys.argv[1] == "semantic_search_food":
        query = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5

        doc_embds = load_embeddings(food_database, to_text)
        print(f"Loaded {len(doc_embds)} embeddings.")
        print(f"Embedding dimension: {len(doc_embds[0])}")

        results = semantic_search_food(food_database, doc_embds, query, limit=limit)
        print(json.dumps(results, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "rrf":
        queries = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5

        doc_embds = load_embeddings(food_database, to_text)
        print(f"Loaded {len(doc_embds)} embeddings.")
        print(f"Embedding dimension: {len(doc_embds[0])}")

        rrf_results = hybrid_search_food(food_database, doc_embds, queries, limit=limit)
        print(json.dumps(rrf_results, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "compare":
        queries = sys.argv[2].split(",") if len(sys.argv) > 2 else []
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 5

        doc_embds = load_embeddings(food_database, to_text)
        print(f"Loaded {len(doc_embds)} embeddings.")
        print(f"Embedding dimension: {len(doc_embds[0])}")

        search_results = [search_food(food_database, query, limit=limit) for query in queries]
        semantic_results = semantic_search_food(food_database, doc_embds, queries, limit=limit)
        rrf_results = hybrid_search_food(food_database, doc_embds, queries, limit=limit)

        comparison = []
        for q, s_res, sem_res, rrf_res in zip(queries, search_results, semantic_results, rrf_results):
            comparison.append({
                "query": q,
                "search_food_results": s_res,
                "semantic_search_food_results": sem_res["results"],
                "rrf_results": rrf_res["results"]
            })
        print(json.dumps(comparison, ensure_ascii=False, indent=2))
    elif len(sys.argv) > 1 and sys.argv[1] == "retrieval_eval":
        with open(EVALS_DIR / "retrieval_eval.json", "r", encoding="utf-8") as f:
            dataset = json.load(f)

        k = 3
        queries = [item["query"] for item in dataset]
        search_results = [{ "query": item["query"], "results": search_food(food_database, item["query"], limit=k) } for item in dataset]
        semantic_results = semantic_search_food(food_database, doc_embds, queries, limit=k)
        rrf_results = hybrid_search_food(food_database, doc_embds, queries, limit=k)

        METHODS = ["search", "semantic", "rrf"]
        metrics = defaultdict(lambda: defaultdict(list))
        for item, search_res, semantic_res, rrf_res in zip(dataset, search_results, semantic_results, rrf_results):
            case_id = item["case_id"]
            category = item["category"]
            res = {
                "search": search_res,
                "semantic": semantic_res,
                "rrf": rrf_res
            }
            for method in METHODS:
                hit = get_hit_at_k(item, res[method]["results"])
                rr = get_rr(item, res[method]["results"])
                metrics[method][category].append({
                    "case_id": case_id,
                    "category": category,
                    "method": method,
                    "hit": hit,
                    "rr": rr,
                })
                if hit == 0:
                    print(f"Hit == 0, Method: {method}, case_id: {case_id}, category: {category}, query: {item['query']}, result: {[item['name'] for item in res[method]['results']]}\n")

            rrf_rr = get_rr(item, rrf_res['results'])
            search_rr = get_rr(item, search_res['results'])
            semantic_rr = get_rr(item, semantic_res['results'])
            if rrf_rr < search_rr or rrf_rr < semantic_rr:
                print(f"RRF RR: {rrf_rr:.2f}, Search RR: {search_rr:.2f}, Semantic RR: {semantic_rr:.2f}")
                print(f"Query: {item['query']}, case_id: {case_id}")
                print(f"Result (Top 3):\nRRF:{json.dumps(rrf_res['results'][:3], indent=2, ensure_ascii=False)}\nSearch: {json.dumps(search_res['results'][:3], indent=2, ensure_ascii=False)}\nSemantic: {json.dumps(semantic_res['results'][:3], indent=2, ensure_ascii=False)}\n")

        # Calculate metrics of each category
        res_table = defaultdict(lambda: defaultdict(dict))
        for method in METHODS:
            total_count = 0
            avg_hit = 0.0
            avg_mrr = 0.0
            for category in metrics[method].keys():
                metrics_by_g = metrics[method][category]
                hit = sum(m["hit"] for m in metrics_by_g) / len(metrics_by_g)
                mrr = sum(m["rr"] for m in metrics_by_g) / len(metrics_by_g)
                res_table[category][method] = {
                    "hit": hit,
                    "mrr": mrr,
                    "count": len(metrics_by_g)
                }

                avg_hit += sum(m["hit"] for m in metrics_by_g)
                avg_mrr += sum(m["rr"] for m in metrics_by_g)
                total_count += len(metrics_by_g)

            avg_hit /= total_count
            avg_mrr /= total_count
            res_table["Total"][method] = {
                "hit": avg_hit,
                "mrr": avg_mrr,
                "count": total_count
            }

        # Print table
        print(f"{'Category':>9}{'Count':>6}{''.join([f'{m:>12}' for m in METHODS])}")
        subtitle = f"{'':>15}"
        for _ in METHODS:
            subtitle += f"{'hit':>6}{'mrr':>6}"
        print(subtitle)
        for category in res_table.keys():
            count = res_table[category][METHODS[0]]["count"]
            row = f"{category:>9}{count:>6}"
            for method in METHODS:
                for metric in ["hit", "mrr"]:
                    row += f"{res_table[category][method][metric]:>6.2f}"
            print(row)
    elif len(sys.argv) > 1 and sys.argv[1] == "metamorphic_testing":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 2
        only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
        run_metamorphic_testing(n, only=only)
    elif len(sys.argv) > 1 and sys.argv[1] == "e2e_eval":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
        only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
        run_e2e_eval(n, only=only)
    else:
        final_result = evaluate_once(profile, meals_text)
        print(json.dumps(final_result, ensure_ascii=False, indent=2))