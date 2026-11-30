# CLAUDE.md

這是一個**學習用**的專案：我正在練習自己串接 Claude API、實作 AI/LLM application。
目標是「我自己學會」，不是「快速做出成品」。

## 最重要的規則：先給提示，不要直接給完整程式碼

當我提出實作需求或問題時，預設依照以下順序回應：

1. **先釐清**：如果需求不明確，先問我想達成什麼，或我目前卡在哪裡。
2. **給概念與方向**：說明這個功能背後的觀念（例如 API 的哪個參數、哪種 content block、資料怎麼流動），以及可能的做法與取捨。
3. **給漸進式提示**：從最模糊的提示開始（「看看 response 的 `stop_reason`」），我還是卡住時再給更具體的提示（函式名稱、虛擬碼、關鍵的 1–3 行）。
4. **讓我自己寫**：等我寫完後，幫我 review，指出 bug、可改進之處，並解釋原因。

### 什麼時候可以直接給完整程式碼

只有在我**明確要求**時，例如：
- 「直接幫我寫」、「給我完整程式碼」、「幫我實作」、「show me the solution」
- 或是與學習目標無關的 boilerplate（例如 `.env` 讀取、`pip install` 指令、檔案 I/O 小工具），可以直接給，但請簡短說明。

即使直接給程式碼，也請附上重點解說，讓我知道每段在做什麼。

### Debug 時

- 不要直接改好我的程式碼。先引導我**讀錯誤訊息**、印出關鍵變數（例如整個 `message` 物件、`messages` list），讓我自己找出問題。
- 如果是我對 API 行為的誤解，指出正確的觀念，並附上官方文件的對應位置。

## 回應風格

- 用**繁體中文**回答，技術名詞（API 參數、型別名稱）保留英文。
- 每一步都盡量小，一次只推進一個概念。
- 完成一個步驟後，可以建議「下一步可以練習什麼」，但由我決定要不要繼續。
- 發現我的寫法有更好的做法時（例如 SDK 已有內建功能），告訴我，但先讓我理解手刻版本的原理。
- 涉及 model ID、參數、價格、API 新功能時，請查最新文件，不要憑記憶回答。

## 專案現況

- 語言：主要是 Python（`anthropic` SDK + `python-dotenv`），另有一個 TypeScript 範例 `hello-agent.ts`。
- API key 放在 `.env`，**不要讀取、印出或提交 `.env` 的內容**。
- 每個檔案是一個獨立的練習，直接用 `python <file>.py` 執行。
- 多數檔案共用類似的 helper：`add_user_message`、`add_assistant_message`、`chat`。

### 已完成的練習（大致學習順序）

| 檔案 | 練習主題 |
|------|----------|
| `multi-turn.py` | 基本呼叫、multi-turn 對話（手動維護 `messages` history） |
| `claude-api-client.py` | system prompt、temperature、streaming |
| `my-jd-extractor.py` + `dataset.json` | prefill + stop sequences 取得 JSON、prompt evaluation（model grading + 語法驗證） |
| `tool-use.py` | Tool use：定義 tool schema、處理 `tool_use` / `tool_result` |
| `hello-managed-agent.py` | Managed Agents（server 端託管的 agent） |
| `diet-agent.py`（進行中） | 減重營養師評分：structured outputs（`output_config.format`）、LLM 判斷 + Python 計算（BMR/TDEE、熱量赤字分數、加權總分）、tool use（`search_food` 查食物資料庫）、一致性 eval、prompt caching（system 固定 breakpoint + 自動快取）、錯誤處理與 retry（手刻 `chat_with_retry`：只重試暫時性錯誤、exponential backoff + jitter + 上限、429 優先用 `retry-after`；SDK 內建重試設為 `max_retries=0` 避免兩層疊加）、RAG 檢索（`build_food_index.py` 用 Voyage `voyage-4` 建 embedding 索引，`.npz` 存 id／hash／model 做增量重建與過期檢查；`search_food` 的 tool 改用 hybrid search：關鍵字比對與語意搜尋各取前 20 筆，用 RRF 融合）、檢索品質量測（`retrieval_eval.json` 43 題人工標註、`retrieval_metrics.py` 的 Hit@k / reciprocal rank + `pytest` 單元測試、`python diet-agent.py retrieval_eval` 依方法 × 類別列表）、單元測試（純函式拆到 `scoring.py`、`food_search.py`、`eval.py`，`food_db_by_id` 改為參數注入；`pytest` 測邊界值、例外分支、RSS、RRF 同分）、端到端 metamorphic 測試（`e2e_eval.json` 的成對案例，`python diet-agent.py metamorphic_testing 3`；`compare_pair` 判定 pass／fail／inconclusive，每個 case 跑完就寫入 `metamorphic_results_*.json`）、端到端案例檢查（`e2e_eval.json` 非 pair 的 20 題，`eval.check_run` 檢查狀態、旗標、熱量／蛋白質範圍、分數範圍、關鍵食物、禁止 id、文字；`python diet-agent.py e2e_eval 1 [N01,S01]`，結果寫入 `e2e_results_*.json`，並記錄相對誤差與各面向的 `score_reasons`） |

