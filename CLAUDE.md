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

- 語言：主要是 Python（`anthropic` SDK + `python-dotenv`，用 uv 管理：`uv run pytest`、`uv add`），另有一個 TypeScript 範例 `practice/hello-agent.ts`；diet-agent 的前端在 `web/`（Next.js）。
- API key 放在 `.env`，**不要讀取、印出或提交 `.env` 的內容**。
- 早期的 Claude API 練習在 `practice/`，每個檔案是一個獨立的練習，直接用 `python practice/<file>.py` 執行。diet-agent 的程式在根目錄；食物資料庫在 `data/`，eval 資料集在 `evals/`，eval 結果在 `evals/results/`。
- 多數檔案共用類似的 helper：`add_user_message`、`add_assistant_message`、`chat`。

### 已完成的練習（大致學習順序）

| 檔案 | 練習主題 |
|------|----------|
| `practice/multi-turn.py` | 基本呼叫、multi-turn 對話（手動維護 `messages` history） |
| `practice/claude-api-client.py` | system prompt、temperature、streaming |
| `practice/my-jd-extractor.py` + `practice/dataset.json` | prefill + stop sequences 取得 JSON、prompt evaluation（model grading + 語法驗證） |
| `practice/tool-use.py` | Tool use：定義 tool schema、處理 `tool_use` / `tool_result` |
| `practice/hello-managed-agent.py` | Managed Agents（server 端託管的 agent） |
| `diet_core.py` + `diet_agent.py`（進行中） | 減重營養師評分：structured outputs、LLM 判斷 + Python 計算、tool use（`search_food`）、prompt caching、手刻 retry、RAG hybrid search（Voyage + RRF）、檢索品質量測（`retrieval_eval`）、單元測試（`pytest`）、一致性 eval、metamorphic 測試（`metamorphic_testing`）、端到端案例檢查（`e2e_eval`）。設計決策與 eval 結果見 **`DECISIONS.md`**。執行：`python diet_agent.py retrieval_eval`、`metamorphic_testing 3 [P03b]`、`e2e_eval 1 [N01,S01]`（結果寫入 `evals/results/metamorphic_results_*.json`、`evals/results/e2e_results_*.json`）；`uv run pytest` |
| `api.py` + `schema.py` + `web/`（進行中） | diet-agent 的薄全端：FastAPI `POST /evaluate`（request 驗證、例外對應 422/500/503）與 `POST /evaluate/stream`（SSE 進度事件 chat/search/search_results/result/error，`diet_core.evaluate_stream` 的事件；search_results 是資料庫候選（API 層只留顯示用欄位），在交給 Claude 前送出，和 search 依 `tool_use_id` 配對、tool 失敗時不送；進度事件不合格時跳過，result 不合格才轉成 error；串流開始後錯誤只能用 error 事件表達）、response model（依 `status` 的 discriminated union，同時過濾內部欄位）、OpenAPI → TypeScript 型別、Next.js 前端（串流進度與資料庫候選、分數卡、三種 status、BMR 警示、成本顯示；前端用 `evaluateStream`）。執行：`uv run fastapi dev` + `cd web && npm run dev`；網址加 `?mock=scored\|need_more_info\|safety_stop\|anthropic_error\|internal_error\|connection_lost\|search_failed` 用假的串流不花錢（`web/src/lib/mockStream.ts`，在 fetch 層造假，解析與錯誤處理走真正的程式碼）。**改了 request/response model 後要 `cd web && npm run gen:api`**（重新產生 `openapi.json` 與 `web/src/lib/api-types.ts`，`test_api.py` 的 snapshot 測試會檢查） |

### `diet_agent.py` 的待辦事項

**討論 diet-agent 的改進、挑下一步、或修改下列相關程式前，先讀 `TODO.md`**（細節、真實案例與可能做法都在那裡）。已做的決策與 eval 結果在 `DECISIONS.md`。標註規則在 `.claude/rules/eval-labeling.md`（讀寫 `evals/retrieval_eval.json`、`evals/e2e_eval.json`、`build_e2e.py` 時自動載入）。

- 份量不明的處理（A 反問／C 混合）、`single_meal` 模式
- 分數階梯：`calorie_score` 級距斷崖、`protein_score` 平均分配的分母與跳餐
- RSS 低估系統性偏差
- 資料庫候選有歧義、Claude 忽略修飾詞
- 檢索：RRF `k=60` 壓平名次、同分副作用、衍生品排前面、BM25、semantic 短查詢弱
- 成本：output token、`search_food` 結果太大
- 錯誤處理：失敗 run 的 usage、`run_consistency_eval` 逐筆寫檔、`RETRYABLE_ERRORS`、fault injection
- eval：invariance 關係、參考值待審、N01 `food_groups` 理由與分數不一致（**不要放寬範圍**）、`allow_estimate` 判斷方式、`safety_message_no_digits` 太嚴、`summarize` 輸出端 round

### 可能的下一步（供參考，由我決定）

**方向（2026-11-30）**：目標是對 AI agent 有基本概念。diet-agent 的 eval 已有可用的第一版，**先暫停優化 eval**（TODO.md 的項目多屬領域調校，學習報酬低、每輪 eval 要花錢），改學還沒碰過的 agent 概念。

**決定（2026-12-02）：先把 diet-agent 做成可展示的端到端作品**（前端介面 + 後端 API）。範圍控制在「薄全端」，重點放在 AI 產品才有的問題，一般 web 開發（登入、資料庫、複雜前端框架）盡量從簡：

- 串流進度：tool loop 的中間步驟（例如「正在查詢：雞腿…」）用 SSE 即時推到前端
- multi-turn 反問：後端保存對話狀態，Claude 可反問份量（對應 TODO.md 份量處理的 A／C 方案）
- 結構化輸出的呈現：分數卡、食物清單、`assumptions`；`intake_below_bmr` 的安全警示
- 成本與濫用：API key 只在後端、rate limit
- 技術選擇：後端 FastAPI；前端 React / Next.js；**本機執行＋README 放 demo 影片／截圖**，不部署公開網址（避免濫用與帳單風險）
- 階段：0 拆出可 import 的核心模組 → 1 最小 API（`POST /evaluate` 回傳 JSON）→ 2 最小前端（表單＋分數卡）→ 3 SSE 串流進度 → 4 multi-turn 反問 → 5 README 與 demo
- 進度（2026-12-05）：**階段 0–3 完成**（SSE 串流進度；Next.js rewrites 的 gzip 會攢住串流，後端以 `Cache-Control: no-transform` 解決，真實環境逐步送達尚待瀏覽器確認），下一步是階段 4 multi-turn 反問。前端分工：一般 UI 由 Claude 寫，AI 產品相關的部分（型別產生、API 錯誤處理、status 分支、安全警示、成本呈現）由我寫或由我決定
- `web/` 的 Next.js 版本較新，寫前端程式前先依 `web/AGENTS.md` 讀 `web/node_modules/next/dist/docs/` 的對應文件

其他主題（之後再決定）：

- **MCP**：把 `search_food` 包成 MCP server，接到 Claude Code／Claude Desktop 使用
- 用 Agent SDK 寫小 agent 連這個 MCP server，和手刻的 tool loop 比較
- 完整的 tool use loop（多個 tool、多輪呼叫直到 `stop_reason != "tool_use"`）
- RAG 進階：chunking 長文件（例如營養指南）、reranker
- 用 Tool Runner 或 Agent SDK 取代手刻 loop，並比較差異
