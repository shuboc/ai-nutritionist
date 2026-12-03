import type { ScoredResponse } from "@/lib/types";

/**
 * 攝取熱量低於基礎代謝率（BMR）時的安全警示。
 *
 * 後端用「估算範圍的上限」比較（diet_core.postprocess：hi < bmr），連最多可能吃到的量都不夠，
 * 所以這裡可以說得肯定。放在總分前面：分數可能不低（例如蔬菜、蛋白質都很好），
 * 但使用者應該先看到這個提醒，而不是把「吃很少」當成減重做得好。
 */
export default function BmrWarning({ result }: { result: ScoredResponse }) {
  if (!result.intake_below_bmr) return null;

  return (
    <aside className="space-y-2 rounded-xl border border-chili/30 bg-chili-soft p-5">
      <h2 className="font-bold text-chili">今天吃的熱量，低於身體維持基本運作所需</h2>
      <p className="leading-7">
        就算以估算的上限來看，今天約 {result.intake_kcal.max} 大卡仍低於你的基礎代謝率（BMR，躺著不動也會消耗的熱量）。
        偶爾一天沒關係；如果經常這樣，容易流失肌肉、讓代謝變慢，反而更難瘦下來。
      </p>
      <p className="text-sm leading-6 text-muted">
        減重時建議每天至少吃到基礎代謝率，再靠活動量製造熱量缺口。若是醫師指示的飲食計畫，請以醫囑為準。
      </p>
    </aside>
  );
}
