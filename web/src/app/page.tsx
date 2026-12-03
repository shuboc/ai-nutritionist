"use client";

import { useState } from "react";
import ProfileForm from "@/components/ProfileForm";
import Result from "@/components/Result";
import { evaluate } from "@/lib/api";
import type { EvaluationRequest, EvaluationResponse } from "@/lib/types";

export default function Home() {
  const [result, setResult] = useState<EvaluationResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(body: EvaluationRequest) {
    setLoading(true);
    setError(null);
    try {
      setResult(await evaluate(body));
    } catch (e) {
      setError(e instanceof Error ? e.message : "評分沒有完成，請再試一次。");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto grid max-w-6xl gap-x-12 gap-y-10 px-4 py-10 md:grid-cols-[minmax(0,21rem)_minmax(0,1fr)] md:px-8 md:py-14">
      <header className="md:col-span-2">
        <h1 className="font-hand text-4xl font-bold">今天吃得怎麼樣？</h1>
        <p className="mt-2 text-muted">寫下一整天的飲食，依你的身體數據與減重目標評分。</p>
      </header>

      <ProfileForm onSubmit={handleSubmit} loading={loading} />

      <section aria-live="polite" className="min-w-0">
        {error && (
          <p role="alert" className="rounded-md bg-chili-soft p-4 text-chili">
            {error}
          </p>
        )}
        {!error && loading && <p className="text-muted">正在查詢食物資料並評分，通常需要 20–40 秒。</p>}
        {!error && !loading && result && <Result result={result} />}
        {!error && !loading && !result && (
          <p className="text-muted">填好左邊的資料後按「開始評分」，結果會出現在這裡。</p>
        )}
      </section>
    </main>
  );
}
