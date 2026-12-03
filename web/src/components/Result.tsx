import type { EvaluationResponse } from "@/lib/types";
import ScoredView from "./ScoredView";
import UsageNote from "./UsageNote";

/**
 * 依 result.status 顯示不同的畫面。
 *
 * TODO(你)：目前只處理 scored，其他狀態先印出原始 JSON。補上：
 *   - need_more_info：顯示 clarifying_question（階段 4 才會做「回答後再送出」，現在先顯示問題即可）
 *   - safety_stop：顯示 safety_message，不顯示任何分數
 * 提示：TypeScript 會依 status 收窄型別；可以試試寫一個讓「漏處理某個 status」變成編譯錯誤的寫法。
 */
export default function Result({ result }: { result: EvaluationResponse }) {
  return (
    <div className="space-y-10">
      {result.status === "scored" ? (
        <ScoredView result={result} />
      ) : (
        <pre className="overflow-x-auto rounded-md bg-white p-4 text-xs">{JSON.stringify(result, null, 2)}</pre>
      )}
      <UsageNote usage={result.usage} />
    </div>
  );
}
