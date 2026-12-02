"use client";

import type { Lang } from "@/lib/api";
import { useDark } from "@/lib/useDark";
import { useApp } from "./AppProvider";
import { Landscape } from "./Landscape";
import { Logo } from "./Logo";

export function LangToggle() {
  const { lang, setLang } = useApp();
  return (
    <div className="inline-flex rounded-xl border-2 border-line bg-surface p-0.5 text-sm shadow-[2px_2px_0_var(--line)]">
      {(["en", "es"] as Lang[]).map((l) => (
        <button
          key={l}
          onClick={() => void setLang(l)}
          className={`touch-target min-w-11 rounded-lg px-2.5 py-1 font-bold transition-colors ${
            lang === l ? "bg-accent text-accent-ink" : "text-muted hover:text-ink"
          }`}
        >
          {l.toUpperCase()}
        </button>
      ))}
    </div>
  );
}

/** The poster: illustrated landscape + big title. Sizes follow the box, not the device. */
function Poster({ compact = false }: { compact?: boolean }) {
  const { t } = useApp();
  const dark = useDark();
  return (
    <div className="relative h-full w-full overflow-hidden">
      <Landscape
        variant={dark ? "night" : "day"}
        focusY={compact ? 470 : undefined}
        className="absolute inset-0 h-full w-full"
      />
      <div
        className={`relative ${
          compact
            ? "px-[max(1.25rem,env(safe-area-inset-left))] pt-[max(1rem,env(safe-area-inset-top))]"
            : "px-[clamp(1.5rem,4vw,3.5rem)] pt-[clamp(1.5rem,6vh,3.5rem)]"
        }`}
      >
        <h1
          className={`font-display leading-[0.85] font-black tracking-tight text-[#fbf6e8] ${
            compact
              ? "text-[clamp(2.75rem,min(14vw,11vh),4.5rem)]"
              : "text-[clamp(4rem,min(9vw,17vh),10rem)]"
          }`}
          style={{
            WebkitTextStroke: compact ? "2.5px #1b1714" : "4px #1b1714",
            paintOrder: "stroke fill",
            textShadow: compact ? "4px 4px 0 #1b1714" : "7px 7px 0 #1b1714",
          }}
        >
          Cecil
        </h1>
        <p
          className={`mt-3 inline-block max-w-full -rotate-1 rounded-lg border-2 border-[#1b1714] bg-[#f4cb48] font-bold text-[#1b1714] shadow-[3px_3px_0_#1b1714] ${
            compact ? "px-2.5 py-1 text-xs" : "px-3.5 py-1.5 text-[clamp(0.85rem,1.2vw,1.1rem)]"
          }`}
        >
          {t.tagline}
        </p>
      </div>
    </div>
  );
}

export function AuthCard({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <main className="relative flex min-h-dvh flex-col lg:flex-row">
      <div className="absolute top-[max(0.75rem,env(safe-area-inset-top))] right-[max(0.75rem,env(safe-area-inset-right))] z-10 lg:top-6 lg:right-8">
        <LangToggle />
      </div>

      {/* Poster: a band on phones/tablets (shorter on short screens), left half on desktop */}
      <div className="h-[clamp(9rem,30dvh,20rem)] shrink-0 border-b-[3px] border-line lg:hidden">
        <Poster compact />
      </div>
      <div className="hidden border-r-[3px] border-line lg:block lg:w-[52%] xl:w-[56%]">
        <div className="sticky top-0 h-dvh">
          <Poster />
        </div>
      </div>

      {/* Form side */}
      <div className="relative flex flex-1 flex-col px-[max(1.25rem,env(safe-area-inset-left))] pb-[max(2rem,env(safe-area-inset-bottom))] lg:px-10 lg:pt-20">
        <div className="flex flex-1 items-start justify-center lg:items-center">
          <div className="w-full max-w-md animate-rise">
            {/* Facundo overlaps the poster edge; the title always sits on paper */}
            <div className="mb-5 flex flex-col items-center text-center sm:flex-row sm:items-end sm:gap-4 sm:text-left lg:mt-0">
              <span className="-mt-11 animate-bob sm:-mt-12 lg:mt-0">
                <Logo
                  size={88}
                  className="h-[clamp(4.5rem,11dvh,5.75rem)] w-[clamp(4.5rem,11dvh,5.75rem)] drop-shadow-[3px_3px_0_var(--line)]"
                />
              </span>
              <h2 className="mt-2 font-display text-[clamp(1.75rem,6vw,2.5rem)] leading-tight font-black tracking-tight sm:mt-0 sm:pb-1">
                {title}
              </h2>
            </div>
            {subtitle ? <p className="mb-5 text-center text-muted sm:text-left">{subtitle}</p> : null}
            <div className="card p-5 sm:p-7">{children}</div>
            {footer ? <div className="mt-6 text-center text-sm text-muted">{footer}</div> : null}
          </div>
        </div>
      </div>
    </main>
  );
}

export function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="rounded-xl border-2 border-line bg-[#f7c6b8] px-3 py-2 text-sm font-medium text-[#1b1714]"
    >
      {message}
    </p>
  );
}
