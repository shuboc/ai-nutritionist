import type { ErrorCode, EvaluationRequest, EvaluationResponse, StreamEvent, ErrorEvent } from "./types";
import { mockStreamResponse } from "./mockStream";
import scored from "@/mocks/mock_response.json";
import needMoreInfo from "@/mocks/mock_response_need_more_info.json";
import safetyStop from "@/mocks/mock_response_safety_message.json";

// 開發用：網址加 ?mock=scored|need_more_info|safety_stop 切換假資料，不花錢
const MOCKS: Record<string, unknown> = {
  scored,
  need_more_info: needMoreInfo,
  safety_stop: safetyStop,
};

/**
 * 送出評分請求。網址有 ?mock= 時回傳假資料，否則呼叫 POST /api/evaluate
 * （next.config.ts 的 rewrites 會轉給 FastAPI）。
 *
 * 失敗時 throw Error(給使用者看的訊息)，page.tsx 會顯示 message。
 * 錯誤可能來自三層（Next.js 代理、FastAPI、Anthropic），status code 不足以分辨，見 errorMessage。
 */
export async function evaluate(body: EvaluationRequest): Promise<EvaluationResponse> {
  const key = new URLSearchParams(window.location.search).get("mock");
  if (key) {
    const mock = MOCKS[key];
    if (!mock) throw new Error(`沒有名為「${key}」的假資料，可用的有：${Object.keys(MOCKS).join("、")}`);
    await new Promise((resolve) => setTimeout(resolve, 800));
    return mock as EvaluationResponse;
  }

  let res: Response;
  try {
    res = await fetch("/api/evaluate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    // fetch 本身失敗（TypeError: Failed to fetch）：連 Next.js 都連不到，例如網路斷線或前端伺服器關了
    throw new Error("無法連線到伺服器，請確認網路連線後再試一次。");
  }

  if (!res.ok) throw new Error(errorMessage(res));

  // 型別由後端的 response model 保證（不符合契約時後端回 500，不會走到這裡）
  return (await res.json()) as EvaluationResponse;
}

// 給使用者看的錯誤訊息；evaluate 的 errorMessage 與 evaluateStream 共用，兩個 endpoint 同一種錯誤顯示一樣的字
const MSG_SERVER_ERROR = "評分時發生錯誤，請再試一次；如果一直失敗，可以換個方式描述飲食內容。";
const MSG_BUSY = "評分服務暫時忙碌，請稍等一分鐘再試。";
const MSG_CONNECTION_LOST = "評分途中與伺服器的連線中斷了，請確認網路連線後再試一次。";

/**
 * message 已經是給使用者看的訊息。evaluateStream 的 catch 用 instanceof 分辨：
 * 是 UserFacingError 就原樣往外丟；其他（onEvent 的 bug 等）是沒預期到的錯誤，記 log 後換成通用訊息
 */
class UserFacingError extends Error {}

/** 後端 error 事件的 code → 使用者訊息；對應 /evaluate 的 500 / 503 */
function streamErrorMessage(code: ErrorCode): string {
  switch (code) {
    case "internal_error":
      return MSG_SERVER_ERROR;
    case "anthropic_error":
      return MSG_BUSY;
    default: {
      // exhaustiveness check：後端新增 code 而這裡沒處理時，這行會編譯失敗
      const unhandled: never = code;
      return unhandled;
    }
  }
}

/**
 * 串流版的評分：呼叫 POST /api/evaluate/stream，每收到一個進度或結果事件就呼叫 onEvent。
 *
 * 約定（與後端一致）：最後一個事件一定是 result 或 error。
 * - 收到 result：交給 onEvent 後正常結束
 * - 收到 error、連線失敗、串流中斷、格式錯誤：throw Error(給使用者看的訊息)，和 evaluate 一樣由呼叫端的 catch 顯示
 * error 事件不會交給 onEvent，所以呼叫端只需要在一個地方處理錯誤。
 */
export async function evaluateStream(
  body: EvaluationRequest,
  onEvent: (event: Exclude<StreamEvent, ErrorEvent>) => void,
): Promise<void> {
  // 結束時（不論成功或失敗）abort：連線關閉後，後端的 generator 會收到 GeneratorExit，不再繼續呼叫 Claude
  const controller = new AbortController();

  // 開發用：網址加 ?mock=<情境> 時用假的串流，不花錢（情境見 mockStream.ts）
  const mockKey = new URLSearchParams(window.location.search).get("mock");

  let res: Response;
  if (mockKey) {
    res = mockStreamResponse(mockKey);
  } else {
    try {
      res = await fetch("/api/evaluate/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch {
      // fetch 本身失敗（TypeError: Failed to fetch）：連 Next.js 都連不到，例如網路斷線或前端伺服器關了
      throw new UserFacingError("無法連線到伺服器，請確認網路連線後再試一次。");
    }
  }

  // 422 等錯誤發生在串流開始之前，有真正的 status code，和 /evaluate 一樣處理
  if (!res.ok) throw new UserFacingError(errorMessage(res));
  if (!res.body) {
    console.error("evaluateStream: response 沒有 body", res);
    throw new UserFacingError(MSG_SERVER_ERROR);
  }

  // TextDecoderStream 處理 bytes 層的切斷（中文一個字 3 bytes，可能被切在兩個 chunk）；
  // buffer 處理事件層的切斷（一個 chunk 可能有半個或好幾個事件）
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let hasResult = false;

  try {
    while (true) {
      let chunk: ReadableStreamReadResult<string>;
      try {
        chunk = await reader.read();
      } catch (error) {
        // 串流讀到一半斷線：瀏覽器原生的錯誤訊息（例如 "network error"）不適合給使用者看
        console.error("evaluateStream: 讀取串流失敗", error);
        throw new UserFacingError(MSG_CONNECTION_LOST);
      }
      if (chunk.done) break;

      buffer += chunk.value;
      // SSE 事件之間以空行分隔；最後一段可能還不完整，留在 buffer 等下一個 chunk
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";

      for (const part of parts) {
        for (const line of part.split("\n")) {
          if (!line.startsWith("data: ")) continue;
          const event = parseEvent(line.slice("data: ".length));

          if (event.type === "error") {
            console.error("evaluateStream: 後端回報錯誤", event);
            throw new UserFacingError(streamErrorMessage(event.code));
          }
          if (event.type === "result") hasResult = true;
          onEvent(event);
        }
      }
    }
  } catch (error) {
    if (error instanceof UserFacingError) throw error;
    // 沒預期到的錯誤（例如 onEvent 裡的 bug）：留下 log 方便追查，使用者看到通用訊息
    console.error("evaluateStream: 非預期的錯誤", error);
    throw new UserFacingError(MSG_SERVER_ERROR);
  } finally {
    controller.abort();
  }

  if (!hasResult) {
    // 沒收到 result 也沒收到 error 就結束：proxy 逾時、後端程序中斷等，連線被切掉了
    console.error("evaluateStream: 串流結束但沒有收到 result", { remainingBuffer: buffer });
    throw new UserFacingError(MSG_CONNECTION_LOST);
  }
}

/** 解析一個 data: 行。後端送出前已用 TypeAdapter(StreamEvent) 驗證，所以 as 是安全的；解析失敗代表前後端約定被打破 */
function parseEvent(data: string): StreamEvent {
  try {
    return JSON.parse(data) as StreamEvent;
  } catch (error) {
    console.error("evaluateStream: 無法解析的事件", { data, error });
    throw new UserFacingError(MSG_SERVER_ERROR);
  }
}

function errorMessage(res: Response): string {
  // FastAPI 的錯誤一律是 JSON（{"detail": ...}）；Next.js 代理連不到後端或逾時時，回的是純文字 500。
  // 用 Content-Type 分辨「後端回了錯誤」和「根本沒到後端」
  const fromBackend = res.headers.get("content-type")?.includes("application/json") ?? false;

  if (!fromBackend) {
    return "評分服務沒有回應，可能尚未啟動或處理太久，請稍後再試。";
  }
  switch (res.status) {
    case 422:
      return "輸入的資料有誤，請檢查年齡、身高、體重是否正確，飲食內容不超過 500 字。";
    case 503:
      // 後端把 Anthropic 的 429 / 529 / 連線錯誤都轉成 503：屬於暫時性問題，可以重試
      return MSG_BUSY;
    case 500:
      return MSG_SERVER_ERROR;
    default:
      return `評分沒有完成，請再試一次（錯誤代碼 ${res.status}）。`;
  }
}
