"use client";

import {
  BarChart3,
  Bell,
  LogOut,
  Menu,
  MessagesSquare,
  PanelLeftClose,
  PanelLeftOpen,
  PenLine,
  Settings,
  Shield,
  Target,
  Trash2,
  Wallet,
  X,
} from "lucide-react";
import { IDEAS } from "./ideas/copy";
import { useIdeas } from "./ideas/useIdeas";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Lang } from "@/lib/api";
import { useApp } from "./AppProvider";
import { Landscape } from "./Landscape";
import { Onboarding } from "./onboarding/Onboarding";
import { Logo, Wordmark } from "./Logo";
import { useDark } from "@/lib/useDark";
import { Splash } from "./Splash";

// ── Layout preferences (per device) ──────────────────────────────────

const KEY = "cecil.layout";
const MIN_W = 232;
const MAX_W = 520;
const DEFAULT_W = 288;
const SNAP_COLLAPSE_W = 170; // drag the edge narrower than this and the sidebar folds into the rail
const SNAP_COMPACT_H = 120; // drag the menu shorter than this and it becomes a row of icons
const MIN_LIST_H = 120; // the conversation list always keeps at least this much

interface Layout {
  collapsed: boolean; // desktop: icon rail instead of the full sidebar
  width: number; // desktop sidebar width
  menuH: number | null; // height of the menu block (Bandeja, Ideas, Ajustes…); null = natural
  menuCompact: boolean; // menu as a single row of icons
}
const DEFAULT: Layout = { collapsed: false, width: DEFAULT_W, menuH: null, menuCompact: false };

function loadLayout(): Layout {
  if (typeof window === "undefined") return DEFAULT;
  try {
    const saved = { ...DEFAULT, ...JSON.parse(localStorage.getItem(KEY) || "{}") } as Layout;
    return { ...saved, width: clamp(saved.width, MIN_W, MAX_W) };
  } catch {
    return DEFAULT;
  }
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

const COPY: Record<Lang, Record<string, string>> = {
  es: {
    collapse: "Ocultar barra (Ctrl+B)",
    expand: "Mostrar barra (Ctrl+B)",
    resizeW: "Arrastra para cambiar el ancho · doble clic para restablecer",
    resizeH: "Arrastra para dar más espacio a las conversaciones o al menú · doble clic para restablecer",
    close: "Cerrar menú",
  },
  en: {
    collapse: "Hide sidebar (Ctrl+B)",
    expand: "Show sidebar (Ctrl+B)",
    resizeW: "Drag to change the width · double-click to reset",
    resizeH: "Drag to give more room to conversations or the menu · double-click to reset",
    close: "Close menu",
  },
};

/** Follow a pointer drag on a handle; `onMove` gets the distance from where it started. */
function useDrag(onMove: (dx: number, dy: number) => void, onEnd?: () => void) {
  const [dragging, setDragging] = useState(false);
  const start = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    e.preventDefault();
    const x0 = e.clientX;
    const y0 = e.clientY;
    const el = e.currentTarget as HTMLElement;
    el.setPointerCapture(e.pointerId);
    setDragging(true);
    document.body.style.userSelect = "none";
    let frame = 0;
    const move = (ev: PointerEvent) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => onMove(ev.clientX - x0, ev.clientY - y0));
    };
    const up = () => {
      cancelAnimationFrame(frame);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", up);
      document.body.style.userSelect = "";
      setDragging(false);
      onEnd?.();
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  };
  return { dragging, start };
}

// ── Shell ────────────────────────────────────────────────────────────

