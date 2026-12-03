import type { Usage } from "@/lib/types";

/**
 * 顯示這次評分的成本（所有 status 都有 usage，反問也要花錢）。
 *
 * TODO(你)：決定要顯示哪些數字、怎麼說得讓非工程師看懂。
 * 例如 cost_cents（美分）要不要換成台幣？api_calls 代表什麼？
 * cache_read_input_tokens 能不能說明「prompt caching 省了多少」？
 */
export default function UsageNote({ usage }: { usage: Usage }) {
  void usage;
  return null;
}
