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
const search = (...queries: string[]) => sse({ type: "search", queries });
const result = (data: object) => sse({ type: "result", data });
const error = (code: string) => sse({ type: "error", code, detail: "mock error" });

// 每種情境是依序送出的 SSE 片段
const SCENARIOS: Record<string, string[]> = {
  // 成功：status 的三種分支
  scored: [chat(1), search("無糖希臘式優格", "藍莓", "雞胸肉", "糙米飯", "小白菜", "豬肉絲"), PING, chat(2), result(scored)],
  need_more_info: [chat(1), result(needMoreInfo)],
  safety_stop: [chat(1), result(safetyStop)],
  // 失敗：後端回報的錯誤，以及沒有收到結束事件
  anthropic_error: [chat(1), error("anthropic_error")],
  internal_error: [chat(1), search("雞腿便當"), chat(2), error("internal_error")],
  connection_lost: [chat(1), search("雞腿便當")],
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