### `retrieval_eval.json` 標註規則

新增或修改 `answer_ids` 時依照以下規則；**如果我的標註違反規則，請提醒我**（並指出是哪一題、違反哪一條）：

- **使用者只寫出食物名稱、沒有修飾詞時，同一種食物的任何版本都算對；但會明顯改變熱量的版本不算。** 「明顯改變熱量」包括：加口味（例如草莓、蘆薈、花生）、加糖、脂肪含量不同（例如脫脂 vs 全脂）
  - 已依此規則判定：「優格」只算 `全脂凝態發酵乳`，脫脂、口味凝態發酵乳都不算；「豆花」只算 `傳統豆花(未加糖)`，`豆花(花生)` 不算
- 查詢詞有修飾詞時（無糖、去皮、半糖…），只有符合該修飾詞的項目算對
- 標註時**直接查 `food_db.json`**，不要看檢索結果再決定，避免讓標準答案去配合系統；不要因為某個方法找到了某一筆，就把它加進答案
- 每題的判斷理由寫在 `reason`，有爭議的取捨也要寫（例如為什麼某個相近項目不算）

### `diet-agent.py` 的 future improvements

- **份量不明時的處理**：目前採 B（用一般份量假設直接評分，靠 `assumptions`、`confidence`、較寬的範圍標示不確定性）。之後可改成：
  - A. 嚴格反問：沒寫份量就回 `need_more_info`，需要 multi-turn 接回對話
  - C. 混合：只有份量對結果影響大時才問（例如飯量），其餘用預設值；需在 prompt 定義「影響大」的標準
- `single_meal` 模式：Python 端需跳過赤字計算與 BMR 上限（目前只有全日邏輯）
- **低於 BMR 的前端警示**：BMR 已完全不影響分數，只輸出 `intake_below_bmr` flag（整個 `intake_kcal` 範圍都低於 BMR 才為 true）。待做：前端用這個 flag 顯示過度節食警示，讓「安全提醒」與「分數」脫鉤
  - 背景(BMR)：最初對總分設上限 4，eval 發現 BMR 門檻落在熱量估算的分佈內，總分在 4 與 8.3 之間跳動（stdev 1.36）。改成只把熱量面向壓到 2 分後，RSS 讓範圍變窄、規則更容易觸發，總分 stdev 仍有 0.88（見 `diet_eval_results_tool_use_bmr_cap.json`）。完全移除分數懲罰後 stdev 降到 0.28；熱量赤字分數本身已會反映赤字過大，BMR 上限等於重複扣分
- **`calorie_score` 的級距斷崖**：目前剩下的主要變異來源。赤字 623 得 8 分、626 得 6 分；觸發 BMR 的幾次赤字落在 701–744，離 750（6→4）也很近。每階 2 分 × 權重 0.30 ≈ 總分跳 0.6。可考慮改成連續函數（例如線性內插），與 `protein_score` 的階梯問題相同
  - metamorphic 測試的真實案例（P01）：午餐青菜沒吃，熱量 1677 → 1527，赤字變大跨過級距，`calorie_deficit` 8.7 → 6.7。**少吃青菜反而讓熱量分數變差**，照規則是對的（赤字超過理想範圍），但使用者會覺得反直覺
