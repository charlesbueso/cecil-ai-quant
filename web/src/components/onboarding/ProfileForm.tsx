"use client";

import { useApp } from "../AppProvider";
import { ONB, PROFILE_QUESTIONS } from "./copy";

/** Tappable investor-profile questions + currency. Controlled by the parent. */
export function ProfileForm({
  answers,
  onChange,
  currency,
  onCurrency,
}: {
  answers: Record<string, string[]>;
  onChange: (key: string, codes: string[]) => void;
  currency: "MXN" | "USD";
  onCurrency: (c: "MXN" | "USD") => void;
}) {
  const { lang } = useApp();
  const c = ONB[lang];
  const chip = (active: boolean) =>
    `touch-target rounded-full border-2 border-line px-3.5 py-1.5 text-sm font-semibold transition-colors ${
      active ? "bg-yellow text-[#1b1714] shadow-[2px_2px_0_var(--line)]" : "bg-surface hover:bg-surface-2"
    }`;
  return (
    <div className="space-y-5">
      {PROFILE_QUESTIONS.map((q) => (
        <fieldset key={q.key}>
          <legend className="mb-2 font-semibold">
            {q.label[lang]}
            {q.multi ? <span className="ml-2 text-xs font-normal text-muted">· {c.pickMany}</span> : null}
          </legend>
          <div className="flex flex-wrap gap-2">
            {q.options.map((o) => {
              const current = answers[q.key] ?? [];
              const on = current.includes(o.code);
              const toggle = () => {
                if (!q.multi) return onChange(q.key, on ? [] : [o.code]);
                onChange(q.key, on ? current.filter((x) => x !== o.code) : [...current, o.code]);
              };
              return (
                <button type="button" key={o.code} aria-pressed={on} onClick={toggle} className={chip(on)}>
                  {o.label[lang]}
                </button>
              );
            })}
          </div>
        </fieldset>
      ))}
      <fieldset>
        <legend className="mb-2 font-semibold">{c.currency}</legend>
        <div className="flex flex-wrap gap-2">
          {(["MXN", "USD"] as const).map((cur) => (
            <button type="button" key={cur} aria-pressed={currency === cur} onClick={() => onCurrency(cur)} className={chip(currency === cur)}>
              {cur === "MXN" ? (lang === "es" ? "Pesos (MXN)" : "Pesos (MXN)") : lang === "es" ? "Dólares (USD)" : "Dollars (USD)"}
            </button>
          ))}
        </div>
      </fieldset>
    </div>
  );
}
