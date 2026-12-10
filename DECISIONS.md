# diet-agent 設計決策紀錄

`diet_agent.py` 是減重營養師評分 agent：使用者描述一天的三餐，Claude 拆解食物、查台灣食品營養資料庫、估份量，Python 計算熱量／蛋白質與分數。

這份文件記錄**做過的重大決策、原因、證據與取捨**，方便日後回想或向別人說明。尚未處理的問題與待辦事項在 `TODO.md`。

主線：**模型不可靠的地方交給程式，程式不可靠的地方用 eval 量測。**

- 模型：`claude-sonnet-5-5`
- 主要檔案：`diet_core.py`（prompt、schema、tool loop、食物搜尋；CLI 與 API 共用的核心）、`diet_agent.py`（CLI 與 eval runner）、`scoring.py`（評分純函式）、`food_search.py`（關鍵字搜尋、RRF）、`eval.py`（`compare_pair`、`check_run`）、`build_food_index.py`（embedding 索引）、`prepare_food_db.py`（資料庫前處理）

---

## 1. 架構：LLM 判斷 + Python 計算

- **決策**：Claude 只負責拆解食物、估份量、給需要主觀判斷的分數（`food_quality`、`food_groups`、`fiber_energy_density`…）。熱量與蛋白質加總、BMR／TDEE、熱量赤字分數、蛋白質分數、加權總分全部由 Python 計算（`scoring.py`）。
- **原因**：LLM 算數不穩定；規則寫在 Python 才看得到、改得動、測得到。
- **輸出格式**：用 structured outputs（`output_config.format` + JSON schema）取代 prefill + stop sequences，由 API 保證格式。
- **判斷標準**：需要語意理解的交給模型；有明確公式的交給程式。

## 2. 不確定性的表示：範圍 + RSS

- **決策**：每項食物輸出份量的 min／max，而非單一數字。合併時中心直接相加，半寬用平方和開根號（RSS）；原本是直接加總 min／max。
- **原因**：直接加總會讓範圍隨項數線性變寬。
- **證據**：範例三餐（21 項）熱量範圍 1084–1987 → 1416–1654；中心不變，分數不受影響。
- **取捨**：RSS 假設各項誤差獨立、會互相抵消。若 Claude 系統性地高估份量（或使用者普遍低報），誤差同方向不會抵消，真實範圍介於 RSS 與直接加總之間。範圍偏窄時，依賴範圍上限的規則會比較容易觸發。

## 3. 安全提醒與分數脫鉤（BMR）

- **決策**：三個版本
  1. 攝取低於 BMR 時，總分上限 4
  2. 只把熱量面向壓到 2 分
  3. **完全不影響分數**，只輸出 `intake_below_bmr` flag（整個 `intake_kcal` 範圍都低於 BMR 才為 true），由前端顯示警示
- **證據**（一致性 eval，總分 stdev）：1.36 → 0.88 → 0.28。BMR 門檻落在熱量估算的分佈內，總分在 4 與 8.3 之間跳動；版本 2 因 RSS 讓範圍變窄、規則更容易觸發，仍有 0.88（`evals/results/diet_eval_results_tool_use_bmr_cap.json`）。
- **心得**：硬門檻放在有雜訊的估計值上，會把雜訊放大成分數跳動。熱量赤字分數本身已反映赤字過大，BMR 上限等於重複扣分。

## 4. 份量不明：先假設、標示不確定性

- **決策**：選 B，用一般份量假設直接評分，靠 `assumptions`、`confidence`、較寬的範圍標示不確定性。
- **取捨**：A（嚴格反問、回 `need_more_info`）較準但需要 multi-turn、體驗較差；C（只在影響大時反問）需要先定義「影響大」。

## 5. Tool use 與信任邊界