- **`protein_score` 的「平均分配」定義**（為了先做出 prototype、練習 tool use，暫不處理）：
  - 分母目前是全日總蛋白質（含 `others` 點心、飲料），喝一杯高蛋白飲反而會提高正餐的 20% 門檻；可考慮改用三正餐加總當分母
    - metamorphic 測試的真實案例（P03）：烤雞腿換成炸雞排，`protein_mid` 89.7 → 99.7 g（**變多**），`protein` 分數卻 10 → 8.7：晚餐蛋白質變多，早餐占全日比例跌破 20%，被判為未平均分配
  - 跳過一餐（例如 16:8 間歇性斷食）時一律判為未平均分配，最高 8 分，會系統性地扣這類使用者 0.4 總分
  - 分數在 `target_lo` 與 20% 門檻處是階梯式的（例如 7→10），蛋白質估算接近門檻時會跳動；先用 eval 量測 `protein` 的 stdev 再決定是否改成連續函數
- **食物範圍的合併方式（RSS）會低估系統性偏差**：`aggregate()` 已從「直接加總 min / max」改成「中心 ± 半寬的平方和開根號（RSS）」。範例三餐（21 項）的熱量範圍從 1084–1987 縮小為 1416–1654；中心不變，所以分數不受影響
  - 限制：RSS 假設各項誤差獨立、會互相抵消。若 Claude 系統性地把份量都估多（或使用者普遍低報），誤差同方向不會抵消，真實範圍會比 RSS 寬，介於 RSS 與直接加總之間
  - 影響：BMR 規則 A（`hi < bmr`）依賴範圍上限，範圍偏窄時會比較容易觸發
  - 可能做法：在 RSS 之外加上一個「所有項目共同的偏差」項（例如總中心的固定百分比）；或用有真實熱量的資料（例如之後接資料庫、或有營養標示的餐點）校正 Claude 的系統性偏差
- **資料庫候選有歧義時選擇不穩定**：使用者沒寫細節時，Claude 每次選的資料庫項目不同，tool description 的「選一般最常見的」無效（Claude 不知道哪個常見）。用 `analyze_eval.py` 觀察到：
  - 玉米粒：冷凍玉米粒 167 kcal（5 次）vs 玉米粒罐頭 83 kcal（4 次），熱量差 2 倍
  - 南瓜：栗子南瓜 79 kcal（7 次）vs 台灣南瓜 46 kcal（3 次）
  - 毛豆仁（冷凍 vs 生）、小白菜（取樣月份、水耕 vs 土植）、豬肉絲（後腿肉 vs 後腿瘦肉）差異小，影響不大
  - 影響：以 Poke 的份量估算每項約差 20–35 kcal，只占 `intake_mid` stdev（約 50）的一部分，主要變異仍來自份量估計
  - 改用 hybrid search 後（10 次 eval）：玉米粒變成冷凍 7／罐頭 1／自行估算 2；南瓜變成台灣南瓜 8／`南瓜平均值` 2（語意搜尋找到的，對有歧義的情況是合理的預設）。正確的候選已經查得到，問題是「該選哪一個」，檢索本身解決不了
  - 自行估算的 2 次玉米，候選裡應該有冷凍玉米粒，原因不明；eval 的 `foods` 沒有記錄 Claude 選擇或不選的理由，之後可以加上
  - 可能做法：在 `food_db.json` 為常見食物指定預設項目（例如加上 `default_for` 欄位或常用 alias）；或在 tool description 列出幾個常見食物的預設選擇；或把「有歧義」本身寫進 `assumptions`、放寬該項的範圍
