"""把食藥署「食品營養成分資料集」(20_2.csv) 前處理成小型 JSON。

原始 CSV 是長表格:每種食物約 100 列, 每列一種營養素。
這裡依「整合編號」轉置成每種食物一筆, 只保留 diet-agent 需要的欄位。

用法: python prepare_food_db.py [輸入 CSV] [輸出 JSON]
"""
import csv
import json
import re
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "20_2.csv"
DST = sys.argv[2] if len(sys.argv) > 2 else "food_db.json"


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
    out.append({**food, "kcal_per_100g": kcal,
                "protein_g_per_100g": n.get("粗蛋白")})

with open(DST, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)

print(f"食物 {len(foods)} 種 -> 寫入 {len(out)} 筆到 {DST}")
print(f"使用修正熱量: {used_corrected} 筆, 退回熱量: {len(out) - used_corrected} 筆")
if skipped:
    print(f"缺熱量而略過 {len(skipped)} 筆: {skipped[:10]}")
