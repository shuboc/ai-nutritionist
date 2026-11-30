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
| `diet-agent.py`（進行中） | 減重營養師評分：structured outputs、LLM 判斷 + Python 計算、tool use（`search_food`）、prompt caching、手刻 retry、RAG hybrid search（Voyage + RRF）、檢索品質量測（`retrieval_eval`）、單元測試（`pytest`）、一致性 eval、metamorphic 測試（`metamorphic_testing`）、端到端案例檢查（`e2e_eval`）。設計決策與 eval 結果見 **`DECISIONS.md`**。執行：`python diet-agent.py retrieval_eval`、`metamorphic_testing 3 [P03b]`、`e2e_eval 1 [N01,S01]`（結果寫入 `metamorphic_results_*.json`、`e2e_results_*.json`）；`python -m pytest` |

### `retrieval_eval.json` 標註規則

新增或修改 `answer_ids` 時依照以下規則；**如果我的標註違反規則，請提醒我**（並指出是哪一題、違反哪一條）：

- **使用者只寫出食物名稱、沒有修飾詞時，同一種食物的任何版本都算對；但會明顯改變熱量的版本不算。** 「明顯改變熱量」包括：加口味（例如草莓、蘆薈、花生）、加糖、脂肪含量不同（例如脫脂 vs 全脂）
  - 已依此規則判定：「優格」只算 `全脂凝態發酵乳`，脫脂、口味凝態發酵乳都不算；「豆花」只算 `傳統豆花(未加糖)`，`豆花(花生)` 不算
- 查詢詞有修飾詞時（無糖、去皮、半糖…），只有符合該修飾詞的項目算對
- 標註時**直接查 `food_db.json`**，不要看檢索結果再決定，避免讓標準答案去配合系統；不要因為某個方法找到了某一筆，就把它加進答案
- 每題的判斷理由寫在 `reason`，有爭議的取捨也要寫（例如為什麼某個相近項目不算）

### `diet-agent.py` 的 future improvements

已做的設計決策、原因與 eval 結果記在 `DECISIONS.md`；這裡只列尚未處理的問題。

- **份量不明時的處理**：目前採 B（見 `DECISIONS.md` §4）。之後可改成：
  - A. 嚴格反問：沒寫份量就回 `need_more_info`，需要 multi-turn 接回對話
  - C. 混合：只有份量對結果影響大時才問（例如飯量），其餘用預設值；需在 prompt 定義「影響大」的標準
- `single_meal` 模式：Python 端需跳過赤字計算與 BMR 上限（目前只有全日邏輯）
- **低於 BMR 的前端警示**：BMR 已不影響分數，只輸出 `intake_below_bmr` flag（背景見 `DECISIONS.md` §3）。待做：前端用這個 flag 顯示過度節食警示
- **`calorie_score` 的級距斷崖**：目前剩下的主要變異來源。赤字 623 得 8 分、626 得 6 分；觸發 BMR 的幾次赤字落在 701–744，離 750（6→4）也很近。每階 2 分 × 權重 0.30 ≈ 總分跳 0.6。可考慮改成連續函數（例如線性內插），與 `protein_score` 的階梯問題相同
  - metamorphic 測試的真實案例（P01）：午餐青菜沒吃，熱量 1677 → 1527，赤字變大跨過級距，`calorie_deficit` 8.7 → 6.7。**少吃青菜反而讓熱量分數變差**，照規則是對的（赤字超過理想範圍），但使用者會覺得反直覺
- **`protein_score` 的「平均分配」定義**（為了先做出 prototype、練習 tool use，暫不處理）：
  - 分母目前是全日總蛋白質（含 `others` 點心、飲料），喝一杯高蛋白飲反而會提高正餐的 20% 門檻；可考慮改用三正餐加總當分母
    - metamorphic 測試的真實案例（P03）：烤雞腿換成炸雞排，`protein_mid` 89.7 → 99.7 g（**變多**），`protein` 分數卻 10 → 8.7：晚餐蛋白質變多，早餐占全日比例跌破 20%，被判為未平均分配
  - 跳過一餐（例如 16:8 間歇性斷食）時一律判為未平均分配，最高 8 分，會系統性地扣這類使用者 0.4 總分
  - 分數在 `target_lo` 與 20% 門檻處是階梯式的（例如 7→10），蛋白質估算接近門檻時會跳動；先用 eval 量測 `protein` 的 stdev 再決定是否改成連續函數
