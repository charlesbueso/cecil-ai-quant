"use client";

import { Bell, BellRing, CheckCheck, ExternalLink, KeyRound, MessageSquareText, Newspaper, Sunrise, Target, TrendingUp } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { Shell } from "@/components/Shell";
import { api, type Notification } from "@/lib/api";
import { timeAgo } from "@/lib/i18n";
import { isExternal, openLink } from "@/lib/links";

export default function InboxPage() {
  return (
    <Shell>
      <Inbox />
    </Shell>
  );
}

function KindIcon({ kind }: { kind: string }) {
  const Icon =
    kind === "idea" ? Target : kind === "brief" ? Sunrise : kind === "access" ? KeyRound
    : kind === "alert" ? TrendingUp : kind === "system" ? MessageSquareText
    : kind === "price" ? BellRing : kind === "news" ? Newspaper : Bell;
  const bg =
    kind === "idea" ? "bg-[#9fd9b0]" : kind === "brief" ? "bg-yellow" : kind === "access" ? "bg-pink"
    : kind === "alert" ? "bg-orange" : kind === "system" ? "bg-sky"
    : kind === "price" ? "bg-[#9fd9b0]" : kind === "news" ? "bg-sky" : "bg-yellow";
  return (
    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-full border-2 border-line text-[#1b1714] ${bg}`}>
      <Icon size={17} />
    </span>
  );
}

function Inbox() {
  const { t, lang, unread, setUnread, handleError } = useApp();
  const router = useRouter();
  const [items, setItems] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);
  const [more, setMore] = useState(false);

  const load = useCallback(
    async (before?: number) => {
      try {
        const res = await api.notifications(before);
        setItems((xs) => (before ? [...xs, ...res.items] : res.items));
        setMore(res.items.length === 50);
        setUnread(res.unread);
      } catch (err) {
        handleError(err);
      } finally {
        setLoading(false);
      }
    },
    [handleError, setUnread],
  );

  // (Re)load when the page opens and whenever a new notification arrives.
  useEffect(() => {
    let alive = true;
    api
      .notifications()
      .then((res) => {
        if (!alive) return;
        setItems(res.items);
        setMore(res.items.length === 50);
        setUnread(res.unread);
      })
      .catch(handleError)
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [unread, handleError, setUnread]);

  useEffect(() => {
    document.title = `${t.inbox} · Cecil`;
  }, [t]);

  async function open(n: Notification) {
    if (!n.read_at) {
      try {
        const res = await api.markRead([n.id]);
        setUnread(res.unread);
        setItems((xs) =>
          xs.map((x) => (x.id === n.id ? { ...x, read_at: new Date().toISOString() } : x)),
        );
      } catch (err) {
        handleError(err);
      }
    }
    if (n.link) openLink(n.link, router.push);
  }

  async function markAll() {
    try {
      const res = await api.markRead();
      setUnread(res.unread);
      const now = new Date().toISOString();
      setItems((xs) => xs.map((x) => ({ ...x, read_at: x.read_at ?? now })));
    } catch (err) {
      handleError(err);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-2xl px-4 py-8 sm:px-6 sm:py-12">
        <div className="mb-6 flex items-center justify-between gap-4">
          <h1 className="font-display text-4xl font-black tracking-tight">{t.inbox}</h1>
          {unread > 0 ? (
            <button className="btn btn-quiet text-sm" onClick={() => void markAll()}>
              <CheckCheck size={16} />
              {t.markAllRead}
            </button>
          ) : null}
        </div>

        {loading ? null : items.length === 0 ? (
          <p className="card px-5 py-12 text-center text-muted">{t.inboxEmpty}</p>
        ) : (
          <ul className="card divide-y-2 divide-line-soft overflow-hidden">
            {items.map((n) => (
              <li key={n.id}>
                <button
                  onClick={() => void open(n)}
                  className="flex w-full items-start gap-3.5 px-4 py-3.5 text-left transition-colors hover:bg-surface-2"
                >
                  <KindIcon kind={n.kind} />
                  <div className="min-w-0 flex-1">
                    <p className={n.read_at ? "text-muted" : "font-bold"}>{n.title}</p>
                    {n.body ? (
                      <p className="mt-0.5 line-clamp-2 text-sm text-muted">{n.body}</p>
                    ) : null}
                    <p className="mt-1 flex items-center gap-1 text-xs text-muted">
                      {timeAgo(n.created_at, lang)}
                      {n.link && isExternal(n.link) ? (
                        <>
                          {" · "}
                          <ExternalLink size={11} aria-hidden /> {lang === "es" ? "Abre la noticia" : "Opens the article"}
                        </>
                      ) : null}
                    </p>
                  </div>
                  {!n.read_at ? (
                    <span className="mt-2 h-3 w-3 shrink-0 rounded-full border-2 border-line bg-red" aria-hidden />
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
        )}

        {more ? (
          <div className="mt-4 text-center">
            <button
              className="btn btn-quiet text-sm"
              onClick={() => void load(items[items.length - 1]?.id)}
            >
              {t.loadMore}
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );
}
