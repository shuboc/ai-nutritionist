import type { ProgressEvent, SearchCandidate, SearchResultGroup } from "@/lib/types";

/**
 * 評分進行中的進度：把 evaluateStream 收到的事件依序列成步驟。
 *
 * 最後一個步驟是「進行中」（脈動的點），之前的都已完成（勾號）。
 * 每一輪呼叫 Claude 可能要 10–20 秒，這段時間沒有新事件，脈動讓使用者知道還在跑、不是當掉。
 */
export default function StreamProgress({ events }: { events: ProgressEvent[] }) {
  const steps = toSteps(events);

  return (
    <div className="space-y-4">
      <ol className="space-y-3">
        {steps.length === 0 ? (
          // 第一個事件到達前（連線中、或後端還在準備）也要有一個進行中的步驟
          <Step current>連線到評分服務…</Step>
        ) : (
          steps.map((step, i) => (
            <Step key={i} current={i === steps.length - 1}>
              <StepLabel step={step} />
            </Step>
          ))
        )}
      </ol>
      <p className="text-sm text-muted">通常需要 20–40 秒。</p>
    </div>
  );
}

type ProgressStep =
  | { kind: "chat"; round: number }
  | { kind: "search"; toolUseId: string; queries: string[]; results: SearchResultGroup[] | null };

/**
 * search_results 不是獨立的步驟，而是依 tool_use_id 補進對應的 search 步驟。
 *
 * 不能依先後順序配對：同一輪的多個 search 會先全部送出、tool 執行完才送結果，
 * 而且失敗的 tool 不送結果，依順序配對會把 B 的候選放到 A 底下。沒有結果的 search 只顯示查詢字串。
 */
function toSteps(events: ProgressEvent[]): ProgressStep[] {
  const steps: ProgressStep[] = [];
  for (const event of events) {
    if (event.type === "chat") {
      steps.push({ kind: "chat", round: event.round });
    } else if (event.type === "search") {
      steps.push({ kind: "search", toolUseId: event.tool_use_id, queries: event.queries, results: null });
    } else {
      const search = steps.find((s) => s.kind === "search" && s.toolUseId === event.tool_use_id);
      if (search?.kind === "search") search.results = event.results;
    }
  }
  return steps;
}

function StepLabel({ step }: { step: ProgressStep }) {
  if (step.kind === "chat") {
    // 第 1 輪是讀懂輸入並決定要查什麼；之後的輪次是根據查詢結果分析（可能再查一次，或給出評分）
    return step.round === 1 ? "閱讀飲食內容，判斷要查哪些食物" : "根據查到的營養資料分析並評分";
  }

  // 結果還沒到：只顯示查詢字串
  if (step.results === null) {
    return (
      <>
        查詢食物資料庫
        <span className="mt-1.5 flex flex-wrap gap-1.5">
          {step.queries.map((q, i) => (
            <QueryChip key={i}>{q}</QueryChip>
          ))}
        </span>
      </>
    );
  }

  return (
    <>
      <span>
        查詢食物資料庫
        <span className="ml-2 text-xs text-muted">資料庫候選・每 100 g</span>
      </span>
      <span className="mt-2 flex flex-col gap-3">
        {step.results.map((group, i) => (
          <QueryResults key={i} group={group} />
        ))}
      </span>
    </>
  );
}

// 預設顯示的候選數；其餘收進 <details>，避免 15 個 query × 10 筆把畫面撐開
const VISIBLE_CANDIDATES = 3;

function QueryResults({ group }: { group: SearchResultGroup }) {
  const visible = group.results.slice(0, VISIBLE_CANDIDATES);
  const hidden = group.results.slice(VISIBLE_CANDIDATES);

  return (
    <span className="flex flex-col gap-1">
      <span>
        <QueryChip>{group.query}</QueryChip>
      </span>
      {group.results.length === 0 ? (
        <span className="pl-1 text-sm">資料庫沒有符合的項目</span>
      ) : (
        <>
          <CandidateList candidates={visible} />
          {hidden.length > 0 && (
            <details className="pl-1 text-sm">
              <summary className="cursor-pointer text-jade">另外 {hidden.length} 筆</summary>
              <CandidateList candidates={hidden} />
            </details>
          )}
        </>
      )}
    </span>
  );
}

function CandidateList({ candidates }: { candidates: SearchCandidate[] }) {
  return (
    <ul className="space-y-0.5 pl-1 text-sm">
      {candidates.map((c, i) => (
        <li key={i}>
          {c.name}
          {c.state !== null && <span className="text-muted">（{c.state}）</span>}
          <span className="whitespace-nowrap tabular-nums">
            {" · "}
            {Math.round(c.kcal_per_100g)} kcal
            {" · "}
            蛋白質 {c.protein_g_per_100g === null ? "—" : `${c.protein_g_per_100g.toFixed(1)} g`}
          </span>
        </li>
      ))}
    </ul>
  );
}

function QueryChip({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full bg-jade-soft px-2.5 py-0.5 text-sm text-jade">{children}</span>;
}

function Step({ current, children }: { current: boolean; children: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span aria-hidden className="mt-1.5 flex size-3 shrink-0 items-center justify-center">
        {current ? (
          <span className="size-2.5 rounded-full bg-yolk motion-safe:animate-pulse" />
        ) : (
          <svg viewBox="0 0 12 12" className="size-3 text-jade">
            <path d="M2 6.5 4.8 9 10 3" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </span>
      <span className={current ? "flex flex-col" : "flex flex-col text-muted"}>
        {children}
        {current && <span className="sr-only">（進行中）</span>}
      </span>
    </li>
  );
}
