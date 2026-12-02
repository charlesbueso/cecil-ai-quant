"use client";

import { useEffect, useState } from "react";
import type { Dict } from "@/lib/i18n";
import { Landscape } from "./Landscape";
import { Logo } from "./Logo";

export function Offline({ t, onRetry }: { t: Dict; onRetry: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);

  // Keep checking quietly so the app comes back by itself.
  useEffect(() => {
    const id = setInterval(() => void onRetry(), 15000);
    return () => clearInterval(id);
  }, [onRetry]);

  return (
    <main className="relative grid min-h-dvh place-items-center px-5 pt-[max(4.5rem,calc(env(safe-area-inset-top)+3.5rem))] pb-[max(2rem,env(safe-area-inset-bottom))]">
      {/* fixed backdrop so the card can scroll on short screens */}
      <Landscape variant="night" className="fixed inset-0 h-full w-full" />
      <div className="card relative w-full max-w-md animate-rise p-6 text-center sm:p-7">
        <div className="-mt-16 mb-3 flex justify-center sm:-mt-20">
          <span className="animate-breathe">
            <Logo size={104} className="h-20 w-20 drop-shadow-[3px_3px_0_var(--line)] sm:h-26 sm:w-26" />
          </span>
        </div>
        <p className="kicker text-muted">Zzz…</p>
        <h1 className="mt-1 font-display text-[clamp(1.6rem,5vw,1.9rem)] leading-tight font-black tracking-tight">
          {t.offlineTitle}
        </h1>
        <p className="mt-3 text-muted">{t.offlineBody}</p>
        <button
          className="btn btn-primary mt-7"
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            await onRetry();
            setBusy(false);
          }}
        >
          {busy ? t.offlineChecking : t.offlineRetry}
        </button>
        <p className="mt-4 text-sm text-muted">{t.offlineAuto}</p>
      </div>
    </main>
  );
}
