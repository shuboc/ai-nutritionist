import type { Usage } from "@/lib/types";

/**
 * 顯示這次評分的成本（scored 與 need_more_info；safety_stop 刻意不顯示，見 Result.tsx）。
 *
 * 一行給一般使用者看（花了多少錢、呼叫幾次），展開後給想了解細節的人看 token 與快取。
 * 金額用美元：API 以美元計價，換成台幣要寫死匯率，數字會過期。
 */
export default function UsageNote({ usage }: { usage: Usage }) {
  const dollars = usage.cost_cents / 100;
  const totalInput = usage.input_tokens + usage.cache_creation_input_tokens + usage.cache_read_input_tokens;
  // 快取命中率：輸入裡有多少比例是從 prompt cache 讀的（讀快取的價格約是一般輸入的 1/10）
  const cacheHitRate = totalInput > 0 ? usage.cache_read_input_tokens / totalInput : 0;

  return (
    <details className="text-sm text-muted">
      <summary className="cursor-pointer">
        這次評分花費約 US${dollars.toFixed(3)}，呼叫 Claude {usage.api_calls} 次
      </summary>
      <dl className="mt-3 grid max-w-sm grid-cols-[1fr_auto] gap-x-6 gap-y-1">
        <dt>輸入（從快取讀取）</dt>
        <dd className="text-right tabular-nums">{usage.cache_read_input_tokens.toLocaleString()} tokens</dd>
        <dt>輸入（寫入快取）</dt>
        <dd className="text-right tabular-nums">{usage.cache_creation_input_tokens.toLocaleString()} tokens</dd>
        <dt>輸入（未使用快取）</dt>
        <dd className="text-right tabular-nums">{usage.input_tokens.toLocaleString()} tokens</dd>
        <dt>輸出</dt>
        <dd className="text-right tabular-nums">{usage.output_tokens.toLocaleString()} tokens</dd>
      </dl>
      <p className="mt-2">輸入內容有 {Math.round(cacheHitRate * 100)}% 來自 prompt cache。</p>
    </details>
  );
}
