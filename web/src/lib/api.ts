import type { EvaluationRequest, EvaluationResponse } from "./types";
import mock from "@/mocks/mock_response.json";

/**
 * 送出評分請求。
 *
 * 目前是假的：等 0.8 秒後回傳 mock_response.json，讓畫面在不花錢的情況下開發。
 *
 * TODO(你)：換成真的 fetch("/api/evaluate", ...)（next.config.ts 的 rewrites 會轉給 FastAPI）。
 * 錯誤時 throw new Error(給使用者看的訊息)，page.tsx 會把 message 顯示出來。要處理：
 *   - 422：輸入不合理（後端驗證失敗）
 *   - 503：Anthropic API 暫時不可用，可以請使用者稍後再試
 *   - 500：後端錯誤
 *   - fetch 本身失敗：後端沒開、網路斷線
 */
export async function evaluate(body: EvaluationRequest): Promise<EvaluationResponse> {
  void body;
  await new Promise((resolve) => setTimeout(resolve, 800));
  return mock as unknown as EvaluationResponse;
}
