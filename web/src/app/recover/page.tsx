"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { ACC } from "@/components/account/copy";
import { useApp } from "@/components/AppProvider";
import { AuthCard, FormError } from "@/components/AuthCard";
import { Logo } from "@/components/Logo";
import { api, ApiError, OfflineError } from "@/lib/api";

export default function RecoverPage() {
  const { lang, t, reportOffline } = useApp();
  const c = ACC[lang];
  const [email, setEmail] = useState(useSearchParams().get("email") ?? "");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.recover(email.trim());
      setDone(true);
    } catch (err) {
      if (err instanceof OfflineError) reportOffline();
      else setError(err instanceof ApiError ? err.message : t.somethingWrong);
    }
    setBusy(false);
  }

  return (
    <AuthCard title={done ? c.recoverDoneTitle : c.recoverTitle}>
      {done ? (
        <div className="space-y-5 text-center">
          <div className="flex justify-center">
            <Logo size={80} className="h-20 w-20 animate-bob" />
          </div>
          <p>{c.recoverDone}</p>
          <Link href="/login" className="btn btn-quiet w-full">
            {c.backToLogin}
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <p className="text-muted">{c.recoverSub}</p>
          <div>
            <label className="label" htmlFor="email">
              {t.email}
            </label>
            <input
              id="email"
              className="field"
              type="email"
              autoComplete="email"
              required
              autoFocus
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <FormError message={error} />
          <button className="btn btn-primary w-full" disabled={busy}>
            {busy ? c.recoverSending : c.recoverCta}
          </button>
          <Link href="/login" className="block text-center text-sm font-semibold text-muted hover:text-ink">
            {c.backToLogin}
          </Link>
        </form>
      )}
    </AuthCard>
  );
}
