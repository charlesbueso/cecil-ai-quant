"use client";

import { BellRing, CheckCircle2, Download, Share, SquarePlus } from "lucide-react";
import { useEffect, useState, useSyncExternalStore } from "react";
import {
  canPromptInstall,
  currentSubscription,
  disablePush,
  enablePush,
  isIOS,
  isStandalone,
  onInstallChange,
  promptInstall,
  pushSupported,
} from "@/lib/push";
import { useApp } from "../AppProvider";

const COPY = {
  es: {
    title: "App y notificaciones",
    installTitle: "Instala Cecil en tu celular",
    installSub: "Queda como app, con el ícono de Facundo, y abre al instante.",
    install: "Instalar",
    installed: "Ya tienes Cecil instalada en este dispositivo.",
    iosSteps: ["Abre cecil.carlosbuesojr.com en Safari", "Toca Compartir", "Elige «Agregar a pantalla de inicio»"],
    otherSteps: "En el menú de tu navegador elige «Instalar app» o «Agregar a pantalla de inicio».",
    pushTitle: "Notificaciones en este dispositivo",
    pushSub: "Te aviso cuando tus ideas lleguen al objetivo o al stop, y cada mañana con tu resumen.",
    pushOn: "Activadas",
    enable: "Activar notificaciones",
    disable: "Desactivar",
    denied: "Bloqueaste las notificaciones. Actívalas en los ajustes del navegador para este sitio.",
    iosNeedsInstall: "En iPhone, las notificaciones funcionan con la app instalada (iOS 16.4 o más nuevo).",
    unsupported: "Este navegador no soporta notificaciones push.",
    noKey: "Las notificaciones aún no están configuradas en el servidor.",
    promptTitle: "¿Te aviso al celular?",
    promptSub: "Activa las notificaciones y te llega un aviso en cuanto tus ideas se muevan.",
  },
  en: {
    title: "App & notifications",
    installTitle: "Install Cecil on your phone",
    installSub: "It becomes an app with Facundo's icon and opens instantly.",
    install: "Install",
    installed: "Cecil is installed on this device.",
    iosSteps: ["Open cecil.carlosbuesojr.com in Safari", "Tap Share", "Choose “Add to Home Screen”"],
    otherSteps: "In your browser menu choose “Install app” or “Add to Home Screen”.",
    pushTitle: "Notifications on this device",
    pushSub: "I'll tell you when your ideas hit the target or the stop, and every morning with your brief.",
    pushOn: "On",
    enable: "Turn on notifications",
    disable: "Turn off",
    denied: "You blocked notifications. Turn them on in your browser settings for this site.",
    iosNeedsInstall: "On iPhone, notifications work with the app installed (iOS 16.4 or newer).",
    unsupported: "This browser doesn't support push notifications.",
    noKey: "Notifications aren't set up on the server yet.",
    promptTitle: "Want alerts on your phone?",
    promptSub: "Turn on notifications and get a heads-up the moment your ideas move.",
  },
};

function usePushState() {
  const [on, setOn] = useState<boolean | null>(null);
  useEffect(() => {
    if (!pushSupported()) {
      queueMicrotask(() => setOn(false));
      return;
    }
    currentSubscription()
      .then((s) => setOn(!!s && Notification.permission === "granted"))
      .catch(() => setOn(false));
  }, []);
  return [on, setOn] as const;
}

function PushToggle({ compact = false }: { compact?: boolean }) {
  const { lang, pushToast } = useApp();
  const c = COPY[lang];
  const [on, setOn] = usePushState();
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const iosNotInstalled = isIOS() && !isStandalone();

  async function toggle() {
    setBusy(true);
    setMsg(null);
    try {
      if (on) {
        await disablePush();
        setOn(false);
      } else {
        const r = await enablePush();
        if (r === "ok") setOn(true);
        else setMsg(r === "denied" ? c.denied : r === "no-key" ? c.noKey : iosNotInstalled ? c.iosNeedsInstall : c.unsupported);
      }
    } catch {
      pushToast({ title: c.unsupported });
    }
    setBusy(false);
  }

  if (on === null) return null;
  if (compact && on) return null;
  return (
    <div className="space-y-2">
      {on ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex items-center gap-1.5 font-bold text-good">
            <CheckCircle2 size={18} /> {c.pushOn}
          </span>
          <button className="btn btn-quiet px-3 py-1.5 text-sm" disabled={busy} onClick={() => void toggle()}>
            {c.disable}
          </button>
        </div>
      ) : (
        <button className="btn btn-primary" disabled={busy} onClick={() => void toggle()}>
          <BellRing size={16} /> {c.enable}
        </button>
      )}
      {msg ? <p className="text-sm text-bad">{msg}</p> : iosNotInstalled && !on ? <p className="text-xs text-muted">{c.iosNeedsInstall}</p> : null}
    </div>
  );
}

function InstallBlock() {
  const { lang } = useApp();
  const c = COPY[lang];
  const canPrompt = useSyncExternalStore(onInstallChange, canPromptInstall, () => false);
  const [standalone] = useState(() => isStandalone());
  const ios = isIOS();

  if (standalone) return <p className="flex items-center gap-2 text-good"><CheckCircle2 size={18} /> {c.installed}</p>;
  return (
    <div className="space-y-3">
      <div>
        <h3 className="font-bold">{c.installTitle}</h3>
        <p className="text-sm text-muted">{c.installSub}</p>
      </div>
      {canPrompt ? (
        <button className="btn btn-yellow" onClick={() => void promptInstall()}>
          <Download size={16} /> {c.install}
        </button>
      ) : ios ? (
        <ol className="space-y-2 text-sm">
          {c.iosSteps.map((step, i) => (
            <li key={step} className="flex items-center gap-2.5">
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full border-2 border-line bg-yellow text-xs font-black text-[#1b1714]">
                {i + 1}
              </span>
              <span className="flex items-center gap-1.5">
                {step}
                {i === 1 ? <Share size={15} /> : i === 2 ? <SquarePlus size={15} /> : null}
              </span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-sm text-muted">{c.otherSteps}</p>
      )}
    </div>
  );
}

/** Settings card: install the app + notifications for this device. */
export function AppAndNotifications() {
  const { lang } = useApp();
  const c = COPY[lang];
  return (
    <section className="card space-y-6 p-5 sm:p-6">
      <h2 className="font-display text-2xl font-black">{c.title}</h2>
      <InstallBlock />
      <div className="space-y-3 border-t-2 border-line-soft pt-5">
        <div>
          <h3 className="font-bold">{c.pushTitle}</h3>
          <p className="text-sm text-muted">{c.pushSub}</p>
        </div>
        <PushToggle />
      </div>
    </section>
  );
}

/** Small nudge (e.g. on My ideas) shown only while notifications are off. */
export function PushPrompt() {
  const { lang } = useApp();
  const c = COPY[lang];
  const [on] = usePushState();
  if (on !== false || !pushSupported()) return null;
  return (
    <section className="card flex flex-col gap-3 border-l-[6px] p-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <p className="font-display text-lg font-black">{c.promptTitle}</p>
        <p className="text-sm text-muted">{c.promptSub}</p>
      </div>
      <PushToggle compact />
    </section>
  );
}