- **決策**：
  - Claude 透過 `search_food` 查台灣食品營養資料庫（2213 筆），在每項食物回填 `food_db_id`
  - Python 用 `food_db_id` 自己查營養數值，不採用 Claude 抄寫的數字
  - `food_db_id` 必須是這次 `search_food` 真的回傳過的（`returned_ids`），擋住捏造的 id
  - tool loop 最多 5 次 API 呼叫，最後一次強制 `tool_choice: none`，保證會收尾
- **信任邊界**：資料庫值可信；Claude 自行估算的值才驗證。
  - 「蛋白質熱量不可超過總熱量」只檢查非 db 來源。資料庫有 6 筆違反（綠茶、紅茶等 0 kcal／0.1 g；有機小白菜；鯊魚煙），原因是熱量四捨五入，以及資料庫的蛋白質是粗蛋白（總氮 × 6.25，會算進咖啡因、茶胺酸、硝酸鹽等非蛋白氮）。
- **缺值處理**：熱量缺值 raise；蛋白質缺值當 0 並在該項標記 `protein_missing`（`data/food_db.json` 仍保留 None，與真的 0 區分）。
  - 原因：缺蛋白質的 30 筆多為飲料、調味料、糖（可樂、沙士、果糖、香油…），實際接近 0；raise 會讓 Claude 選對食物時整次評分作廢（e2e 案例 N06）。

## 6. 檢索：子字串比對 → hybrid search（RRF）

- **原本**：關鍵字子字串比對，查詢必須是名稱或別名的子字串。`無糖豆漿` 查不到 `豆漿(無糖)`，10 次 eval 全部自行估算。
- **決策**：關鍵字比對與 Voyage `voyage-4` 語意搜尋各取前 20 筆，用 RRF（`k=60`）融合。改完後 10 次都選到 `豆漿(無糖)`；總分 8.27 ± 0.36 → 8.12 ± 0.30（n=10，前後還有其他改動，不足以斷定是檢索的功勞）。
- **證據**（`evals/retrieval_eval.json` 43 題人工標註，Hit@3 / MRR）：

  | 方法 | Hit@3 | MRR |
  |---|---|---|
  | keyword | 0.81 | 0.72 |
  | semantic | 0.91 | 0.83 |
  | RRF | **1.00** | **0.90** |

  兩者互補：keyword 輸在寫法不同、修飾詞、做法；semantic 輸在俗名、陷阱題、短查詢。只用語意搜尋時 `玉米粒罐頭` 被擠出前 5 名，RRF 後回到前 3 名。
- **細節決策**：
  - **RRF 同分決勝**：兩邊名次互換時分數完全相同，與 `k` 無關。原本由 dict 插入順序決定，等於隱藏的「keyword 優先」；改成比 `similarity`（沒有的當 0）。豆腐、泡麵修好，優格變差（三筆 similarity 差距只有 0.01）。MRR 0.88 → 0.89；同分決勝基本上是零和，重點是把「同分時信哪一邊」變成明確的選擇。副作用：只被 keyword 找到的項目同分時一定輸。
  - **文件表示法**：`to_text` 只用 name + aliases；拿掉 `description`，因為「取玉米粒」這類前處理文字會誤導檢索。
  - **增量索引**：`.npz` 存 id、`to_text` hash、model，只重算變動的項目，並能檢查索引是否過期。
  - **語意搜尋一定有結果**：「有結果」不再代表「查到了」，tool description 要求 Claude 逐筆確認。
  - **同音異字在資料層修**：「吐司」原本三種方法都找不到（資料庫只有「土司」）。`prepare_food_db.py` 加規則式 `ALIAS_REPLACEMENTS` 與指定 id 的 `EXTRA_ALIASES`；只對新加的別名去重，避免其他食物的 `to_text` 跟著變。`data/food_db.json` 只改 3 筆，增量重建只重算這幾筆。
- **標註紀律**：標準答案直接查 `data/food_db.json` 決定，不看檢索結果，避免讓答案配合系統（規則見 `.claude/rules/eval-labeling.md`）。

