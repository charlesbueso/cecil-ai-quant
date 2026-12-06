"use client";

import { useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { LangToggle } from "@/components/AuthCard";
import { Shell } from "@/components/Shell";
import { AccountSecurity } from "@/components/account/AccountSecurity";
import { AppAndNotifications } from "@/components/account/AppAndNotifications";
import { ONB } from "@/components/onboarding/copy";
import { ProfileForm } from "@/components/onboarding/ProfileForm";
import { api } from "@/lib/api";
import { useMoney } from "@/lib/money";

export default function SettingsPage() {
  return (
    <Shell>
      <Settings />
    </Shell>
  );
}

function Meter({ label, spent, cap }: { label: string; spent: number; cap: number }) {
  const money = useMoney();
  const usd = (n: number) => (money.mxn ? money.main(n) : `$${n.toFixed(2)}`);
  const pct = cap > 0 ? Math.min(100, (spent / cap) * 100) : 0;
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className="text-muted tabular-nums">
          {usd(spent)} / {usd(cap)}
        </span>
      </div>
      <div className="mt-1.5 h-4 overflow-hidden rounded-full border-2 border-line bg-surface-2">
        <div
          className={`h-full ${pct > 85 ? "bg-red" : "bg-grass"}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function Settings() {
  const { t, me, refreshMe, handleError, signOut } = useApp();
  const money = useMoney();
  const usd = (n: number) => (money.mxn ? money.main(n) : `$${n.toFixed(2)}`);
  const [name, setName] = useState(me?.display_name ?? "");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    document.title = `${t.settings} · Cecil`;
    void refreshMe();
  }, [t, refreshMe]);

  if (!me) return null;
  const b = me.budget;

  async function saveName(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.patchMe({ display_name: name.trim() });
      await refreshMe();
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      handleError(err);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-2xl space-y-6 px-4 py-8 sm:px-6 sm:py-12">
        <h1 className="font-display text-4xl font-black tracking-tight">{t.settings}</h1>

        <section className="card space-y-5 p-5 sm:p-6">
          <h2 className="font-display text-2xl font-black">{t.profile}</h2>
          <form onSubmit={saveName} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1">
              <label className="label" htmlFor="name">
                {t.displayName}
              </label>
              <input
                id="name"
                className="field"
                maxLength={80}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <button className="btn btn-quiet" disabled={!name.trim() || name === me.display_name}>
              {saved ? t.saved : t.save}
            </button>
          </form>
          <div>
            <p className="label">{t.email}</p>
            <p>{me.email}</p>
          </div>
          <div>
            <p className="label">{t.language}</p>
            <LangToggle />
          </div>
        </section>

        <InvestorProfile />

        <AppAndNotifications />

        <AccountSecurity />

        <section className="card space-y-4 p-5 sm:p-6">
          <h2 className="font-display text-2xl font-black">{t.budgetTitle}</h2>
          {b.cap_usd === null ? (
            <p>
              {t.spent}: <span className="tabular-nums">{usd(b.spent_usd)}</span>{" "}
              <span className="text-muted">· {t.noLimit}</span>
            </p>
          ) : (
            <>
              <Meter label={t.yourLimit} spent={b.spent_usd} cap={b.cap_usd} />
              {b.pool_cap_usd ? (
                <Meter label={t.sharedPool} spent={b.pool_spent_usd ?? 0} cap={b.pool_cap_usd} />
              ) : null}
            </>
          )}
          <p className="text-sm text-muted">{t.resetsOn1st}</p>
        </section>

        <button className="btn btn-quiet" onClick={() => void signOut()}>
          {t.signOut}
        </button>
      </div>
    </div>
  );
}

function InvestorProfile() {
  const { lang, me, refreshMe, handleError } = useApp();
  const c = ONB[lang];
  const [answers, setAnswers] = useState<Record<string, string[]>>({});
  const [currency, setCurrency] = useState<"MXN" | "USD">(me?.currency ?? "MXN");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .profile()
      .then((p) => setAnswers(p.answers))
      .catch(handleError);
  }, [handleError]);

  async function save() {
    setBusy(true);
    try {
      await api.saveProfile(answers);
      if (currency !== me?.currency) await api.patchMe({ currency });
      await refreshMe();
      setSaved(true);
      setTimeout(() => setSaved(false), 2000);
    } catch (err) {
      handleError(err);
    }
    setBusy(false);
  }

  async function replay() {
    try {
      await api.patchMe({ onboarded: false });
      await refreshMe();
    } catch (err) {
      handleError(err);
    }
  }

  return (
    <section className="card space-y-5 p-5 sm:p-6">
      <div>
        <h2 className="font-display text-2xl font-black">{c.profileTitle}</h2>
        <p className="mt-1 text-sm text-muted">{c.profileSub}</p>
      </div>
      <ProfileForm
        answers={answers}
        onChange={(k, v) => setAnswers((a) => ({ ...a, [k]: v }))}
        currency={currency}
        onCurrency={setCurrency}
      />
      <div className="flex flex-col gap-2 sm:flex-row sm:justify-between">
        <button className="btn btn-quiet" onClick={() => void replay()}>
          {lang === "es" ? "Ver el tutorial otra vez" : "See the tutorial again"}
        </button>
        <button className="btn btn-primary" disabled={busy} onClick={() => void save()}>
          {saved ? (lang === "es" ? "Guardado" : "Saved") : busy ? c.saving : lang === "es" ? "Guardar perfil" : "Save profile"}
        </button>
      </div>
    </section>
  );
}
