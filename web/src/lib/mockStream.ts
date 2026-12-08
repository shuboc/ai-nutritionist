import scored from "@/mocks/mock_response.json";
import needMoreInfo from "@/mocks/mock_response_need_more_info.json";
import safetyStop from "@/mocks/mock_response_safety_message.json";

/**
 * 開發用：?mock= 時，evaluateStream 用這裡產生的假 Response 取代 fetch，不呼叫後端、不花錢。
 *
 * 在 fetch 這一層造假（而不是直接呼叫 onEvent），SSE 解析、error code 對應、斷線偵測都會走真正的程式碼。
 * 每個事件還會從中間切成兩個 chunk（可能切在中文字的 bytes 中間），順便演練 buffer 與 TextDecoderStream。
 */

const sse = (event: object) => `data: ${JSON.stringify(event)}\n\n`;
// FastAPI 在一段時間沒有事件時會送出 keep-alive 註解；解析器要能略過
const PING = ": ping\n\n";

const chat = (round: number) => sse({ type: "chat", round });
// 真實的 id 是 Messages API 的 tool_use block id（toolu_…），前端只用來配對 search 與 search_results
const search = (toolUseId: string, ...queries: string[]) => sse({ type: "search", tool_use_id: toolUseId, queries });
// 候選：[name, state, kcal, protein]，取自真實資料庫（food_db.json）
type Candidate = [string, string | null, number, number | null];
const searchResults = (toolUseId: string, groups: Record<string, Candidate[]>) =>
  sse({
    type: "search_results",
    tool_use_id: toolUseId,
    results: Object.entries(groups).map(([query, rows]) => ({
      query,
      results: rows.map(([name, state, kcal_per_100g, protein_g_per_100g]) => ({ name, state, kcal_per_100g, protein_g_per_100g })),
    })),
  });
const result = (data: object) => sse({ type: "result", data });

// scored 情境的候選清單，涵蓋前端要處理的情況：超過 3 筆（摺疊）、沒有候選、state / 蛋白質是 null、很長的 state
const SCORED_RESULTS = searchResults("toolu_1", {
  無糖希臘式優格: [
    ["全脂凝態發酵乳", "全脂(3.0-3.8%)凝態發酵乳(生乳,乳酸菌等)", 97, 3.1],
    ["脫脂凝態發酵乳(纖維強化)", "脫脂凝態發酵乳(脫脂生乳,蔗糖,果糖,寒天紅藻,明膠等)", 84, 4.1],
  ],
  藍莓: [["藍莓(台灣)", "冷藏盒裝", 51, 0.5]],
  雞胸肉: [
    ["去皮清肉(肉雞)", "生,雞胸部位", 117, 23.3],
    ["去皮清肉(土雞)", "生,雞胸部位", 121, 23.4],
  ],
  糙米飯: [
    ["糙秈米", "生", 352, 7.3],
    ["糙稉米平均值", "生", 355, 7.4],
    ["糙稉米(台稉9號)", "生", 355, 7.4],
    ["糙稉米(台中194)", "生,袋裝", 357, 6.6],
    ["糙米漿", "冷藏瓶裝(糙米,花生,水,蔗糖,芝麻,鹽,食用膠等)", 69, 1.3],
  ],
  小白菜: [
    ["珍珠小白菜", "生", 8, 1.5],
    ["小白菜(水耕)(1月取樣)", "生", 10, 1.5],
    ["小白菜(土植)(3月取樣)", "生", 11, 1.2],
    ["小白菜(有機)(1月取樣)", "生", 6, 1.8],
  ],
  豬肉絲: [],
  香油: [
    ["香油", null, 883, null],
    ["豬油", null, 890, 0],
  ],
});
const error = (code: string) => sse({ type: "error", code, detail: "mock error" });

// 每種情境是依序送出的 SSE 片段
const SCENARIOS: Record<string, string[]> = {
  // 成功：status 的三種分支
  scored: [
    chat(1),
    search("toolu_1", "無糖希臘式優格", "藍莓", "雞胸肉", "糙米飯", "小白菜", "豬肉絲", "香油"),
    SCORED_RESULTS,
    PING,
    chat(2),
    result(scored),
  ],
  need_more_info: [chat(1), result(needMoreInfo)],
  safety_stop: [chat(1), result(safetyStop)],
  // 失敗：後端回報的錯誤，以及沒有收到結束事件
  anthropic_error: [chat(1), error("anthropic_error")],
  internal_error: [chat(1), search("toolu_1", "雞腿便當"), chat(2), error("internal_error")],
  connection_lost: [chat(1), search("toolu_1", "雞腿便當")],
  // 第 1 輪的查詢失敗（例如 Voyage 斷線）：後端不送 search_results，Claude 收到 is_error 後重查。
  // 第 2 輪的結果要依 tool_use_id 配給第 2 輪的查詢，不能補進第 1 輪那個沒有結果的查詢
  search_failed: [
    chat(1),
    search("toolu_1", "茶葉蛋"),
    chat(2),
    search("toolu_2", "滷蛋"),
    searchResults("toolu_2", {
      滷蛋: [
        ["鵪鶉滷蛋", "熟,鵪鶉蛋製品,真空包裝(鵪鶉蛋,醬油,糖,鹽,調味料等)", 238, 16.2],
        ["滷蛋平均值", "熟,雞蛋製品", 184, 16.4],
      ],
    }),
    chat(3),
    result(scored),
  ],
};

const DELAY_MS = 2000;

export function mockStreamResponse(key: string): Response {
  const frames = SCENARIOS[key];
  if (!frames) {
    throw new Error(`沒有名為「${key}」的假資料，可用的有：${Object.keys(SCENARIOS).join("、")}`);
  }

  const encoder = new TextEncoder();
  const chunks = frames.flatMap((frame) => {
    const bytes = encoder.encode(frame);
    const mid = Math.floor(bytes.length / 2);
    return [bytes.slice(0, mid), bytes.slice(mid)];
  });

  let i = 0;
  const body = new ReadableStream<Uint8Array>({
    // pull：讀取端要下一段時才呼叫；evaluateStream abort 或讀完後就不再呼叫，計時器不會殘留
    async pull(controller) {
      if (i >= chunks.length) {
        controller.close();
        return;
      }
      // 每個事件的前半段前等一下，後半段立刻送出：畫面上是一個事件一個事件出現
      if (i % 2 === 0) await new Promise((resolve) => setTimeout(resolve, DELAY_MS));
      controller.enqueue(chunks[i++]);
    },
  });

  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}
