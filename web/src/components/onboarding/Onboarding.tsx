"use client";

import { CandlestickChart, Images, Wallet } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "../AppProvider";
import { Logo } from "../Logo";
import { firstQuestions, ONB } from "./copy";
import { ProfileForm } from "./ProfileForm";

const TOUR = ["today-ideas", "today-pulse", "composer", "inbox", "new-chat"];

type Step = "welcome" | "profile" | "tour" | "first";

/** First-run experience: welcome -> investor profile -> guided tour -> first question. */
export function Onboarding() {
  const { me, lang, refreshMe, handleError } = useApp();
  const c = ONB[lang];
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [step, setStep] = useState<Step>("welcome");
  const [answers, setAnswers] = useState<Record<string, string[]>>({});
  const [currency, setCurrency] = useState<"MXN" | "USD">(me?.currency ?? "MXN");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .profile()
      .then((p) => setAnswers(p.answers))
      .catch(() => {});
  }, []);

  const finish = useCallback(
    async (ask?: string) => {
      try {
        await api.patchMe({ onboarded: true });
        await refreshMe();
      } catch (err) {
        handleError(err);
      }
      router.push(ask ? `/chat/?ask=${encodeURIComponent(ask)}` : "/chat/");
    },
    [refreshMe, handleError, router],
  );

  async function saveProfile() {
    setBusy(true);
    try {
      await api.saveProfile(answers);
      if (currency !== me?.currency) await api.patchMe({ currency });
      await refreshMe();
    } catch (err) {
      handleError(err);
    }
    setBusy(false);
    // The tour runs on the Today screen of a new conversation.
    if (!(pathname.startsWith("/chat") && !params.get("c"))) router.push("/chat/");
    setStep("tour");
  }

  if (!me) return null;
  const name = me.display_name.split(" ")[0];

  if (step === "tour") return <Tour onDone={() => setStep("first")} />;

  return (
    <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-[#1b1714]/55 p-4 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))]">
      <div className="card my-auto w-full max-w-xl animate-rise p-6 sm:p-8" role="dialog" aria-modal="true">
        {step === "welcome" ? (
          <>
            <div className="mb-4 flex justify-center">
              <span className="animate-bob">
                <Logo size={104} className="h-24 w-24 drop-shadow-[3px_3px_0_var(--line)] sm:h-28 sm:w-28" />
              </span>
            </div>
            <h2 className="text-center font-display text-3xl leading-tight font-black tracking-tight">
              {me.from_v1 ? c.back(name) : c.hi(name)}
            </h2>
            <p className="mt-3 text-center text-muted">{me.from_v1 ? c.introBack : c.intro}</p>
            <ul className="mt-5 space-y-3">
              {c.bullets.map((b, i) => {
                const Icon = [CandlestickChart, Images, Wallet][i];
                return (
                  <li key={b} className="flex items-start gap-3">
                    <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-full border-2 border-line text-[#1b1714] ${["bg-yellow", "bg-pink", "bg-sky"][i]}`}>
                      <Icon size={17} />
                    </span>
                    <span className="pt-1.5">{b}</span>
                  </li>
                );
              })}
            </ul>
            <div className="mt-7 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button className="btn btn-quiet" onClick={() => void finish()}>
                {c.skip}
              </button>
              <button className="btn btn-primary" onClick={() => setStep("profile")}>
                {c.start}
              </button>
            </div>
          </>
        ) : step === "profile" ? (
          <>
            <h2 className="font-display text-3xl font-black tracking-tight">{c.profileTitle}</h2>
            <p className="mt-1 mb-5 text-muted">{c.profileSub}</p>
            <ProfileForm
              answers={answers}
              onChange={(k, v) => setAnswers((a) => ({ ...a, [k]: v }))}
              currency={currency}
              onCurrency={setCurrency}
            />
            <div className="mt-7 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
              <button className="btn btn-quiet" onClick={() => setStep("tour")}>
                {c.skip}
              </button>
              <button className="btn btn-primary" disabled={busy} onClick={() => void saveProfile()}>
                {busy ? c.saving : c.continue}
              </button>
            </div>
          </>
        ) : (
          <>
            <div className="mb-3 flex items-center gap-3">
              <Logo size={56} className="h-14 w-14" />
              <h2 className="font-display text-3xl font-black tracking-tight">{c.firstTitle}</h2>
            </div>
            <p className="mb-4 text-muted">{c.firstSub}</p>
            <div className="space-y-2.5">
              {firstQuestions(lang, answers).map((q, i) => (
                <button
                  key={q}
                  onClick={() => void finish(q)}
                  className={`btn w-full justify-start px-4 py-3 text-left leading-snug text-[#1b1714] ${["bg-yellow", "bg-pink", "bg-sky"][i % 3]}`}
                >
                  {q}
                </button>
              ))}
            </div>
            <button className="btn btn-quiet mt-4 w-full" onClick={() => void finish()}>
              {c.firstOwn}
            </button>
          </>
        )}
      </div>
    </div>
  );
}

// ── Guided tour (spotlight + coach card) ─────────────────────────────

function visibleTarget(key: string): HTMLElement | null {
  for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${key}"]`)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return el;
  }
  return null;
}

