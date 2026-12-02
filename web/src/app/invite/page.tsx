"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { AuthCard, FormError } from "@/components/AuthCard";
import { api, ApiError, OfflineError } from "@/lib/api";

export default function InvitePage() {
  const { t, lang, signIn, reportOffline } = useApp();
  const router = useRouter();
  const token = useSearchParams().get("t") ?? "";
  const [state, setState] = useState<"checking" | "valid" | "invalid">(
    token ? "checking" : "invalid",
  );
  const [note, setNote] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    api
      .checkInvite(token)
      .then((inv) => {
        setNote(inv.note);
        setState("valid");
      })
      .catch((err) => {
        if (err instanceof OfflineError) reportOffline();
        else setState("invalid");
      });
  }, [token, reportOffline]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== repeat) {
      setError(t.passwordsDontMatch);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await api.acceptInvite({
        token,
        email: email.trim(),
        password,
        display_name: name.trim(),
        lang,
      });
      signIn(res.token, res.user);
      router.replace("/chat");
    } catch (err) {
      if (err instanceof OfflineError) reportOffline();
      else setError(err instanceof ApiError ? err.message : t.somethingWrong);
      setBusy(false);
    }
  }

  if (state !== "valid") {
    return (
      <AuthCard title={t.inviteTitle}>
        <p className={state === "invalid" ? "text-bad" : "text-muted"}>
          {state === "checking" ? t.inviteChecking : token ? t.inviteInvalid : t.missingToken}
        </p>
      </AuthCard>
    );
  }

  return (
    <AuthCard title={t.inviteTitle} subtitle={note ? `${t.inviteBody} · ${note}` : t.inviteBody}>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className="label" htmlFor="name">
            {t.yourName}
          </label>
          <input
            id="name"
            className="field"
            autoComplete="given-name"
            required
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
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
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <div>
          <label className="label" htmlFor="pw">
            {t.password} <span className="font-normal">· {t.passwordHint}</span>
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
        <button className="btn btn-primary w-full" disabled={busy}>
          {busy ? t.creating : t.createAccount}
        </button>
      </form>
    </AuthCard>
  );
}