/** Signed-in layout: sidebar + content. Redirects to /login without a session. */
export function Shell({ children }: { children: React.ReactNode }) {
  const { me, lang } = useApp();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [layout, setLayout] = useState<Layout>(loadLayout);
  const c = COPY[lang];

  useEffect(() => {
    if (!me) router.replace("/login");
  }, [me, router]);

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(layout));
  }, [layout]);

  const patch = useCallback((p: Partial<Layout>) => setLayout((l) => ({ ...l, ...p })), []);

  // Ctrl/⌘+B folds the desktop sidebar; Escape closes the phone drawer.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "b") {
        if (window.matchMedia("(min-width: 64rem)").matches) {
          e.preventDefault();
          setLayout((l) => ({ ...l, collapsed: !l.collapsed }));
        }
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // Desktop width drag (folds into the rail when dragged very narrow).
  const w0 = useRef(layout.width);
  const widthDrag = useDrag(
    (dx) => {
      const w = w0.current + dx;
      if (w < SNAP_COLLAPSE_W) patch({ collapsed: true });
      else patch({ collapsed: false, width: clamp(w, MIN_W, Math.min(MAX_W, window.innerWidth * 0.5)) });
    },
  );

  if (!me) return <Splash />;

  return (
    <div className="flex h-dvh overflow-hidden pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      {/* Desktop sidebar: full (resizable) or a rail of icons */}
      <aside
        style={layout.collapsed ? undefined : { width: layout.width }}
        className={`relative hidden shrink-0 border-r-[3px] border-line bg-surface lg:flex lg:flex-col ${
          layout.collapsed ? "w-[72px]" : ""
        } ${widthDrag.dragging ? "" : "transition-[width] duration-200 ease-out motion-reduce:transition-none"}`}
      >
        {layout.collapsed ? (
          <Rail onExpand={() => patch({ collapsed: false })} />
        ) : (
          <>
            <Sidebar layout={layout} patch={patch} onCollapse={() => patch({ collapsed: true })} />
            <div
              role="separator"
              aria-orientation="vertical"
              aria-label={c.resizeW}
              aria-valuemin={MIN_W}
              aria-valuemax={MAX_W}
              aria-valuenow={layout.width}
              tabIndex={0}
              title={c.resizeW}
              onPointerDown={(e) => {
                w0.current = layout.width;
                widthDrag.start(e);
              }}
              onDoubleClick={() => patch({ width: DEFAULT_W })}
              onKeyDown={(e) => {
                if (e.key === "ArrowLeft") patch({ width: clamp(layout.width - 24, MIN_W, MAX_W) });
                else if (e.key === "ArrowRight") patch({ width: clamp(layout.width + 24, MIN_W, MAX_W) });
                else return;
                e.preventDefault();
              }}
              className="group absolute inset-y-0 -right-[9px] z-20 w-4 cursor-col-resize touch-none outline-none"
            >
              <span
                className={`absolute inset-y-0 left-1/2 w-[3px] -translate-x-1/2 transition-colors ${
                  widthDrag.dragging ? "bg-orange" : "bg-transparent group-hover:bg-orange/70 group-focus-visible:bg-orange"
                }`}
              />
            </div>
          </>
        )}
      </aside>

      {/* Phone/tablet drawer */}
      {open ? <Drawer onClose={() => setOpen(false)} layout={layout} patch={patch} /> : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <MobileBar onMenu={() => setOpen(true)} />
        {children}
      </div>
      {!me.onboarded ? <Onboarding /> : null}
    </div>
  );
}

