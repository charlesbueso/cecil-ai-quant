"use client";

import { LogOut } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useApp } from "../AppProvider";
import { FormError } from "../AuthCard";
import { ACC, passwordScore } from "./copy";
import { PasswordField } from "./PasswordField";

/** Settings: change email, change password, sign out everywhere. */
export function AccountSecurity() {
  const { lang, me, t, refreshMe, signOut, pushToast } = useApp();
  const c = ACC[lang];

  const [email, setEmail] = useState("");
  const [emailPw, setEmailPw] = useState("");
  const [emailErr, setEmailErr] = useState<string | null>(null);
  const [emailBusy, setEmailBusy] = useState(false);

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [pwErr, setPwErr] = useState<string | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  const msg = (err: unknown) => (err instanceof ApiError ? err.message : t.somethingWrong);

  async function saveEmail(e: React.FormEvent) {
    e.preventDefault();
    setEmailBusy(true);
    setEmailErr(null);
    try {
      await api.changeEmail(email.trim(), emailPw);
      await refreshMe();
      setEmail("");
      setEmailPw("");
      pushToast({ title: c.saved });
    } catch (err) {
      setEmailErr(msg(err));
    }
    setEmailBusy(false);
  }

  async function savePassword(e: React.FormEvent) {
    e.preventDefault();
    setPwBusy(true);
    setPwErr(null);
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      pushToast({ title: c.pwChangedOthers });
    } catch (err) {
      setPwErr(msg(err));
    }
    setPwBusy(false);
  }

  async function logoutAll() {
    try {
      await api.logoutAll();
    } catch {
      /* signing out locally anyway */
    }
    await signOut();
  }

  return (
    <section className="card space-y-6 p-5 sm:p-6">
      <h2 className="font-display text-2xl font-black">{c.accountTitle}</h2>

      <form onSubmit={saveEmail} className="space-y-3">
        <h3 className="font-bold">{c.emailChange}</h3>
        <p className="text-sm text-muted">{me?.email}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="new-email">
              {c.newEmail}
            </label>
            <input
              id="new-email"
              className="field"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <PasswordField
            id="email-pw"
            label={c.confirmWithPassword}
            value={emailPw}
            onChange={setEmailPw}
            autoComplete="current-password"
          />
        </div>
        <FormError message={emailErr} />
        <button className="btn btn-quiet" disabled={emailBusy || !email.trim() || !emailPw}>
          {c.save}
        </button>
      </form>

      <form onSubmit={savePassword} className="space-y-3 border-t-2 border-line-soft pt-5">
        <h3 className="font-bold">{c.changePassword}</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <PasswordField
            id="cur-pw"
            label={c.currentPassword}
            value={current}
            onChange={setCurrent}
            autoComplete="current-password"
          />
          <PasswordField id="new-pw" label={c.newPassword} value={next} onChange={setNext} meter />
        </div>
        <FormError message={pwErr} />
        <button className="btn btn-quiet" disabled={pwBusy || !current || passwordScore(next) === 0}>
          {c.save}
        </button>
      </form>

      <div className="space-y-2 border-t-2 border-line-soft pt-5">
        <button className="btn btn-quiet" onClick={() => void logoutAll()}>
          <LogOut size={16} /> {c.logoutAll}
        </button>
        <p className="text-sm text-muted">{c.logoutAllHint}</p>
      </div>
    </section>
  );
}
