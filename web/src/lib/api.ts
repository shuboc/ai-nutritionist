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
      return "評分服務暫時忙碌，請稍等一分鐘再試。";
    case 500:
      return "評分時發生錯誤，請再試一次；如果一直失敗，可以換個方式描述飲食內容。";
    default:
      return `評分沒有完成，請再試一次（錯誤代碼 ${res.status}）。`;
  }
}
