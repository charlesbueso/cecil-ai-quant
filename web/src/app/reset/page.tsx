"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ACC, passwordScore } from "@/components/account/copy";
import { PasswordField } from "@/components/account/PasswordField";
import { useApp } from "@/components/AppProvider";
import { AuthCard, FormError } from "@/components/AuthCard";
import { api, ApiError, OfflineError } from "@/lib/api";

export default function ResetPage() {
  const { lang, t, signIn, reportOffline } = useApp();
  const c = ACC[lang];
  const router = useRouter();
  const token = useSearchParams().get("t") ?? "";
  const [who, setWho] = useState<{ display_name: string; email: string; first_time: boolean } | null>(null);
  const [state, setState] = useState<"checking" | "ok" | "invalid">(token ? "checking" : "invalid");
  const [password, setPassword] = useState("");
  const [changeEmail, setChangeEmail] = useState(false);
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    api
      .checkReset(token)
      .then((w) => {
        setWho(w);
        setState("ok");
      })
      .catch((err) => {
        if (err instanceof OfflineError) reportOffline();
        else setState("invalid");
      });
  }, [token, reportOffline]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api.resetPassword(token, password, changeEmail ? email.trim() : undefined);
      signIn(res.token, res.user);
      router.replace("/chat/");
    } catch (err) {
      if (err instanceof OfflineError) reportOffline();
      else setError(err instanceof ApiError ? err.message : t.somethingWrong);
      setBusy(false);
    }
  }

  if (state !== "ok" || !who) {
    return (
      <AuthCard title={c.recoverTitle}>
        {state === "checking" ? (
          <p className="text-muted">{t.loading}</p>
        ) : (
          <div className="space-y-5">
            <p>{c.linkInvalid}</p>
            <Link href="/recover" className="btn btn-primary w-full">
              {c.askNew}
            </Link>
          </div>
        )}
      </AuthCard>
    );
  }

  const first = who.display_name.split(" ")[0];
  return (
    <AuthCard title={c.resetHello(first)} subtitle={who.first_time ? c.resetFirst : c.resetAgain}>
      <form onSubmit={submit} className="space-y-5">
        <div>
          <p className="label">{c.yourEmail}</p>
          {changeEmail ? (
            <input
              className="field"
              type="email"
              autoComplete="email"
              required
              placeholder={c.newEmail}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          ) : (
            <p className="truncate font-semibold">{who.email}</p>
          )}
          <button
            type="button"
            onClick={() => setChangeEmail((v) => !v)}
            className="touch-target mt-1 text-sm font-bold text-accent hover:underline"
          >
            {changeEmail ? c.keepEmail : c.changeEmail}
          </button>
        </div>
        <PasswordField id="pw" label={t.newPassword} value={password} onChange={setPassword} meter autoFocus />
        <FormError message={error} />
        <button className="btn btn-primary w-full" disabled={busy || passwordScore(password) === 0}>
          {busy ? c.entering : c.enter}
        </button>
      </form>
    </AuthCard>
  );
}
