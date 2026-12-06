"use client";

import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";
import { useApp } from "../AppProvider";
import { ACC, passwordScore } from "./copy";

const BAR = ["bg-red", "bg-orange", "bg-yellow", "bg-grass", "bg-grass"];

/** Password input with show/hide and (optionally) a strength meter. */
export function PasswordField({
  id,
  label,
  value,
  onChange,
  autoComplete = "new-password",
  meter = false,
  autoFocus = false,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete?: string;
  meter?: boolean;
  autoFocus?: boolean;
}) {
  const { lang } = useApp();
  const c = ACC[lang];
  const [show, setShow] = useState(false);
  const score = passwordScore(value);
  return (
    <div>
      <label className="label" htmlFor={id}>
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          className="field pr-20"
          type={show ? "text" : "password"}
          autoComplete={autoComplete}
          autoFocus={autoFocus}
          required
          minLength={meter ? 10 : undefined}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        <button
          type="button"
          onClick={() => setShow((s) => !s)}
          aria-label={show ? c.hide : c.show}
          className="touch-target absolute top-1/2 right-1.5 flex -translate-y-1/2 items-center gap-1 rounded-lg px-2 text-xs font-bold text-muted hover:text-ink"
        >
          {show ? <EyeOff size={15} /> : <Eye size={15} />}
          {show ? c.hide : c.show}
        </button>
      </div>
      {meter ? (
        <div className="mt-2">
          <div className="flex gap-1" aria-hidden>
            {[0, 1, 2, 3].map((i) => (
              <span
                key={i}
                className={`h-1.5 flex-1 rounded-full border border-line ${value && i < Math.max(1, score) ? BAR[score] : "bg-surface-2"}`}
              />
            ))}
          </div>
          <p className="mt-1 text-xs text-muted">{value ? c.strength[score] : c.minChars}</p>
        </div>
      ) : null}
    </div>
  );
}
