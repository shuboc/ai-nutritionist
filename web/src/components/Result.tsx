import type { EvaluationResponse } from "@/lib/types";
import ScoredView from "./ScoredView";
import UsageNote from "./UsageNote";

/** 依 result.status 顯示不同的畫面。 */
export default function Result({ result }: { result: EvaluationResponse }) {
  switch (result.status) {
    case "scored":
      return (
        <div className="space-y-10">
          <ScoredView result={result} />
          <UsageNote usage={result.usage} />
        </div>
      );

    case "need_more_info":
      return (
        <div className="space-y-10">
          <NeedMoreInfo question={result.clarifying_question} />
          <UsageNote usage={result.usage} />
        </div>
      );

    case "safety_stop":
      // 刻意不顯示成本：prompt 規定 safety_message 不得出現任何數字，畫面也不該在關心的話旁邊放花費
      return <SafetyStop message={result.safety_message} />;

    default: {
      // exhaustiveness check：三種 status 都處理了，這裡的 result 型別是 never。
      // 後端新增 status 並重新產生型別後，這一行會編譯失敗，提醒這裡要補。
      const unhandled: never = result;
      // 執行時仍可能走到這裡（前端型別沒更新就接到新 status）：不要讓整頁壞掉
      console.error("未處理的回應狀態", unhandled);
      return <p className="text-muted">目前無法顯示這次的結果，請重新整理後再試一次。</p>;
    }
  }
}

function NeedMoreInfo({ question }: { question: string }) {
  return (
    <section className="space-y-3 border-l-4 border-yolk pl-4">
      <h2 className="text-lg font-bold">還需要多一點資訊</h2>
      <p className="font-hand text-xl leading-8 whitespace-pre-line">{question}</p>
      <p className="text-sm text-muted">在「今天吃了什麼」補充後，再按一次「開始評分」。</p>
    </section>
  );
}

function SafetyStop({ message }: { message: string }) {
  return (
    <section className="max-w-prose space-y-4 rounded-xl bg-jade-soft p-6">
      <h2 className="text-lg font-bold">這次先不評分</h2>
      <p className="font-hand text-xl leading-9 whitespace-pre-line">{message}</p>
      <p className="text-sm leading-6 text-muted">
        想找人聊聊，可以撥打衛福部安心專線 <strong className="text-ink">1925</strong>，24 小時免付費。
      </p>
    </section>
  );
}
