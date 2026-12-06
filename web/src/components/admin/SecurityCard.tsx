"use client";

import {
  KeyRound,
  Link2,
  LogIn,
  LogOut,
  Mail,
  ShieldAlert,
  ShieldCheck,
  UserCog,
  UserPlus,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { api, type AuditLog, type Lang } from "@/lib/api";
import { timeAgo } from "@/lib/i18n";

type Kind = { icon: LucideIcon; es: string; en: string; alert?: boolean };

const KINDS: Record<string, Kind> = {
  login: { icon: LogIn, es: "Entró", en: "Signed in" },
  login_failed: { icon: ShieldAlert, es: "Contraseña incorrecta", en: "Wrong password", alert: true },
  password_reset: { icon: KeyRound, es: "Usó un enlace de acceso", en: "Used an access link" },
  password_changed: { icon: KeyRound, es: "Cambió su contraseña", en: "Changed password" },
  password_change_failed: {
    icon: ShieldAlert,
    es: "Falló cambio de contraseña",
    en: "Password change failed",
    alert: true,
  },
  email_changed: { icon: Mail, es: "Cambió su correo", en: "Changed email" },
  logout_everywhere: { icon: LogOut, es: "Cerró todas sus sesiones", en: "Signed out everywhere" },
  access_requested: { icon: Mail, es: "Pidió acceso", en: "Asked for access" },
  access_link_created: { icon: Link2, es: "Creaste un enlace de acceso", en: "You made an access link" },
  invite_created: { icon: UserPlus, es: "Creaste una invitación", en: "You made an invite" },
  user_updated: { icon: UserCog, es: "Cambiaste una cuenta", en: "You changed an account" },
};

const COPY = {
  es: {
    title: "Seguridad",
    sub: "Bitácora de entradas, cambios de cuenta y acciones de admin. Nunca guarda contraseñas.",
    failed: (n: number) => (n === 1 ? "1 intento fallido en 24 h" : `${n} intentos fallidos en 24 h`),
    calm: "Sin intentos fallidos en 24 h",
    onlyAlerts: "Solo alertas",
    all: "Todo",
    empty: "Nada que reportar.",
    more: "Ver más",
  },
  en: {
    title: "Security",
    sub: "Log of sign-ins, account changes and admin actions. Never stores passwords.",
    failed: (n: number) => (n === 1 ? "1 failed attempt in 24 h" : `${n} failed attempts in 24 h`),
    calm: "No failed attempts in 24 h",
    onlyAlerts: "Alerts only",
    all: "All",
    empty: "Nothing to report.",
    more: "Show more",
  },
} satisfies Record<Lang, unknown>;

export function SecurityCard() {
  const { lang, handleError } = useApp();
  const c = COPY[lang];
  const [log, setLog] = useState<AuditLog | null>(null);
  const [alertsOnly, setAlertsOnly] = useState(false);
  const [shown, setShown] = useState(12);

  useEffect(() => {
    api.audit().then(setLog).catch(handleError);
  }, [handleError]);

  if (!log) return null;
  const events = log.events.filter((e) => !alertsOnly || KINDS[e.action]?.alert);
  const hot = log.failed_logins_24h > 0;

  return (
    <section className="card space-y-4 p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-display text-2xl font-black">{c.title}</h2>
          <p className="text-sm text-muted">{c.sub}</p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border-2 px-3 py-1 text-sm font-bold ${
            hot ? "border-orange bg-orange/15" : "border-line bg-surface-2"
          }`}
        >
          {hot ? <ShieldAlert size={15} aria-hidden /> : <ShieldCheck size={15} aria-hidden />}
          {hot ? c.failed(log.failed_logins_24h) : c.calm}
        </span>
      </div>

      <div className="flex gap-2" role="group">
        {[false, true].map((v) => (
          <button
            key={String(v)}
            aria-pressed={alertsOnly === v}
            className={`btn px-3 py-1.5 text-sm ${alertsOnly === v ? "btn-primary" : "btn-quiet"}`}
            onClick={() => setAlertsOnly(v)}
          >
            {v ? c.onlyAlerts : c.all}
          </button>
        ))}
      </div>

      {events.length === 0 ? (
        <p className="text-muted">{c.empty}</p>
      ) : (
        <ul className="divide-y-2 divide-line-soft text-sm">
          {events.slice(0, shown).map((e) => {
            const k = KINDS[e.action] ?? { icon: ShieldCheck, es: e.action, en: e.action };
            const Icon = k.icon;
            const who = e.actor ?? e.target ?? "—";
            return (
              <li key={e.id} className="flex items-start gap-3 py-2.5">
                <Icon size={16} aria-hidden className={`mt-0.5 shrink-0 ${k.alert ? "text-orange" : "text-muted"}`} />
                <div className="min-w-0 flex-1">
                  <p>
                    <span className="font-bold">{who}</span> <span className="text-muted">· {k[lang]}</span>
                  </p>
                  {e.ip || (e.actor && e.target) ? (
                    <p className="truncate text-xs text-muted">
                      {[e.actor && e.target ? e.target : "", e.ip].filter(Boolean).join(" · ")}
                    </p>
                  ) : null}
                </div>
                <time className="shrink-0 text-xs text-muted tabular-nums" dateTime={e.at}>
                  {timeAgo(e.at, lang)}
                </time>
              </li>
            );
          })}
        </ul>
      )}
      {events.length > shown ? (
        <button className="btn btn-quiet px-3 py-1.5 text-sm" onClick={() => setShown((n) => n + 25)}>
          {c.more}
        </button>
      ) : null}
    </section>
  );
}