## 7. 成本

- **決策**：prompt caching（system 固定 breakpoint + 自動快取）；每次評分記錄 usage 並換算美分。
- **發現**：快取後 output 成為成本大宗。每次評分 output 約 4,000–5,500 token（含 thinking 800–2,300），約 4–5.5 美分，快取無法降低。
- **發現**：`search_food` 的結果每次約 6,500–8,300 token，通常只讀一次，寫入快取反而要付 1.25 倍。

## 8. 錯誤處理

- **決策**：手寫 `chat_with_retry`
  - 只重試暫時性錯誤：`RateLimitError`、`InternalServerError`、`APIConnectionError`、`APITimeoutError`；400 這類請求錯誤不重試
  - exponential backoff + jitter + 次數上限；429 優先用 `retry-after`
  - SDK 設 `max_retries=0`，避免兩層重試次數相乘（例如 3 × 5 = 15 次），在服務過載時加重負擔
  - eval 遇到暫時性錯誤時跳過該 run，不讓整個 eval 中斷
- **決策（2026-12-08）**：`/evaluate/stream` 的事件不符合 `StreamEvent` 時，依事件種類處理
  - `result` 不合格 → 串流結束在 `internal_error`：結果本身有錯，不能交給使用者
  - 進度事件（例如 `search_results` 的候選缺 `kcal`）不合格 → 跳過這個事件並留下 log，評分繼續
  - 理由：進度事件只是顯示用，不該因此讓使用者拿不到已經花錢算出來的評分
- **決策（2026-12-08）**：`search` 與 `search_results` 依 `tool_use_id` 配對，不依先後順序
  - 同一輪的多個 `search_food` 會先全部送出 `search`，執行完才送結果；失敗的 tool 不送結果
  - 依順序配對的話，前一個查詢失敗時，後一個查詢的候選會顯示在前一個查詢底下（mock `search_failed` 重現這個情境）
  - 做法和 Messages API 用 `tool_use_id` 配對 `tool_use` / `tool_result` 相同

## 9. 測試策略（分層）

| 層 | 測什麼 | 關鍵決策 |
|---|---|---|
| 單元測試（`pytest`） | `scoring.py`、`food_search.py`、`eval.py` | 純函式拆出來；`food_db_by_id` 改成參數注入；測邊界值；`match=` 確認觸發的是預期的例外 |
| 檢索 eval | Hit@k、MRR，依類別分析 | 人工標註，依方法 × 類別列表 |
| 一致性 eval | 同一輸入跑 n 次的總分 stdev | 目標 ±0.5；用來驗證 BMR 這類改動 |
| Metamorphic 測試 | 輸入改變時輸出的**方向** | 沒有真實熱量的 ground truth，所以測關係而非絕對值 |
| E2E 案例檢查 | 狀態、旗標、範圍、關鍵食物、禁止 id、文字 | 範圍寬（只抓 1.5–2 倍的離譜錯誤），另記相對誤差找系統性偏差 |

- **Metamorphic 的判定**：`compare_pair` 回傳 pass／fail／inconclusive。margin 預設為兩邊 stdev 平均的一半，等於要求約 0.5 個標準差的效果量（類似 Cohen's d），**不是顯著性檢定**：用的是 stdev 而非 standard error，門檻不隨 n 變小。正式做法可用 Welch's t-test。
- **E2E 的 tolerance**：參考食物的中位數相加、半寬取 RSS，再對邊界乘上 `(1 ± 0.3)`。從 0.15 放寬到 0.3，因為參考值本身也是估計。
- **結果逐 case 寫檔**：每跑完一個 case 就覆寫結果 JSON，中斷時不會遺失已付費的結果。
- **Metamorphic 結果**（n=3，`evals/results/metamorphic_results_20261129_122605.json`，18 次評分約 70 美分）：6 個方向關係全部 pass，多數離 margin 很遠

  | pair | metric | base → compare | Δ | margin |
  |---|---|---|---|---|
  | P01 青菜沒吃 | fiber_energy_density | 6.33 → 4.33 | −2.00 | 0.58 |
  | P01 | protein_mid | 76.7 → 71.7 | −5.0 | 1.95 |
  | P02 加全糖珍奶 | food_quality | 7.00 → 5.00 | −2.00 | 0.00 |
  | P02 | intake_mid | 1645 → 2253 | +608 | 73 |
  | P03 烤雞腿→炸雞排 | food_quality | 7.00 → 5.67 | −1.33 | 0.29 |
  | P03 | intake_mid | 1884 → 2001 | +117 | 75 |