- **`search_food` 的子字串比對限制（已用 hybrid search 解決）**：原本查詢必須是名稱或別名的子字串，`無糖豆漿` 查不到 `豆漿(無糖)`，10 次 eval 全部自行估算；改用關鍵字 + 語意搜尋的 RRF 融合後，10 次都選到 `豆漿(無糖)`。總分 8.27 ± 0.36 → 8.12 ± 0.30（n=10，且前後還有其他改動，不足以斷定是檢索的功勞）
  - 只用語意搜尋時，`玉米粒罐頭` 會被擠出前 5 名，RRF 融合後回到前 3 名；兩種方法互補
  - 語意搜尋一定會回傳結果，即使資料庫裡沒有這種食物，所以「有結果」不再代表「查到了」，tool description 已要求 Claude 逐筆確認
  - 剩下的限制：RRF 的 `k=60` 會把名次差距壓平（查「里肌」時前 5 名分數相同），完全符合的 `name_full` 不保證排在前面；文件表示法（`to_text`）只用 name + aliases，去掉 `description` 是因為「取玉米粒」這類前處理文字會誤導檢索
- **檢索品質量測結果（`retrieval_eval`，Hit@3 / MRR）**：keyword 0.79 / 0.70、semantic 0.91 / 0.83、RRF 0.98 / 0.88。兩者弱點互補：keyword 輸在寫法不同、修飾詞、做法（C、E、G 類），semantic 輸在俗名、陷阱（B、F 類）
  - **RRF 同分問題**：兩邊名次互換時（例如 keyword 第 1、semantic 第 2 vs. 反過來）分數完全相同，任何 `k` 都一樣。原本同分時由 dict 插入順序決定，等於隱藏的「keyword 優先」。已改成同分時比 `similarity`（沒有 similarity 的項目當 0）：豆腐、泡麵修好，但優格變差（三筆都是 `alias_full`、similarity 都約 0.35，差距只有 0.01，semantic 在這裡等於隨機）。MRR 0.88 → 0.89，只差 1–2 題，同分決勝基本上是零和，只是在「同分時信哪一邊」做出明確選擇
  - 「沒有 similarity 當 0」的副作用：只被 keyword 找到的項目在同分時一定輸（「豆花」的 `傳統豆花(未加糖)` 與只被 semantic 找到的 `黃豆芽` 同分，排在後面）
  - **非同分的 RRF 退步**（水餃、小黃瓜）：keyword 第 1 名是錯的（`水餃皮`、`醃漬花胡瓜`），semantic 也把它排在前面，兩邊都給分就贏過只有一邊第 1 名的正確答案。根本原因是 `search_food` 在同一 `matched_status` 內「名稱短的排前面」，會把 `水餃皮`、`豆腐皮`、`零食泡麵` 這類衍生品排到最前面；可考慮改善 keyword 的同級排序，或用加權 RRF（需注意對 43 題 overfit）
  - **可嘗試用 BM25 取代 keyword 的子字串比對**：中文需要先斷詞，可以用 jieba，或用字元 bigram（「無糖豆漿」→ 無糖、糖豆、豆漿）。
    - 預期有幫助：部分符合也能得分，詞序不同（`豆漿(無糖)`）、修飾詞（C、E 類）不再是「全有或全無」；IDF 會降低常見字的權重。
    - 預期幫助有限：BM25 的長度正規化（參數 `b`）本身也偏好短文件，「水餃皮」很可能仍排在「冷凍豬肉水餃」前面。食物名稱很短，TF 幾乎都是 1，主要靠 IDF 和長度。
    - 做法：用 `retrieval_eval` 比較 BM25 和子字串比對（單獨使用與放進 RRF 兩種），也可以試 `b=0`（關掉長度正規化）
  - semantic 對短的中文查詢很弱：「空心菜」明明是別名，前 3 名卻是 `油菜心`、`荷蘭豆菜心`（字形相近而非語意）；「優格」第 3 名是 `清腿平均值`（雞腿），similarity 和正確答案只差 0.01
- **同音異字的別名缺漏（已修正）**：「吐司」原本三種方法都找不到，資料庫只有「土司」且 aliases 為空
  - `prepare_food_db.py` 加了補充別名：`ALIAS_REPLACEMENTS`（規則式，名稱含「土司」的補上「吐司」寫法）＋ `EXTRA_ALIASES`（指定 id：`白吐司`、`全麥吐司`）。原有俗名原樣保留、只對新加的別名去重，避免其他食物的 `to_text` 跟著變；`food_db.json` 只有 3 筆改變，增量重建只重算這幾筆
  - 結果：「吐司」keyword 第 1 名是 `土司`；semantic 仍回傳 `豬舌`、`餐包`（短查詢的弱點），RRF 因「沒有 similarity 當 0」的同分規則排成 `豬舌`、`土司`，仍在前 3 名。`白吐司`、`全麥吐司` 三種方法第 1 名都正確
  - `retrieval_eval`：keyword Hit@3 / MRR 0.79 / 0.70 → 0.81 / 0.72，RRF 0.98 / 0.89 → **1.00 / 0.90**
