import type { EvaluationRequest, EvaluationResponse } from "./types";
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
 * 送出評分請求。
 *
 * 目前是假的：等 0.8 秒後回傳 ?mock= 指定的假資料（預設 scored），讓畫面在不花錢的情況下開發。
 *
 * TODO(你)：換成真的 fetch("/api/evaluate", ...)（next.config.ts 的 rewrites 會轉給 FastAPI）。
 * 錯誤時 throw new Error(給使用者看的訊息)，page.tsx 會把 message 顯示出來。要處理：
 *   - 422：輸入不合理（後端驗證失敗）
 *   - 503：Anthropic API 暫時不可用，可以請使用者稍後再試
 *   - 500：後端錯誤
 *   - fetch 本身失敗：後端沒開、網路斷線
 * 接上真的 API 後，可以保留「有 ?mock= 就用假資料」的分支，錄 demo 或改 UI 時仍然免費。
 */
export async function evaluate(body: EvaluationRequest): Promise<EvaluationResponse> {
  void body;
  const key = new URLSearchParams(window.location.search).get("mock") ?? "scored";
  const mock = MOCKS[key];
  if (!mock) throw new Error(`沒有名為「${key}」的假資料，可用的有：${Object.keys(MOCKS).join("、")}`);
  await new Promise((resolve) => setTimeout(resolve, 800));
  return mock as EvaluationResponse;
}
