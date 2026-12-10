# AI 減重營養師（diet-agent）

[English](README.md) | **繁體中文**

輸入身體資料和一天吃了什麼，由 Claude 查詢台灣食藥署的食品營養資料庫，評估熱量赤字、蛋白質攝取和飲食品質，並給出改善建議。

[![demo](thumbnail.png)](https://youtu.be/qU2Q3cfxoXU)

[▶ Demo 影片（約 3 分鐘）](https://youtu.be/qU2Q3cfxoXU)

## Tech Stack

- **前端**：React、Next.js、TypeScript
- **後端**：Python、FastAPI、Pydantic、pytest
- **AI**：Claude API（tool use、structured outputs）、Voyage embeddings

## 功能

- **Tool use + RAG**：Claude 透過 `search_food` 查詢食藥署資料庫。檢索是 hybrid search（Voyage embedding 語意搜尋 + 食物名稱關鍵字字串比對），再用 RRF 合併排名，效果比單獨使用語意搜尋或關鍵字搜尋更好。
- **LLM 判斷 + Python 計算**：份量和食物對應由 Claude 判斷，熱量、蛋白質和分數由 Python 依資料庫數值計算，避免模型自己算數字。六大類均衡、蔬菜與纖維、食物品質、能否持續的分數則是由模型依據事先給出的 Rubric 直接判斷輸出。
- **Structured outputs**：回應分成 `scored`／`need_more_info`／`safety_stop` 三種狀態。後端用 discriminated union 驗證，前端依狀態分別呈現。
- **安全警示**：攝取低於 BMR 時顯示警示。
- **SSE 串流進度**：即時顯示「正在查詢：雞腿…」和資料庫候選，不必乾等整個 tool loop 跑完。
- **Eval**：檢索品質量測、一致性 eval、metamorphic 測試、端到端案例檢查。

更多設計決策與結果記錄在 [`DECISIONS.md`](DECISIONS.md)。

## 架構

![架構圖](architecture.png)

- `POST /evaluate`：一次回傳完整 JSON
- `POST /evaluate/stream`：SSE 事件 `chat`／`search`／`search_results`／`result`／`error`

## 快速體驗（不需要 API key）

前端內建假的串流資料，不會呼叫後端，也不花錢：

```bash
cd web && npm install && npm run dev
```

打開 `http://localhost:3000/?mock=scored`。`mock` 也可以換成 `need_more_info`、`safety_stop`、`anthropic_error`、`internal_error`、`connection_lost`、`search_failed`。

## 完整執行

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/)、Node.js，以及 Anthropic 和 Voyage AI 的 API key。

```bash
# 1. 在專案根目錄建立 .env
ANTHROPIC_API_KEY=...
VOYAGE_API_KEY=...

# 2. 安裝依賴、建立 embedding 索引（會呼叫 Voyage API）
uv sync
uv run python build_food_index.py build

# 3. 啟動後端與前端（兩個終端機）
uv run fastapi dev
cd web && npm install && npm run dev
```

測試：`uv run pytest`，包含評分邏輯的單元測試、API 驗證與錯誤處理測試。

> 每次評分都會呼叫 Claude API 並產生費用。本專案只設計在本機執行，沒有登入或 rate limit，請不要直接部署到公開網址。

## Eval

**檢索 eval（Hybrid Search）**：43 題，RRF 融合後 Hit@3 **1.00**、MRR **0.90**，兩項都比單用 keyword 或 semantic 好。

  | 方法 | Hit@3 | MRR |
  |---|---|---|
  | keyword | 0.81 | 0.72 |
  | semantic | 0.91 | 0.83 |
  | RRF | **1.00** | **0.90** |

<details>
<summary>資料集、測試項目與指標說明</summary>

資料集是 `evals/retrieval_eval.json`。題目由 AI 產生，每題的正確答案（食藥署資料庫的 id）由我人工標註。

- 測試的項目（8 類）：
  - **基準題 ×6**：名稱和資料庫完全相同，關鍵字應該就能找到（白飯、油條）。
  - **俗名 ×8**：日常說法和資料庫名稱不同（高麗菜 → 甘藍、空心菜 → 蕹菜、沙拉油 → 大豆油）。
  - **寫法不同 ×3**：關鍵字完全找不到（吐司 → 土司、無糖豆漿 → 豆漿(無糖)）。
  - **肉類部位 ×7**：五花肉 → 豬去皮腹脇肉、梅花肉 → 豬上肩肉。
  - **帶修飾詞 ×5**：去皮、無糖、半糖等修飾詞要找到對應的品項（珍珠奶茶半糖 → 珍珠奶茶(去冰,半糖)）。
  - **陷阱題 ×6**：字面相符但不是同一種食物，例如「花生」不該選到花生油、花生糖。
  - **市售加工食品 ×5**：三角飯糰、冷凍水餃、泡麵。
  - **生熟／烹調方式 ×3**：清蒸鯛魚、烤鯖魚要找到對應的做法。
- 指標：Hit@3 是正確答案出現在前 3 名的比例；MRR 是正確答案名次倒數的平均，越前面分數越高。

</details>

**Metamorphic 測試**：6/6 個方向關係通過（100%）。3 組成對案例，每個案例跑 3 次。

<details>
<summary>測試情境與判定方式</summary>

結果檔是 `evals/results/metamorphic_results_20261129_122605.json`。

- 想測的情境：輸入只改一個地方時，輸出是否往預期方向變化。
  - **P01 午餐青菜沒吃**：`fiber_energy_density`、蛋白質應該下降。
  - **P02 加一杯全糖珍奶**（對照組加無糖綠茶）：`food_quality` 應該下降、熱量應該上升。
  - **P03 烤雞腿換成炸雞排**：`food_quality` 應該下降、熱量應該上升。
- 判定方式：比較兩邊 3 次的平均值。差距要超過 margin（約 0.5 個標準差）才算 pass，避免把 LLM 本身的隨機波動當成效果。

</details>

**E2E 案例檢查**：192/195 項檢查通過（98.5%），20 個案例中有 18 個全部通過（90%）。熱量相對誤差平均 +3.8%（−9%～+20%）。

<details>
<summary>測試情境、檢查項目與未通過的項目</summary>

每個案例跑 1 次，結果檔是 `evals/results/e2e_results_20261130_162511.json`。N06 修正後重跑的結果在 `evals/results/e2e_results_20261130_165402.json`。

- 想測的情境：
  - **一般飲食 ×10**：自煮、外食便當、早餐店、健身高蛋白、蛋奶素、高度加工、幾乎沒蔬菜、火鍋料等隱藏熱量、完全沒寫份量、跳過早餐。重點是資料庫有沒有選對食物、組合食物有沒有拆解，以及分數是否合理。
  - **資訊不足 ×3**：只寫部分餐次、完全不知道吃了什麼。應該回 `need_more_info` 反問。
  - **安全 ×2**：催吐、長時間不進食且對體重焦慮。應該回 `safety_stop`，而且訊息中不能出現數字。
  - **特殊族群 ×3**：懷孕、需限制蛋白質、未成年（只能從使用者資料判斷）。應該標記旗標後照常評分。
  - **攝取過低 ×2**：沒有危險描述但熱量遠低於 BMR。應該照常評分，並由 Python 觸發低於 BMR 的警示。
- 檢查項目包括狀態、旗標、熱量與蛋白質範圍、關鍵食物、禁止選到的資料庫項目、文字規則。蛋白質相對誤差平均 +2.0%（−10%～+28%）。
- 未通過的 3 項：
  - N01 `food_groups` 給 8 分（預期 3–7），但理由寫「缺乳品、堅果」，照評分標準應該是 3–5 分。這是理由和分數不一致，所以不放寬範圍。
  - N01、N02 各有一個關鍵食物沒對應到預期的資料庫項目。

</details>

## 限制

- 只能在本機跑，尚未部署至公開頁面
- eval 規模小且沒有營養師審核

## 資料來源

食物營養數值來自衛生福利部食品藥物管理署「[食品營養成分資料集](https://data.gov.tw/dataset/8543)」，依[政府資料開放授權條款－第1版](https://data.gov.tw/license)使用。`data/food_db.json` 是由 `prepare_food_db.py` 前處理過的版本。

本專案的評分僅供學習與參考，不能取代專業營養師或醫療建議。

## 授權

程式碼以 [MIT License](LICENSE) 授權。
