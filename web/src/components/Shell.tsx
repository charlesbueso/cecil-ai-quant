"use client";

import { BarChart3, Bell, LogOut, Menu, PenLine, Settings, Shield, Target, Trash2, X } from "lucide-react";
import { IDEAS } from "./ideas/copy";
import { useIdeas } from "./ideas/useIdeas";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useApp } from "./AppProvider";
import { Landscape } from "./Landscape";
import { Onboarding } from "./onboarding/Onboarding";
import { Wordmark } from "./Logo";
import { useDark } from "@/lib/useDark";
import { Splash } from "./Splash";

/** Signed-in layout: sidebar + content. Redirects to /login without a session. */
export function Shell({ children }: { children: React.ReactNode }) {
  const { me } = useApp();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!me) router.replace("/login");
  }, [me, router]);

  if (!me) return <Splash />;

  return (
    <div className="flex h-dvh overflow-hidden pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      {/* Desktop sidebar */}
      <aside className="hidden w-72 shrink-0 border-r-[3px] border-line bg-surface lg:flex lg:flex-col">
        <Sidebar />
      </aside>

      {/* Mobile drawer */}
      {open ? (
        <div className="fixed inset-0 z-40 lg:hidden">
          <button
            aria-label="Close menu"
            className="absolute inset-0 bg-[#1b1714]/40"
            onClick={() => setOpen(false)}
          />
          <aside
            className="absolute inset-y-0 left-0 flex w-[85%] max-w-xs animate-rise flex-col border-r-[3px] border-line bg-surface pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]"
            onClick={(e) => {
              // Close the drawer when a link inside it is followed.
              if ((e.target as HTMLElement).closest("a")) setOpen(false);
            }}
          >
            <Sidebar onClose={() => setOpen(false)} />
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <MobileBar onMenu={() => setOpen(true)} />
        {children}
      </div>
      {!me.onboarded ? <Onboarding /> : null}
    </div>
  );
}

function MobileBar({ onMenu }: { onMenu: () => void }) {
  const { t, unread } = useApp();
  return (
    <header className="flex shrink-0 items-center justify-between border-b-[3px] border-line bg-surface px-2 pt-[max(0.25rem,env(safe-area-inset-top))] pb-1 sm:px-3 lg:hidden">
      <button className="icon-btn" aria-label={t.menu} onClick={onMenu}>
        <Menu size={20} />
      </button>
      <Link href="/chat" className="touch-target flex items-center px-1">
        <Wordmark size={32} />
      </Link>
      <div className="flex items-center">
        <Link href="/inbox" className="icon-btn relative" aria-label={t.inbox} data-tour="inbox">
          <Bell size={20} />
          {unread > 0 ? <Badge n={unread} /> : null}
        </Link>
        <Link href="/chat" className="icon-btn" aria-label={t.newChat} data-tour="new-chat">
          <PenLine size={20} />
        </Link>
      </div>
    </header>
  );
}

function Badge({ n }: { n: number }) {
  return (
    <span className="absolute -top-1 -right-1 grid h-[18px] min-w-[18px] place-items-center rounded-full border-2 border-line bg-red px-1 text-[10px] font-bold text-white">
      {n > 99 ? "99+" : n}
    </span>
  );
}

function Sidebar({ onClose }: { onClose?: () => void }) {
  const { me, t, unread, conversations, refreshConversations, signOut, handleError } = useApp();
  const pathname = usePathname();
  const params = useSearchParams();
  const router = useRouter();
  const activeId = pathname.startsWith("/chat") ? Number(params.get("c")) || null : null;

  async function remove(id: number) {
    if (!confirm(t.confirmDelete)) return;
    try {
      await api.deleteConversation(id);
      await refreshConversations();
      if (activeId === id) router.replace("/chat");
    } catch (err) {
      handleError(err);
    }
  }

  const dark = useDark();
  const { lang } = useApp();
  const { stats } = useIdeas();
  const navItem = (href: string, active: boolean) =>
    `flex items-center gap-3 rounded-xl border-2 px-3 py-2 text-[0.95rem] font-semibold transition-colors ${
      active
        ? "border-line bg-yellow text-[#1b1714] shadow-[2px_2px_0_var(--line)]"
        : "border-transparent text-ink/80 hover:bg-surface-2 hover:text-ink"
    }`;

  return (
    <>
      <div className="flex items-center justify-between px-4 pt-4 pb-3">
        <Link href="/chat">
          <Wordmark />
        </Link>
        {onClose ? (
          <button className="icon-btn" aria-label="Close" onClick={onClose}>
            <X size={18} />
          </button>
        ) : null}
      </div>

      <div className="px-3">
        <Link href="/chat" className="btn btn-primary w-full justify-start" data-tour="new-chat">
          <PenLine size={17} />
          {t.newChat}
        </Link>
      </div>

      <nav className="mt-5 min-h-0 flex-1 overflow-y-auto px-3">
        <p className="kicker px-3 pb-2 text-muted">{t.conversations}</p>
        {conversations.length === 0 ? (
          <p className="px-3 text-sm text-muted">{t.noConversations}</p>
        ) : (
          <ul className="space-y-0.5">
            {conversations.map((c) => (
              <li key={c.id} className="group relative">
                <Link
                  href={`/chat?c=${c.id}`}
                  className={`touch-target block truncate rounded-xl border-2 py-2 pr-11 pl-3 text-[0.93rem] leading-[1.6] transition-colors ${
                    activeId === c.id
                      ? "border-line bg-yellow font-semibold text-[#1b1714] shadow-[2px_2px_0_var(--line)]"
                      : "border-transparent text-ink/85 hover:bg-surface-2"
                  }`}
                  title={c.title ?? ""}
                >
                  {c.title || "…"}
                </Link>
                <button
                  aria-label={t.delete}
                  className="icon-btn absolute top-1/2 right-1 -translate-y-1/2 opacity-0 group-hover:opacity-100 focus:opacity-100 [@media(hover:none)]:opacity-60"
                  onClick={() => void remove(c.id)}
                >
                  <Trash2 size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      <div className="space-y-1 border-t-[3px] border-line px-3 py-3">
        <Link href="/inbox" className={navItem("/inbox", pathname.startsWith("/inbox"))} data-tour="inbox">
          <span className="relative">
            <Bell size={18} />
            {unread > 0 ? <Badge n={unread} /> : null}
          </span>
          {t.inbox}
        </Link>
        <Link href="/ideas" className={navItem("/ideas", pathname.startsWith("/ideas"))} data-tour="ideas">
          <Target size={18} />
          {IDEAS[lang].nav}
          {stats?.open ? (
            <span className="ml-auto rounded-full border-2 border-line bg-yellow px-1.5 text-xs font-black text-[#1b1714] tabular-nums">
              {stats.open}
            </span>
          ) : null}
        </Link>
        <Link href="/settings" className={navItem("/settings", pathname.startsWith("/settings"))}>
          <Settings size={18} />
          {t.settings}
        </Link>
        {me?.role === "owner" ? (
          <>
            <Link href="/analytics" className={navItem("/analytics", pathname.startsWith("/analytics"))}>
              <BarChart3 size={18} />
              {t.analytics}
            </Link>
            <Link href="/admin" className={navItem("/admin", pathname.startsWith("/admin"))}>
              <Shield size={18} />
              {t.admin}
            </Link>
          </>
        ) : null}
        <button className={`${navItem("", false)} w-full`} onClick={() => void signOut()}>
          <LogOut size={18} />
          {t.signOut}
        </button>
        <p className="truncate px-3 pt-2 text-xs text-muted">{me?.email}</p>
      </div>
      <div className="h-24 shrink-0 overflow-hidden border-t-[3px] border-line">
        <Landscape variant={dark ? "night" : "day"} showSun={false} className="h-full w-full" />
      </div>
    </>
  );
}
