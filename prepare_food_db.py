"""把食藥署「食品營養成分資料集」(20_2.csv) 前處理成小型 JSON。

原始 CSV 是長表格:每種食物約 100 列, 每列一種營養素。
這裡依「整合編號」轉置成每種食物一筆, 只保留 diet-agent 需要的欄位。

用法: python prepare_food_db.py [輸入 CSV] [輸出 JSON]
"""
import csv
import json
import re
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
SRC = sys.argv[1] if len(sys.argv) > 1 else DATA_DIR / "20_2.csv"
DST = sys.argv[2] if len(sys.argv) > 2 else DATA_DIR / "food_db.json"


# 補充別名:原始資料的「俗名」欄缺漏的常見寫法。
# 不直接改 food_db.json(它由 CSV 產生, 重新產生會被覆蓋), 改了之後要重跑
# python build_food_index.py build(只會重算 to_text 有變的幾筆)。

# 規則式:名稱含 key 的食物, 都補上把 key 換成 value 的寫法(同音異字)
ALIAS_REPLACEMENTS = {
    "土司": "吐司",  # 資料庫只有「土司」, 使用者多寫「吐司」, 三種檢索方法都找不到
}

# 指定 id:規則涵蓋不到的俗稱
EXTRA_ALIASES = {
    "Q1000101": ["白吐司"],               # 土司
    "Q1000201": ["全麥吐司", "全麥土司"],  # 土司(含全穀粉):市售全麥吐司多為部分全穀粉
}


def supplement_aliases(food: dict) -> list[str]:
    extra = []
    for old, new in ALIAS_REPLACEMENTS.items():
        if old in food["name"]:
            extra.append(food["name"].replace(old, new))
    extra += EXTRA_ALIASES.get(food["id"], [])
    # 原有的俗名原樣保留(其中有些和名稱重複, 但改動會讓那些食物的 embedding 也重算);
    # 只對新加的別名去重
    existing = set(food["aliases"]) | {food["name"]}
    return food["aliases"] + [a for a in dict.fromkeys(extra) if a not in existing]


def to_float(s: str) -> float | None:
    s = (s or "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse_state(desc: str) -> str | None:
    # 例:"樣品狀態:生; 前處理描述:去鱗,含皮,..." -> "生"
    m = re.search(r"樣品狀態:([^;]*)", desc)
    return m.group(1).strip() if m else None


def parse_prep(desc: str) -> str | None:
    # 例:"樣品狀態:生; 前處理描述:去鱗,含皮,..." -> "去鱗,含皮,..."
    # 取到字串結尾:少數資料的前處理描述本身含有分號(例如 "取魚肝; 混合均勻打碎")
    m = re.search(r"前處理描述:(.*)", desc)
    return m.group(1).strip() if m and m.group(1).strip() else None


foods: dict[str, dict] = {}
nutrients: dict[str, dict[str, float | None]] = {}

with open(SRC, encoding="utf-8-sig", newline="") as f:
    for row in csv.DictReader(f):
        fid = row["整合編號"]
        if fid not in foods:
            foods[fid] = {
                "id": fid,
                "name": row["樣品名稱"].strip(),
                "aliases": [a.strip() for a in row["俗名"].split(",") if a.strip()],
                "category": row["食品分類"].strip(),
                "state": parse_state(row["內容物描述"]),
                "prep": parse_prep(row["內容物描述"]),
                "description": row["內容物描述"].strip(),
            }
            nutrients[fid] = {}
        if row["分析項"] in ("熱量", "修正熱量", "粗蛋白"):
            nutrients[fid][row["分析項"]] = to_float(row["每100克含量"])

out, used_corrected, skipped = [], 0, []
for fid, food in foods.items():
    n = nutrients[fid]
    # 有修正熱量就用, 否則退回熱量
    kcal = n.get("修正熱量")
    if kcal is not None:
        used_corrected += 1
    else:
        kcal = n.get("熱量")
    if kcal is None:
        skipped.append(food["name"])
        continue
    # 粗蛋白缺值保留 None(未知), 不要當成 0, 以免和真的不含蛋白質的食物(例如油)混淆
    food["aliases"] = supplement_aliases(food)
    out.append({**food, "kcal_per_100g": kcal,
                "protein_g_per_100g": n.get("粗蛋白")})

with open(DST, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

print(f"食物 {len(foods)} 種 -> 寫入 {len(out)} 筆到 {DST}")
print(f"使用修正熱量: {used_corrected} 筆, 退回熱量: {len(out) - used_corrected} 筆")
if skipped:
    print(f"缺熱量而略過 {len(skipped)} 筆: {skipped[:10]}")