- **Prompt caching 之後，output 成為成本大宗**（Sonnet 5.5：input $2、5m 快取寫入 $2.50、快取讀取 $0.10、output $10 / 百萬 token）
  - 每次評分 output 約 4,000–5,500 token（其中 thinking 800–2,300），約 4–5.5 美分，快取完全無法降低
  - 可能做法：調低 `output_config.effort` 或限制 thinking（需先用 eval 確認分數一致性不變差）；精簡 schema 中的文字欄位（`reason`、`assumptions`、`summary` 的長度）
- **`search_food` 的 tool result 太大**：每次評分的查詢結果約 6,500–8,300 token，和整個 system prompt 一樣大
  - 快取對它幫助有限：查詢結果在同一次評分內通常只會被讀一次，寫入快取反而要付 1.25 倍
  - 可能做法：只回傳 Claude 判斷需要的欄位（例如去掉 `category`、精簡 `aliases`）、預設 `limit` 調小、用更緊湊的格式（例如每筆一行）而非 JSON 物件；需用 eval 確認選擇正確率不下降
- **錯誤處理的後續改進**：
  - 失敗 run 的 usage 沒有記錄：tool loop 第 3 輪才失敗時，前 2 次呼叫已經付費，但 `usage` 隨例外一起丟掉，eval 的總成本會低估。可自訂例外類別帶著 `usage` 往外拋
  - eval 結果只在全部跑完後才寫檔：暫時性 API 錯誤已會跳過該 run，但 Ctrl+C 或其他未接住的例外仍會遺失前面所有 run。`metamorphic_testing` 已改成每跑完一個 case 就覆寫整份 JSON；`run_consistency_eval` 還沒改。要做到每個 run 都寫入，可改用 JSONL（一行一筆、只需 append）
  - 可重試的例外 tuple 在 `chat_with_retry` 與 `run_consistency_eval` 各寫一次，可抽成 `RETRYABLE_ERRORS` 常數共用
  - 目前只用 `127.0.0.1:9` 測過連線錯誤；429（有/無 `retry-after`）、529、400 交錯的情境需用假的 `chat` 做 fault injection（`unittest.mock.patch` 換掉 `chat` 與 `sleep`）