function Drawer({ onClose, layout, patch }: { onClose: () => void; layout: Layout; patch: (p: Partial<Layout>) => void }) {
  const { lang } = useApp();
  const [dx, setDx] = useState(0);
  const touch = useRef<{ x: number; y: number; horizontal: boolean | null } | null>(null);

  return (
    <div className="fixed inset-0 z-40 lg:hidden">
      <button
        aria-label={COPY[lang].close}
        className="absolute inset-0 bg-[#1b1714]/40 transition-opacity"
        style={{ opacity: 1 + dx / 320 }}
        onClick={onClose}
      />
      <aside
        style={dx ? { transform: `translateX(${dx}px)`, transition: "none" } : undefined}
        className="absolute inset-y-0 left-0 flex w-[86%] max-w-[22rem] animate-rise flex-col border-r-[3px] border-line bg-surface pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] transition-transform duration-200"
        onClick={(e) => {
          // Close the drawer when a link inside it is followed.
          if ((e.target as HTMLElement).closest("a")) onClose();
        }}
        // Swipe left to close (only when the gesture is clearly horizontal).
        onTouchStart={(e) => {
          if ((e.target as HTMLElement).closest("[role=separator]")) return;
          touch.current = { x: e.touches[0].clientX, y: e.touches[0].clientY, horizontal: null };
        }}
        onTouchMove={(e) => {
          const t = touch.current;
          if (!t) return;
          const mx = e.touches[0].clientX - t.x;
          const my = e.touches[0].clientY - t.y;
          if (t.horizontal === null && Math.abs(mx) + Math.abs(my) > 10) t.horizontal = Math.abs(mx) > Math.abs(my);
          if (t.horizontal) setDx(Math.min(0, mx));
        }}
        onTouchEnd={() => {
          const close = dx < -80;
          touch.current = null;
          setDx(0);
          if (close) onClose();
        }}
      >
        <Sidebar layout={layout} patch={patch} onClose={onClose} />
      </aside>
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

function Badge({ n, tone = "alert" }: { n: number; tone?: "alert" | "count" }) {
  return (
    <span
      className={`absolute -top-1 -right-1 grid h-[18px] min-w-[18px] place-items-center rounded-full border-2 border-line px-1 text-[10px] font-bold ${
        tone === "count" ? "bg-yellow text-[#1b1714]" : "bg-red text-white"
      }`}
    >
      {n > 99 ? "99+" : n}
    </span>
  );
}

// ── Menu items (shared by the full sidebar, the compact row and the rail) ──

interface MenuItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ size?: number }>;
  badge?: number;
  count?: number;
  tour?: string;
}

function useMenu(): MenuItem[] {
  const { me, t, unread, lang } = useApp();
  const { stats } = useIdeas();
  const items: MenuItem[] = [
    { href: "/inbox", label: t.inbox, icon: Bell, badge: unread, tour: "inbox" },
    { href: "/ideas", label: IDEAS[lang].nav, icon: Target, count: stats?.open, tour: "ideas" },
    { href: "/settings", label: t.settings, icon: Settings },
  ];
  if (me?.role === "owner") {
    items.push({ href: "/finanzas", label: lang === "es" ? "Mis finanzas" : "My finances", icon: Wallet });
    items.push({ href: "/analytics", label: t.analytics, icon: BarChart3 });
    items.push({ href: "/admin", label: t.admin, icon: Shield });
  }
  return items;
}

const iconItem = (active: boolean) =>
  `icon-btn relative h-11 w-11 border-2 ${
    active ? "border-line bg-yellow text-[#1b1714] shadow-[2px_2px_0_var(--line)]" : "border-transparent"
  }`;

/** Desktop collapsed sidebar: icons only. */
function Rail({ onExpand }: { onExpand: () => void }) {
  const { t, lang, signOut } = useApp();
  const pathname = usePathname();
  const items = useMenu();
  const c = COPY[lang];
  return (
    <div className="flex h-full flex-col items-center gap-1.5 py-3">
      <Link href="/chat" className="mb-1 grid place-items-center" aria-label="Cecil">
        <Logo size={40} />
      </Link>
      <button className="icon-btn h-11 w-11" aria-label={c.expand} title={c.expand} onClick={onExpand}>
        <PanelLeftOpen size={19} />
      </button>
      <Link href="/chat" className="btn btn-primary h-11 w-11 p-0" aria-label={t.newChat} title={t.newChat} data-tour="new-chat">
        <PenLine size={18} />
      </Link>
      <button className="icon-btn h-11 w-11" aria-label={t.conversations} title={t.conversations} onClick={onExpand}>
        <MessagesSquare size={19} />
      </button>
      <div className="flex-1" />
      {items.map((it) => (
        <Link
          key={it.href}
          href={it.href}
          className={iconItem(pathname.startsWith(it.href))}
          aria-label={it.label}
          title={it.label}
          data-tour={it.tour}
        >
          <it.icon size={19} />
          {it.badge ? <Badge n={it.badge} /> : it.count ? <Badge n={it.count} tone="count" /> : null}
        </Link>
      ))}
      <button className="icon-btn h-11 w-11" aria-label={t.signOut} title={t.signOut} onClick={() => void signOut()}>
        <LogOut size={19} />
      </button>
    </div>
  );
}

