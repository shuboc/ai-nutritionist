import type { ScoredResponse } from "@/lib/types";

/**
 * 攝取熱量低於基礎代謝率（BMR）時的安全警示。
 *
 * TODO(你)：result.intake_below_bmr 為 true 時顯示警示，否則 return null。
 * 要決定的事：警示寫什麼（不要嚇人，也不要只是一句「吃太少」）、要不要顯示數字、
 * 和總分的關係（分數可能不低，但使用者應該先看到這個警示）。
 * 顏色可以用 globals.css 裡的 chili / chili-soft。
 */
export default function BmrWarning({ result }: { result: ScoredResponse }) {
  void result;
  return null;
}