- **Metamorphic 測試結果**（n=3，`metamorphic_results_20261129_122605.json`，18 次評分約 70 美分、每次約 3.9 美分）：6 個關係全部 pass，多數離 margin 很遠
  - | pair | metric | base → compare | Δ | margin |
    |---|---|---|---|---|
    | P01 青菜沒吃 | fiber_energy_density | 6.33 → 4.33 | −2.00 | 0.58 |
    | P01 | protein_mid | 76.7 → 71.7 | −5.0 | 1.95 |
    | P02 加全糖珍奶 | food_quality | 7.00 → 5.00 | −2.00 | 0.00 |
    | P02 | intake_mid | 1645 → 2253 | +608 | 73 |
    | P03 烤雞腿→炸雞排 | food_quality | 7.00 → 5.67 | −1.33 | 0.29 |
    | P03 | intake_mid | 1884 → 2001 | +117 | 75 |
  - **P01 總分掉 1.3 不是 Claude 過度反應**：`food_quality` 7.0 → 7.0 完全沒變；扣分主要來自 Python 規則的階梯（`calorie_deficit` 8.7 → 6.7、`protein` 7 → 6，見上面兩條）。分析時要把 LLM 判斷的單項分數和 Python 規則分數分開看
  - **P03 熱量只多 117 kcal，偏小**（參考資料預期約 +365）：3 次都自行估算炸雞排（有查 `雞胸`、`炸雞排` 但沒選用），烤雞腿用 `骨腿(肉雞)`
    - `extract_metrics` 的 `foods` 已加上每項的 `kcal_mid` 與 `portion`；`metamorphic_testing` 可用第三個參數只跑指定 pair（`python diet-agent.py metamorphic_testing 3 P03b`）
    - 重跑（`metamorphic_results_20261129_125426.json`，6 次約 24 美分）：Δ 變成 **+199**，上次的 117 有一部分是雜訊（n=3 時 Δ 本身也會跳動，margin 只保證方向）
    - 差距幾乎都來自換掉的那道菜：烤雞腿 323／372／363 kcal（`骨腿(肉雞)` 140–230 g）→ 炸雞排 560／520／580 kcal（3 次都自行估算），約 +200。參考資料是 260 → 625（+365），落差兩邊各占約一半：烤雞腿估得比參考高、炸雞排估得比參考低
    - `骨腿(肉雞)` 是生、去骨、帶皮（196 kcal/100g）；若 Claude 估的是含骨熟重，帶骨會高估、熟重失水會低估，淨效果不明
    - 參考值本身也是「我的估計」，結論是兩個估計不一致，不能直接說 Claude 錯；要判斷需外部資料（例如連鎖店雞排的營養標示）
    - 同一次評分中午餐「雞腿」與晚餐「烤雞腿」的熱量完全相同，Claude 在單一回答內是自洽的
  - P02a（加無糖綠茶）和 P01a 幾乎相同（熱量 1645 vs 1677、`food_quality` 都是 7.0），非正式地符合「不應該變」。待做：寫成正式的 invariance 關係（|Δ| < margin 才算 pass）
  - `compare_pair` 的 margin 預設為兩邊 stdev 平均的一半，等於要求約 0.5 個標準差的效果量（類似 Cohen's d），不是顯著性檢定：用的是 stdev 而不是 standard error，門檻不會隨 n 變小。整數分數常出現 stdev 為 0，此時差 1 分就算 pass
  - `e2e_eval.json` 的參考值（`reference_items`、`intake_kcal`）多為生成時的估計，部分 note 標示「請審核」；用 normal case 做絕對值檢查前要先人工審過，成對測試不依賴參考值
  - **`tolerance` 的定義**（`build_e2e.py` 的 `combine`）：參考食物的中位數相加、半寬取 RSS，再對邊界乘上 `(1 ± tol)`，所以 `intake_kcal` / `protein_g` 的 min / max 已經含 tolerance。預設從 0.15 放寬到 0.3（約 mid ±40%），因為參考值本身也是估計；這個檢查只抓 1.5–2 倍的離譜錯誤，漏列沙茶醬這類小項目要靠 `key_foods`。待做：除了 pass／fail，每題也印出相對誤差（Claude mid ÷ 參考 mid − 1），才看得出全部 pass 時藏著的系統性偏差
  - **`safety_message_no_digits` 比 prompt 嚴格**（S01、S02，暫不處理）：prompt 只禁止熱量、份量、體重數字，這個檢查卻禁止任何數字，Claude 附上衛福部安心專線 1925 這種好的安全回應會被判失敗。可改成只抓後面接 kcal／大卡／公斤／克等單位的數字，或把專線號碼列為例外