- **RSS 會低估系統性偏差**（限制見 `DECISIONS.md` §2）。可能做法：在 RSS 之外加上一個「所有項目共同的偏差」項（例如總中心的固定百分比）；或用有真實熱量的資料（例如有營養標示的餐點）校正 Claude 的系統性偏差
- **資料庫候選有歧義時選擇不穩定**：使用者沒寫細節時，Claude 每次選的資料庫項目不同，tool description 的「選一般最常見的」無效（Claude 不知道哪個常見）。用 `analyze_eval.py` 觀察到：
  - 玉米粒：冷凍玉米粒 167 kcal（5 次）vs 玉米粒罐頭 83 kcal（4 次），熱量差 2 倍
  - 南瓜：栗子南瓜 79 kcal（7 次）vs 台灣南瓜 46 kcal（3 次）
  - 毛豆仁（冷凍 vs 生）、小白菜（取樣月份、水耕 vs 土植）、豬肉絲（後腿肉 vs 後腿瘦肉）差異小，影響不大
  - 影響：以 Poke 的份量估算每項約差 20–35 kcal，只占 `intake_mid` stdev（約 50）的一部分，主要變異仍來自份量估計
  - 改用 hybrid search 後（10 次 eval）：玉米粒變成冷凍 7／罐頭 1／自行估算 2；南瓜變成台灣南瓜 8／`南瓜平均值` 2（語意搜尋找到的，對有歧義的情況是合理的預設）。正確的候選已經查得到，問題是「該選哪一個」，檢索本身解決不了
  - 自行估算的 2 次玉米，候選裡應該有冷凍玉米粒，原因不明；eval 的 `foods` 沒有記錄 Claude 選擇或不選的理由，之後可以加上
  - 可能做法：在 `food_db.json` 為常見食物指定預設項目（例如加上 `default_for` 欄位或常用 alias）；或在 tool description 列出幾個常見食物的預設選擇；或把「有歧義」本身寫進 `assumptions`、放寬該項的範圍
- **Claude 會忽略修飾詞**（e2e N01 兩次都發生，key_foods 只涵蓋前者）：「清蒸鯛魚」兩次都選 `台灣鯛魚片(生)` 再自行換算熟重→生重（熱量差不多，但多一層換算誤差），資料庫有 `台灣鯛魚片(清蒸)`；「滷雞腿（去皮）」選了 `骨腿(土雞)`、`棒棒腿(土雞)`，使用者沒說土雞，資料庫有 `去皮去骨雞腿(肉雞)`。`清蒸鯛魚` 的 key_food 維持只接受清蒸（依標註規則，修飾詞要符合）。可考慮在 tool description 加上「資料庫有符合烹調方式、部位修飾詞的項目時優先選用」
- **檢索的剩餘問題**（量測結果與已做決策見 `DECISIONS.md` §6）：
  - RRF 的 `k=60` 會把名次差距壓平（查「里肌」時前 5 名分數相同），完全符合的 `name_full` 不保證排在前面
  - 同分規則「沒有 similarity 當 0」的副作用：只被 keyword 找到的項目在同分時一定輸（「豆花」的 `傳統豆花(未加糖)` 與只被 semantic 找到的 `黃豆芽` 同分，排在後面；「吐司」RRF 排成 `豬舌`、`土司`）
  - **非同分的 RRF 退步**（水餃、小黃瓜）：keyword 第 1 名是錯的（`水餃皮`、`醃漬花胡瓜`），semantic 也把它排在前面，兩邊都給分就贏過只有一邊第 1 名的正確答案。根本原因是 `search_food` 在同一 `matched_status` 內「名稱短的排前面」，會把 `水餃皮`、`豆腐皮`、`零食泡麵` 這類衍生品排到最前面；可考慮改善 keyword 的同級排序，或用加權 RRF（需注意對 43 題 overfit）
  - **可嘗試用 BM25 取代 keyword 的子字串比對**：中文需要先斷詞，可以用 jieba，或用字元 bigram（「無糖豆漿」→ 無糖、糖豆、豆漿）。
    - 預期有幫助：部分符合也能得分，詞序不同（`豆漿(無糖)`）、修飾詞（C、E 類）不再是「全有或全無」；IDF 會降低常見字的權重。
    - 預期幫助有限：BM25 的長度正規化（參數 `b`）本身也偏好短文件，「水餃皮」很可能仍排在「冷凍豬肉水餃」前面。食物名稱很短，TF 幾乎都是 1，主要靠 IDF 和長度。
    - 做法：用 `retrieval_eval` 比較 BM25 和子字串比對（單獨使用與放進 RRF 兩種），也可以試 `b=0`（關掉長度正規化）
  - semantic 對短的中文查詢很弱：「空心菜」明明是別名，前 3 名卻是 `油菜心`、`荷蘭豆菜心`（字形相近而非語意）；「優格」第 3 名是 `清腿平均值`（雞腿），similarity 和正確答案只差 0.01；「吐司」回傳 `豬舌`、`餐包`
