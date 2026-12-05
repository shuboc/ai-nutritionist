import type { ProgressEvent } from "@/lib/types";

/**
 * 評分進行中的進度：把 evaluateStream 收到的 chat / search 事件依序列成步驟。
 *
 * 最後一個步驟是「進行中」（脈動的點），之前的都已完成（勾號）。
 * 每一輪呼叫 Claude 可能要 10–20 秒，這段時間沒有新事件，脈動讓使用者知道還在跑、不是當掉。
 */
export default function StreamProgress({ events }: { events: ProgressEvent[] }) {
  // 第一個事件到達前（連線中、或後端還在準備）也要有一個進行中的步驟
  const steps = events.length > 0 ? events : null;

  return (
    <div className="space-y-4">
      <ol className="space-y-3">
        {steps === null ? (
          <Step current>連線到評分服務…</Step>
        ) : (
          steps.map((event, i) => (
            <Step key={i} current={i === steps.length - 1}>
              <StepLabel event={event} />
            </Step>
          ))
        )}
      </ol>
      <p className="text-sm text-muted">通常需要 20–40 秒。</p>
    </div>
  );
}

function StepLabel({ event }: { event: ProgressEvent }) {
  if (event.type === "search") {
    return (
      <>
        查詢食物資料庫
        <span className="mt-1.5 flex flex-wrap gap-1.5">
          {event.queries.map((q) => (
            <span key={q} className="rounded-full bg-jade-soft px-2.5 py-0.5 text-sm text-jade">
              {q}
            </span>
          ))}
        </span>
      </>
    );
  }
  // chat：第 1 輪是讀懂輸入並決定要查什麼；之後的輪次是根據查詢結果分析（可能再查一次，或給出評分）
  return event.round === 1 ? "閱讀飲食內容，判斷要查哪些食物" : "根據查到的營養資料分析並評分";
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