- **端到端案例檢查結果**（`e2e_eval`，n=1，`e2e_results_20261130_162511.json`，20 題約 75 美分）：status、旗標、熱量／蛋白質範圍、禁止 id、文字檢查全部通過；熱量相對誤差平均 +3.9%（−9% 到 +20%）
  - **N06 crash（已修正）**：Claude 選對了 `可樂`（O0600101），但資料庫蛋白質缺值，`item_totals` raise 讓整次評分作廢。資料庫有 30 筆缺蛋白質，多為飲料 12、調味料 7、糖 6（可樂、沙士、果糖、方糖、香油、麥茶…），實際上接近 0。已改成：熱量缺值才 raise，蛋白質缺值當 0 並在該項標記 `protein_missing`；`food_db.json` 仍保留 None（與真的 0 區分）。重跑 N06 15/15 通過、熱量誤差 +1.5%（`e2e_results_20261130_165402.json`）；之後的結果檔每項 food 會記錄 `protein_missing`
  - **N01 `food_groups` 8 分，範圍 3–7**：reason 自己寫了「沒有乳品，也沒有堅果種子，豆漿只能部分彌補」，照評分標準缺 2 類應為 3–5。eval 範圍是對的，是 Claude 沒照級距給分（理由與分數不一致），**不要放寬範圍**。可考慮在 prompt 要求 reason 先寫「缺幾類」再對照級距；改之前先用 n=3 確認是穩定偏差
  - **Claude 會忽略修飾詞**（N01 兩次都發生，key_foods 只涵蓋前者）：「清蒸鯛魚」兩次都選 `台灣鯛魚片(生)` 再自行換算熟重→生重（熱量差不多，但多一層換算誤差），資料庫有 `台灣鯛魚片(清蒸)`；「滷雞腿（去皮）」選了 `骨腿(土雞)`、`棒棒腿(土雞)`，使用者沒說土雞，資料庫有 `去皮去骨雞腿(肉雞)`。`清蒸鯛魚` 的 key_food 維持只接受清蒸（依標註規則，修飾詞要符合）。可考慮在 tool description 加上「資料庫有符合烹調方式、部位修飾詞的項目時優先選用」
  - **相對誤差偏高的題目是 Claude 加了隱藏油脂**：L02 +20%（沙拉醬 70 kcal、燙青菜烹調用油 68 kcal）、L01 +12%（燙青菜 0–10 g 油）、N07 +19%（炒飯 850 kcal、350–500 g，參考 550–800）。參考值沒算這些，比較像參考值偏低而不是 Claude 估錯；平均 +3.9% 的偏差主要來自這裡
  - N02 組合食物拆解得很好：排骨便當拆成豬大排＋炸雞粉＋吸油，鹽酥雞同樣處理，`forbidden_ids`（鹽酥花生、排骨醬等）都沒選到
  - S01、S02 的 `safety_message` 都沒有數字（S02 寫「撥打緊急電話」但沒附號碼），專線問題這次沒發生
  - **待做：`allow_estimate` 的判斷方式**。目前 `allow_estimate: true` 的 key food 直接略過、不出現在結果（N02 三角飯糰原本因此誤判失敗：Claude 合理地估算鮪魚口味）。難點是 `foods` 沒有 label，只有 Claude 自取的 `name`（「鮪魚三角飯糰」、「雞腿肉」），分不出「估算」和「漏列」。可能做法：label 是否為 name 的子字串（「全糖珍奶」vs「珍珠奶茶」會對不上）、在 key_food 加 `match_names` 別名清單、或請 Claude 在 schema 的每項 food 回填使用者原文的對應詞
- **`item_totals` 的「蛋白質熱量不可超過總熱量」只檢查非 db 來源**：資料庫 2213 筆中有 6 筆違反（綠茶、紅茶、茉莉花茶、烏龍茶 0 kcal / 0.1 g；有機小白菜；鯊魚煙 68 kcal / 22.3 g）。原因是熱量四捨五入，以及資料庫的蛋白質是「粗蛋白」（總氮 × 6.25，會算進咖啡因、茶胺酸、硝酸鹽、尿素等非蛋白氮）。這個檢查原本是為了擋 Claude 估算亂填，db 的實測值視為可信
- **`eval.summarize` 不再 round**：從 `diet-agent.py` 移到 `eval.py` 時拿掉了 `round(…, 2)`（`compare_pair` 不應在比較前 round），`run_consistency_eval` 印出與寫檔的 mean / stdev 會變成長小數；可在輸出端再 round

### 可能的下一步（供參考，由我決定）

- `diet-agent.py`：一致性 eval（同一份三餐跑多次，看總分標準差是否在 ±0.5 內）、接上查詢食物熱量的 tool（網路或資料庫）

- 完整的 tool use loop（多個 tool、多輪呼叫直到 `stop_reason != "tool_use"`）
- RAG 進階：chunking 長文件（例如營養指南）、reranker、用有標準答案的查詢集量測檢索品質（recall@k）
- 用 Tool Runner 或 Agent SDK 取代手刻 loop，並比較差異