// ── Full sidebar ─────────────────────────────────────────────────────

function Sidebar({
  layout,
  patch,
  onClose,
  onCollapse,
}: {
  layout: Layout;
  patch: (p: Partial<Layout>) => void;
  onClose?: () => void;
  onCollapse?: () => void;
}) {
  const { me, t, lang, conversations, refreshConversations, signOut, handleError } = useApp();
  const pathname = usePathname();
  const params = useSearchParams();
  const router = useRouter();
  const activeId = pathname.startsWith("/chat") ? Number(params.get("c")) || null : null;
  const dark = useDark();
  const items = useMenu();
  const c = COPY[lang];

  const root = useRef<HTMLDivElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const h0 = useRef(0);

  // Splitter between the conversation list and the menu block.
  const maxMenuH = () => {
    const total = root.current?.getBoundingClientRect().height ?? 800;
    return Math.max(SNAP_COMPACT_H, total - MIN_LIST_H - 140); // 140 ≈ logo + "new chat"
  };
  const heightDrag = useDrag((_, dy) => {
    const h = h0.current - dy;
    if (h < SNAP_COMPACT_H) patch({ menuCompact: true, menuH: null });
    else patch({ menuCompact: false, menuH: clamp(h, SNAP_COMPACT_H, maxMenuH()) });
  });
  const nudge = (delta: number) => {
    const h = (menu.current?.getBoundingClientRect().height ?? 300) + delta;
    if (h < SNAP_COMPACT_H) patch({ menuCompact: true, menuH: null });
    else patch({ menuCompact: false, menuH: clamp(h, SNAP_COMPACT_H, maxMenuH()) });
  };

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

  const navItem = (active: boolean) =>
    `flex items-center gap-3 rounded-xl border-2 px-3 py-2 text-[0.95rem] font-semibold transition-colors ${
      active
        ? "border-line bg-yellow text-[#1b1714] shadow-[2px_2px_0_var(--line)]"
        : "border-transparent text-ink/80 hover:bg-surface-2 hover:text-ink"
    }`;

  const sized = layout.menuH !== null && !layout.menuCompact;

  return (
    <div ref={root} className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-2 px-4 pt-4 pb-3">
        <Link href="/chat" className="min-w-0">
          <Wordmark />
        </Link>
        {onClose ? (
          <button className="icon-btn" aria-label={c.close} onClick={onClose}>
            <X size={18} />
          </button>
        ) : onCollapse ? (
          <button className="icon-btn" aria-label={c.collapse} title={c.collapse} onClick={onCollapse}>
            <PanelLeftClose size={19} />
          </button>
        ) : null}
      </div>

      <div className="px-3">
        <Link href="/chat" className="btn btn-primary w-full justify-start" data-tour="new-chat">
          <PenLine size={17} />
          {t.newChat}
        </Link>
      </div>

      <nav className="mt-5 min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-2">
        <p className="kicker px-3 pb-2 text-muted">{t.conversations}</p>
        {conversations.length === 0 ? (
          <p className="px-3 text-sm text-muted">{t.noConversations}</p>
        ) : (
          <ul className="space-y-0.5">
            {conversations.map((conv) => (
              <li key={conv.id} className="group relative">
                <Link
                  href={`/chat?c=${conv.id}`}
                  className={`touch-target block truncate rounded-xl border-2 py-2 pr-11 pl-3 text-[0.93rem] leading-[1.6] transition-colors ${
                    activeId === conv.id
                      ? "border-line bg-yellow font-semibold text-[#1b1714] shadow-[2px_2px_0_var(--line)]"
                      : "border-transparent text-ink/85 hover:bg-surface-2"
                  }`}
                  title={conv.title ?? ""}
                >
                  {conv.title || "…"}
                </Link>
                <button
                  aria-label={t.delete}
                  className="icon-btn absolute top-1/2 right-1 -translate-y-1/2 opacity-0 group-hover:opacity-100 focus:opacity-100 [@media(hover:none)]:opacity-60"
                  onClick={() => void remove(conv.id)}
                >
                  <Trash2 size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
      </nav>

      {/* Drag up for a bigger menu, down for more conversations (and a row of icons) */}
      <div
        role="separator"
        aria-orientation="horizontal"
        aria-label={c.resizeH}
        tabIndex={0}
        title={c.resizeH}
        onPointerDown={(e) => {
          h0.current = menu.current?.getBoundingClientRect().height ?? 0;
          heightDrag.start(e);
        }}
        onDoubleClick={() => patch({ menuH: null, menuCompact: false })}
        onKeyDown={(e) => {
          if (e.key === "ArrowUp") nudge(32);
          else if (e.key === "ArrowDown") nudge(-32);
          else if (e.key === "Enter") patch({ menuCompact: !layout.menuCompact, menuH: null });
          else return;
          e.preventDefault();
        }}
        className="group relative z-10 -my-2 flex h-5 shrink-0 cursor-row-resize touch-none items-center justify-center outline-none"
      >
        <span className="absolute inset-x-0 top-1/2 h-[3px] -translate-y-1/2 bg-line" />
        <span
          className={`relative h-2 w-12 rounded-full border-2 border-line transition-colors ${
            heightDrag.dragging ? "bg-orange" : "bg-surface group-hover:bg-yellow group-focus-visible:bg-yellow"
          }`}
        />
      </div>

      <div
        ref={menu}
        style={sized ? { height: layout.menuH! } : undefined}
        className={`flex shrink-0 flex-col ${sized ? "min-h-0" : ""}`}
      >
        {layout.menuCompact ? (
          <div className="flex flex-wrap items-center justify-center gap-1 px-2 py-2.5">
            {items.map((it) => (
              <Link
                key={it.href}
                href={it.href}
                className={iconItem(pathname.startsWith(it.href))}
                aria-label={it.label}
                title={it.label}
                data-tour={it.tour}
              >
                <it.icon size={19} />
                {it.badge ? <Badge n={it.badge} /> : it.count ? <Badge n={it.count} tone="count" /> : null}
              </Link>
            ))}
            <button className="icon-btn h-11 w-11" aria-label={t.signOut} title={t.signOut} onClick={() => void signOut()}>
              <LogOut size={19} />
            </button>
          </div>
        ) : (
          <>
            <div className={`space-y-1 px-3 pt-3 pb-3 ${sized ? "min-h-0 shrink overflow-y-auto" : ""}`}>
              {items.map((it) => (
                <Link key={it.href} href={it.href} className={navItem(pathname.startsWith(it.href))} data-tour={it.tour}>
                  <span className="relative">
                    <it.icon size={18} />
                    {it.badge ? <Badge n={it.badge} /> : null}
                  </span>
                  {it.label}
                  {it.count ? (
                    <span className="ml-auto rounded-full border-2 border-line bg-yellow px-1.5 text-xs font-black text-[#1b1714] tabular-nums">
                      {it.count}
                    </span>
                  ) : null}
                </Link>
              ))}
              <button className={`${navItem(false)} w-full`} onClick={() => void signOut()}>
                <LogOut size={18} />
                {t.signOut}
              </button>
              <p className="truncate px-3 pt-2 text-xs text-muted">{me?.email}</p>
            </div>
            <div className={`overflow-hidden border-t-[3px] border-line ${sized ? "min-h-0 flex-1 basis-0" : "h-24 shrink-0"}`}>
              <Landscape variant={dark ? "night" : "day"} showSun={false} className="h-full w-full" />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
