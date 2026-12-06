"use client";

import { useApp } from "@/components/AppProvider";

/**
 * Money in the user's currency. Prices trade in USD; for peso users we show pesos
 * first and the dollar price beside it. Uses today's USD/MXN rate from the server.
 */
export function useMoney(fxOverride?: number | null) {
  const { me, lang } = useApp();
  const fx = fxOverride ?? me?.fx_usdmxn ?? null;
  const mxn = me?.currency !== "USD" && !!fx;
  const locale = lang === "es" ? "es-MX" : "en-US";

  const num = (v: number, digits: number) =>
    new Intl.NumberFormat(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(v);

  /** Main display: "$1,177 MXN" for peso users, "$59.74" otherwise. */
  const main = (usd: number) => {
    if (!mxn) return `$${num(usd, usd < 1000 ? 2 : 0)}`;
    const v = usd * (fx as number);
    return `$${num(v, v < 100 ? 2 : 0)} MXN`;
  };

  /** Secondary note for peso users: "US$59.74" (empty for dollar users). */
  const usdNote = (usd: number) => (mxn ? `US$${num(usd, usd < 1000 ? 2 : 0)}` : "");

  return { mxn, fx, main, usdNote };
}
