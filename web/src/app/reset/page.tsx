"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useApp } from "@/components/AppProvider";
import { AuthCard, FormError } from "@/components/AuthCard";
import { api, ApiError, OfflineError } from "@/lib/api";

export default function ResetPage() {
  const { t, reportOffline } = useApp();
  const token = useSearchParams().get("t") ?? "";
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(token ? null : t.missingToken);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== repeat) {
      setError(t.passwordsDontMatch);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.resetPassword(token, password);
      setDone(true);
    } catch (err) {
      if (err instanceof OfflineError) reportOffline();
      else setError(err instanceof ApiError ? err.message : t.somethingWrong);
    }
    setBusy(false);
  }

  return (
    <AuthCard title={t.resetTitle}>
      {done ? (
        <div className="space-y-5">
          <p>{t.resetDone}</p>
          <Link href="/login" className="btn btn-primary w-full">
            {t.signIn}
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <div>
            <label className="label" htmlFor="pw">
              {t.newPassword} <span className="font-normal">· {t.passwordHint}</span>
            </label>
            <input
              id="pw"
              className="field"
              type="password"
              autoComplete="new-password"
              required
              minLength={10}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div>
            <label className="label" htmlFor="pw2">
              {t.repeatPassword}
            </label>
            <input
              id="pw2"
              className="field"
              type="password"
              autoComplete="new-password"
              required
              value={repeat}
              onChange={(e) => setRepeat(e.target.value)}
            />
          </div>
          <FormError message={error} />
          <button className="btn btn-primary w-full" disabled={busy || !token}>
            {t.savePassword}
          </button>
        </form>
      )}
    </AuthCard>
  );
}