function Tour({ onDone }: { onDone: () => void }) {
  const { lang } = useApp();
  const c = ONB[lang];
  const [keys, setKeys] = useState<string[] | null>(null);
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);

  // Wait for the Today screen to render its parts, then keep the steps that are visible.
  useEffect(() => {
    let tries = 0;
    const id = setInterval(() => {
      tries++;
      const found = TOUR.filter((k) => visibleTarget(k));
      if (found.length >= 3 || tries > 25) {
        clearInterval(id);
        if (found.length) setKeys(found);
        else onDone();
      }
    }, 200);
    return () => clearInterval(id);
  }, [onDone]);

  const key = keys?.[i];

  useLayoutEffect(() => {
    if (!key) return;
    const el = visibleTarget(key);
    if (!el) return;
    el.scrollIntoView({ block: "center", behavior: "smooth" });
    let raf = 0;
    const track = () => {
      const t = visibleTarget(key);
      setRect(t ? t.getBoundingClientRect() : null);
      raf = requestAnimationFrame(track);
    };
    raf = requestAnimationFrame(track);
    return () => cancelAnimationFrame(raf);
  }, [key]);

  if (!keys || !key || !rect) return <div className="fixed inset-0 z-50 bg-[#1b1714]/40" />;

  const pad = 8;
  const vh = window.innerHeight;
  const vw = window.innerWidth;
  const below = rect.bottom + 200 < vh || rect.top < vh / 2;
  const cardW = Math.min(352, vw - 24);
  const left = Math.min(Math.max(12, rect.left + rect.width / 2 - cardW / 2), vw - cardW - 12);
  const [title, text] = c.tour[key] ?? ["", ""];
  const last = i === keys.length - 1;

  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={title}>
      {/* spotlight: a hole in a dark overlay around the real element */}
      <div
        className="pointer-events-none fixed rounded-2xl border-[3px] border-yellow transition-all duration-300"
        style={{
          top: rect.top - pad,
          left: rect.left - pad,
          width: rect.width + pad * 2,
          height: rect.height + pad * 2,
          boxShadow: "0 0 0 9999px rgba(27,23,20,0.62)",
        }}
      />
      <div
        className="card fixed animate-rise p-4"
        style={{
          width: cardW,
          left,
          ...(below
            ? { top: Math.min(rect.bottom + pad + 12, vh - 220) }
            : { bottom: Math.min(vh - rect.top + pad + 12, vh - 220) }),
        }}
      >
        <div className="flex items-start gap-3">
          <Logo size={44} className="h-11 w-11" />
          <div className="min-w-0">
            <p className="font-display text-lg leading-tight font-black">{title}</p>
            <p className="mt-1 text-sm">{text}</p>
          </div>
        </div>
        <div className="mt-4 flex items-center justify-between gap-2">
          <button className="text-sm font-semibold text-muted hover:text-ink" onClick={onDone}>
            {c.tourSkip}
          </button>
          <div className="flex items-center gap-3">
            <span className="text-xs text-muted tabular-nums">
              {i + 1}/{keys.length}
            </span>
            <button className="btn btn-primary px-4 py-1.5 text-sm" onClick={() => (last ? onDone() : setI(i + 1))}>
              {last ? c.tourDone : c.tourNext}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
