"""統計 diet-agent eval 結果中, 每項食物在多次評分裡對應到哪一筆資料庫資料。

用法:
    python analyze_eval.py                      # 所有食物, 依 Claude 填的 name 分組
    python analyze_eval.py 里肌                  # 只看 name 含「里肌」的食物
    python analyze_eval.py 里肌 other_results.json
"""
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict

keyword = sys.argv[1] if len(sys.argv) > 1 else None
path = sys.argv[2] if len(sys.argv) > 2 else Path(__file__).resolve().parent / "evals" / "results" / "diet_eval_results.json"

with open(path, encoding="utf-8") as f:
    report = json.load(f)

runs = [r for r in report["runs"] if r.get("foods")]
if not runs:
    sys.exit(f"{path} 沒有 foods 紀錄(可能是加上 food_db_id 之前跑的 eval)")

# name -> Counter((source, db_name, food_db_id))
# 有 keyword 時, 所有符合的食物合併成同一組, 因為 Claude 每次的命名可能不同(例如「豬里肌」「里肌肉片」)
groups: dict[str, Counter] = defaultdict(Counter)
for r in runs:
    for food in r["foods"]:
        if keyword and keyword not in food["name"]:
            continue
        key = f"*{keyword}*" if keyword else food["name"]
        groups[key][(food["source"], food["db_name"], food["food_db_id"])] += 1

print(f"{path}: {len(runs)} 次評分有 foods 紀錄\n")
if not groups:
    print(f"沒有 name 含「{keyword}」的食物")
for name, counter in sorted(groups.items(), key=lambda kv: -sum(kv[1].values())):
    print(f"{name}（共出現 {sum(counter.values())} 次）")
    for (source, db_name, fid), n in counter.most_common():
        target = f"{db_name} ({fid})" if source == "db" else "自行估算"
        print(f"  {n:>2} 次  {target}")
