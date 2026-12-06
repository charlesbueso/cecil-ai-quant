"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { ACC } from "@/components/account/copy";
import { AuthCard, FormError } from "@/components/AuthCard";
import { api, ApiError, OfflineError } from "@/lib/api";

export default function LoginPage() {
  const { me, t, lang, signIn, reportOffline } = useApp();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (me) router.replace("/chat");
  }, [me, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { token, user } = await api.login(email.trim(), password);
      signIn(token, user);
      router.replace("/chat");
    } catch (err) {
      if (err instanceof OfflineError) reportOffline();
      else setError(err instanceof ApiError ? err.message : t.somethingWrong);
      setBusy(false);
    }
  }

  return (
    <AuthCard
      title={t.welcomeBack}
      footer={
        <>
          <Link
            href={`/recover/${email.trim() ? `?email=${encodeURIComponent(email.trim())}` : ""}`}
            className="touch-target inline-flex items-center font-bold text-accent hover:underline"
          >
            {ACC[lang].loginHelp}
          </Link>
          <p className="mt-2">{t.inviteOnly}</p>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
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
          <label className="label" htmlFor="password">
            {t.password}
          </label>
          <input
            id="password"
            className="field"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <FormError message={error} />
        <button className="btn btn-primary w-full" disabled={busy}>
          {busy ? t.signingIn : t.signIn}
        </button>
      </form>
    </AuthCard>
  );
}
