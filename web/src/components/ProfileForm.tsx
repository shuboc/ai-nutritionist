"use client";

import { useState, type FormEvent } from "react";
import type { EvaluationRequest, Profile } from "@/lib/types";

const ACTIVITY_OPTIONS: { value: Profile["activity"]; label: string }[] = [
  { value: "sedentary", label: "久坐，幾乎不運動" },
  { value: "light", label: "輕度，每週運動 1–3 天" },
  { value: "moderate", label: "中度，每週運動 3–5 天" },
  { value: "active", label: "高度，每週運動 6–7 天" },
  { value: "very_active", label: "非常高，勞力工作或一天兩練" },
];

const MAX_MEALS_LENGTH = 500; // 和後端 EvaluationRequestBody.meals_text 的 max_length 一致

const EXAMPLE_MEALS = `早餐：無糖豆漿一杯、茶葉蛋兩顆
午餐：雞腿便當，飯吃一半
晚餐：燙青菜、滷豆腐、半碗糙米飯`;

type Props = {
  onSubmit: (body: EvaluationRequest) => void;
  loading: boolean;
};

export default function ProfileForm({ onSubmit, loading }: Props) {
  const [sex, setSex] = useState<Profile["sex"]>("male");
  const [age, setAge] = useState("37");
  const [height, setHeight] = useState("168");
  const [weight, setWeight] = useState("72");
  const [activity, setActivity] = useState<Profile["activity"]>("light");
  const [meals, setMeals] = useState(EXAMPLE_MEALS);

  const mealsTrimmed = meals.trim();

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    onSubmit({
      profile: { sex, age: Number(age), height: Number(height), weight: Number(weight), activity },
      meals_text: mealsTrimmed,
    });
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-6 md:sticky md:top-8 md:self-start">
      <fieldset>
        <legend className="mb-2 text-sm font-medium">性別</legend>
        <div className="grid grid-cols-2 overflow-hidden rounded-md border border-line">
          {(["male", "female"] as const).map((value) => (
            <label
              key={value}
              className="cursor-pointer py-2 text-center text-sm has-checked:bg-ink has-checked:text-rice has-focus-visible:outline-2 has-focus-visible:outline-jade"
            >
              <input
                type="radio"
                name="sex"
                value={value}
                checked={sex === value}
                onChange={() => setSex(value)}
                className="sr-only"
              />
              {value === "male" ? "男" : "女"}
            </label>
          ))}
        </div>
      </fieldset>

      <div className="grid grid-cols-3 gap-3">
        <NumberField label="年齡" unit="歲" value={age} onChange={setAge} min={1} max={130} step={1} />
        <NumberField label="身高" unit="cm" value={height} onChange={setHeight} min={101} max={250} />
        <NumberField label="體重" unit="kg" value={weight} onChange={setWeight} min={20} max={300} />
      </div>

      <label className="block">
        <span className="mb-2 block text-sm font-medium">活動量</span>
        <select
          value={activity}
          onChange={(e) => setActivity(e.target.value as Profile["activity"])}
          className="w-full rounded-md border border-line bg-white px-3 py-2 text-sm"
        >
          {ACTIVITY_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </label>

      <label className="block">
        <span className="mb-2 flex items-baseline justify-between text-sm">
          <span className="font-medium">今天吃了什麼</span>
          <span className={mealsTrimmed.length > MAX_MEALS_LENGTH ? "text-chili" : "text-muted"}>
            {mealsTrimmed.length} / {MAX_MEALS_LENGTH}
          </span>
        </span>
        <textarea
          value={meals}
          onChange={(e) => setMeals(e.target.value)}
          rows={8}
          required
          maxLength={MAX_MEALS_LENGTH + 50 /* 允許頭尾空白，實際以 trim 後的長度為準 */}
          className="w-full resize-y rounded-md border border-line bg-white px-3 py-2 leading-7"
        />
        <span className="mt-1 block text-xs text-muted">寫出份量（例如「飯半碗」「雞胸 100g」）會讓評分更準。</span>
      </label>

      <button
        type="submit"
        disabled={loading || mealsTrimmed.length === 0 || mealsTrimmed.length > MAX_MEALS_LENGTH}
        className="w-full rounded-md bg-jade py-3 font-medium text-white transition-colors hover:bg-ink disabled:cursor-not-allowed disabled:bg-muted"
      >
        {loading ? "評分中…" : "開始評分"}
      </button>
    </form>
  );
}

type NumberFieldProps = {
  label: string;
  unit: string;
  value: string;
  onChange: (v: string) => void;
  min: number;
  max: number;
  step?: number;
};

function NumberField({ label, unit, value, onChange, min, max, step = 0.1 }: NumberFieldProps) {
  return (
    <label className="block">
      <span className="mb-2 block text-sm font-medium">{label}</span>
      <span className="flex items-baseline rounded-md border border-line bg-white px-3 py-2 focus-within:outline-2 focus-within:outline-jade">
        <input
          type="number"
          inputMode="decimal"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          min={min}
          max={max}
          step={step}
          required
          className="w-full min-w-0 bg-transparent text-sm outline-none"
        />
        <span className="ml-1 text-xs text-muted">{unit}</span>
      </span>
    </label>
  );
}
