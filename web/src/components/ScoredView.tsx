import type { FoodItem, Range, ScoredResponse } from "@/lib/types";
import BmrWarning from "./BmrWarning";

// 權重與 diet_core.py 的 WEIGHTS 一致；後端改了這裡也要改（之後可以考慮由 API 回傳）
const DIMENSIONS = [
  { key: "calorie_deficit", label: "熱量赤字", weight: 30 },
  { key: "protein", label: "蛋白質", weight: 20 },
  { key: "food_groups", label: "六大類均衡", weight: 15 },
  { key: "fiber_energy_density", label: "蔬菜與纖維", weight: 15 },
  { key: "food_quality", label: "食物品質", weight: 10 },
  { key: "sustainability", label: "能否持續", weight: 10 },
] as const;

const MEALS = [
  { key: "breakfast", label: "早餐" },
  { key: "lunch", label: "午餐" },
  { key: "dinner", label: "晚餐" },
  { key: "others", label: "點心與其他" },
] as const;

const CONFIDENCE_LABEL = { high: "高", medium: "中", low: "低" } as const;

function fmtRange({ min, max }: Range, digits = 0) {
  const a = min.toFixed(digits);
  const b = max.toFixed(digits);
  return a === b ? a : `${a}–${b}`;
}

function fmtPortion(f: FoodItem) {
  if (f.portion_g) return `${fmtRange(f.portion_g)} g`;
  if (f.portion_count && f.portion_unit) return `${fmtRange(f.portion_count, 1)} ${f.portion_unit}`;
  return null;
}

export default function ScoredView({ result }: { result: ScoredResponse }) {
  const dims = DIMENSIONS.map((d) => {
    if (d.key === "calorie_deficit") {
      return { ...d, score: result.calorie_deficit_score, reason: `一天攝取約 ${fmtRange(result.intake_kcal)} 大卡。` };
    }
    if (d.key === "protein") {
      const reason = result.protein_restricted
        ? "需要限制蛋白質攝取，這一項不評分，請依醫師建議。"
        : `一天約 ${fmtRange(result.protein_g)} g。`;
      return { ...d, score: result.protein_score, reason };
    }
    return { ...d, ...result.scores[d.key] };
  });

  return (
    <article className="space-y-12">
      {/* 安全警示放在總分前面：分數可能不低，但要先看到這個 */}
      <BmrWarning result={result} />

      {/* 總分：像營養師的手寫批改 */}
      <div className="grid items-end gap-6 sm:grid-cols-[auto_1fr]">
        <p className="font-hand leading-none text-jade">
          <span className="text-8xl font-bold">{result.total.toFixed(1)}</span>
          <span className="ml-1 text-2xl text-muted">/ 10</span>
        </p>
        <div className="space-y-2 pb-2">
          <p className="font-hand text-xl leading-8">{result.summary}</p>
          <p className="text-sm text-muted">
            熱量 {fmtRange(result.intake_kcal)} 大卡，蛋白質 {fmtRange(result.protein_g)} g，估算可信度
            {CONFIDENCE_LABEL[result.confidence]}
          </p>
        </div>
      </div>

      {/* 六個面向 */}
      <section>
        <h2 className="mb-4 text-lg font-bold">各面向分數</h2>
        <ul className="divide-y divide-line border-y border-line">
          {dims.map((d) => (
            <li key={d.key} className="grid gap-x-4 gap-y-1 py-3 sm:grid-cols-[8rem_1fr_2.5rem]">
              <span className="font-medium">
                {d.label}
                <span className="ml-2 text-xs text-muted">佔 {d.weight}%</span>
              </span>
              <span className="flex items-center" aria-hidden>
                <span className="h-2 w-full overflow-hidden rounded-full bg-jade-soft">
                  <span className="block h-full rounded-full bg-jade" style={{ width: `${(d.score ?? 0) * 10}%` }} />
                </span>
              </span>
              <span className="text-right font-hand text-xl leading-none sm:row-start-1 sm:col-start-3">
                {d.score ?? "—"}
              </span>
              <p className="text-sm leading-6 text-muted sm:col-span-3">{d.reason}</p>
            </li>
          ))}
        </ul>
      </section>

      {/* 便當盒：依餐別分格 */}
      <section>
        <h2 className="mb-4 text-lg font-bold">吃了哪些食物</h2>
        <div className="grid overflow-hidden rounded-xl border-2 border-ink sm:grid-cols-2">
          {MEALS.map((m, i) => {
            const foods = result.foods.filter((f) => f.meal === m.key);
            return (
              <div
                key={m.key}
                className={[
                  "p-4",
                  i > 0 ? "border-t border-ink" : "",
                  i === 1 ? "sm:border-t-0" : "",
                  i % 2 === 1 ? "sm:border-l" : "",
                ].join(" ")}
              >
                <h3 className="mb-2 flex items-baseline justify-between">
                  <span className="font-hand text-lg font-bold">{m.label}</span>
                  <span className="text-xs text-muted">蛋白質 {result.protein_by_meal[m.key].toFixed(0)} g</span>
                </h3>
                {foods.length === 0 ? (
                  <p className="text-sm text-muted">沒有記錄</p>
                ) : (
                  <ul className="space-y-1 text-sm">
                    {foods.map((f, j) => (
                      <li key={j} className="flex items-baseline justify-between gap-3">
                        <span>
                          {f.name}
                          {f.confidence === "low" && (
                            <span className="ml-1 text-xs text-yolk" title="份量或營養素不確定">
                              （不確定）
                            </span>
                          )}
                        </span>
                        <span className="shrink-0 text-xs text-muted">
                          {fmtPortion(f)}
                          {f.source === "estimate" && "，估算"}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>
      </section>

      {/* 優點與建議 */}
      <section className="grid gap-8 sm:grid-cols-2">
        <div>
          <h2 className="mb-3 text-lg font-bold">做得好的地方</h2>
          <ul className="list-disc space-y-2 pl-5 leading-7">
            {result.strengths.map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
        <div>
          <h2 className="mb-3 text-lg font-bold">可以這樣調整</h2>
          <ol className="space-y-4">
            {result.improvements.map((imp, i) => (
              <li key={i} className="border-l-4 border-yolk pl-3">
                <p className="leading-7">{imp.action}</p>
                <p className="mt-1 text-sm text-muted">{imp.expected_effect}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {result.assumptions.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">評分時做的假設（{result.assumptions.length} 項）</summary>
          <ul className="mt-3 list-disc space-y-1 pl-5 leading-6 text-muted">
            {result.assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}