- **E2E 結果**（20 題，n=1，`evals/results/e2e_results_20261130_162511.json`，約 75 美分）：狀態、旗標、熱量／蛋白質範圍、禁止 id、文字檢查全部通過；熱量相對誤差平均 +3.9%（−9% 到 +20%）
  - 組合食物拆解得好：N02 排骨便當拆成豬大排＋炸雞粉＋吸油，`forbidden_ids`（鹽酥花生、排骨醬等）都沒選到
  - N06 因可樂蛋白質缺值 crash，修正後重跑 15/15 通過、熱量誤差 +1.5%（`evals/results/e2e_results_20261130_165402.json`），見 §5

## 10. 分析紀律

- **LLM 分數與 Python 規則分數分開看**：P01（青菜沒吃）總分掉 1.3，但 Claude 的 `food_quality` 7.0 → 7.0 完全沒變；扣分來自 Python 的級距斷崖（`calorie_deficit` 8.7 → 6.7：熱量少了，赤字跨過級距）。不是 LLM 過度反應。
- **eval 失敗時先判斷錯的是誰**：
  - N01 `food_groups` 8 分（範圍 3–7）：reason 寫「缺乳品、堅果」，照標準應為 3–5。Claude 理由與分數不一致，**不放寬範圍**。
  - L02 熱量 +20%：Claude 算進沙拉醬與燙青菜的油，比較像參考值漏算，不是 Claude 估錯。
  - L01 +12%、N07 +19% 同理（燙青菜的油、炒飯份量）；平均 +3.9% 的偏差主要來自這裡。
- **參考值也只是估計**：P03（烤雞腿 → 炸雞排）重跑後熱量差 +199，參考 +365。烤雞腿 323–372 kcal（選 `骨腿(肉雞)`，生、去骨、帶皮，196 kcal/100g；若 Claude 估的是含骨熟重，帶骨會高估、熟重失水會低估，淨效果不明）→ 炸雞排 520–580 kcal（3 次都自行估算）；參考是 260 → 625。落差兩邊各占一半（烤雞腿估得比參考高、炸雞排估得比參考低），沒有外部資料（例如連鎖店營養標示）前不能說 Claude 錯。同一次評分中午餐「雞腿」與晚餐「烤雞腿」熱量相同，Claude 在單一回答內是自洽的。
- **n 小時 Δ 本身也會跳**：P03 第一次 +117、重跑 +199；margin 只保證方向。
- **紀錄要能診斷**：eval 結果記錄每項食物的 `kcal_mid`、`portion`、`food_db_id`，以及各面向的 `score_reasons`，才查得出上面這些原因。

---

## 已知限制（未處理，細節見 TODO.md）

- `calorie_score`、`protein_score` 是階梯式，估算接近門檻時分數會跳；可改成連續函數
- 蛋白質「平均分配」的分母含點心、飲料；跳過一餐一律判為未平均分配
- 資料庫候選有歧義時（玉米粒、南瓜），Claude 每次選的項目不同；Claude 也會忽略修飾詞（清蒸、去皮）
- `allow_estimate` 的關鍵食物檢查目前略過：`foods` 沒有記錄對應使用者原文的哪個詞
- output token 是成本大宗，尚未嘗試調低 effort 或精簡 schema