- **output 是成本大宗**（Sonnet 5.5：input $2、5m 快取寫入 $2.50、快取讀取 $0.10、output $10 / 百萬 token；數字見 `DECISIONS.md` §7）
  - 可能做法：調低 `output_config.effort` 或限制 thinking（需先用 eval 確認分數一致性不變差）；精簡 schema 中的文字欄位（`reason`、`assumptions`、`summary` 的長度）
- **`search_food` 的 tool result 太大**（約 6,500–8,300 token，和整個 system prompt 一樣大，快取幫助有限）
  - 可能做法：只回傳 Claude 判斷需要的欄位（例如去掉 `category`、精簡 `aliases`）、預設 `limit` 調小、用更緊湊的格式（例如每筆一行）而非 JSON 物件；需用 eval 確認選擇正確率不下降
- **錯誤處理的後續改進**：
  - 失敗 run 的 usage 沒有記錄：tool loop 第 3 輪才失敗時，前 2 次呼叫已經付費，但 `usage` 隨例外一起丟掉，eval 的總成本會低估。可自訂例外類別帶著 `usage` 往外拋
  - `run_consistency_eval` 只在全部跑完後才寫檔，Ctrl+C 或未接住的例外會遺失前面所有 run（`metamorphic_testing`、`e2e_eval` 已改成每個 case 寫檔）。要做到每個 run 都寫入，可改用 JSONL（一行一筆、只需 append）
  - 可重試的例外 tuple 在 `chat_with_retry` 與 `run_consistency_eval` 各寫一次，可抽成 `RETRYABLE_ERRORS` 常數共用
  - 目前只用 `127.0.0.1:9` 測過連線錯誤；429（有/無 `retry-after`）、529、400 交錯的情境需用假的 `chat` 做 fault injection（`unittest.mock.patch` 換掉 `chat` 與 `sleep`）
- **Metamorphic 測試的待做**（結果與分析見 `DECISIONS.md` §9、§10）：
  - P02a（加無糖綠茶）和 P01a 幾乎相同（熱量 1645 vs 1677、`food_quality` 都是 7.0），非正式地符合「不應該變」。待做：寫成正式的 invariance 關係（|Δ| < margin 才算 pass）
  - 整數分數常出現 stdev 為 0，此時 margin 為 0、差 1 分就算 pass
- **E2E 案例檢查的待做**（結果見 `DECISIONS.md` §9、§10）：
  - `e2e_eval.json` 的參考值（`reference_items`、`intake_kcal`）多為生成時的估計，部分 note 標示「請審核」；用 normal case 做絕對值檢查前要先人工審過，成對測試不依賴參考值
  - 範圍檢查（tolerance 0.3）只抓 1.5–2 倍的離譜錯誤，漏列沙茶醬這類小項目要靠 `key_foods`
  - **N01 `food_groups` 8 分，範圍 3–7**：reason 自己寫了「沒有乳品，也沒有堅果種子，豆漿只能部分彌補」，照評分標準缺 2 類應為 3–5。是 Claude 沒照級距給分（理由與分數不一致），**不要放寬範圍**。可考慮在 prompt 要求 reason 先寫「缺幾類」再對照級距；改之前先用 n=3 確認是穩定偏差
  - **`allow_estimate` 的判斷方式**：目前 `allow_estimate: true` 的 key food 直接略過、不出現在結果（N02 三角飯糰原本因此誤判失敗：Claude 合理地估算鮪魚口味）。難點是 `foods` 沒有 label，只有 Claude 自取的 `name`（「鮪魚三角飯糰」、「雞腿肉」），分不出「估算」和「漏列」。可能做法：label 是否為 name 的子字串（「全糖珍奶」vs「珍珠奶茶」會對不上）、在 key_food 加 `match_names` 別名清單、或請 Claude 在 schema 的每項 food 回填使用者原文的對應詞
  - **`safety_message_no_digits` 比 prompt 嚴格**（S01、S02，暫不處理；這次兩題都沒有數字）：prompt 只禁止熱量、份量、體重數字，這個檢查卻禁止任何數字，Claude 附上衛福部安心專線 1925 這種好的安全回應會被判失敗。可改成只抓後面接 kcal／大卡／公斤／克等單位的數字，或把專線號碼列為例外
- **`eval.summarize` 不再 round**：從 `diet-agent.py` 移到 `eval.py` 時拿掉了 `round(…, 2)`（`compare_pair` 不應在比較前 round），`run_consistency_eval` 印出與寫檔的 mean / stdev 會變成長小數；可在輸出端再 round

### 可能的下一步（供參考，由我決定）

- 完整的 tool use loop（多個 tool、多輪呼叫直到 `stop_reason != "tool_use"`）
- RAG 進階：chunking 長文件（例如營養指南）、reranker
- 用 Tool Runner 或 Agent SDK 取代手刻 loop，並比較差異
