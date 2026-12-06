"use client";

import {
  createContext,
  use,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { browser } from "react-dom";
import {
  api,
  ApiError,
  getToken,
  onAuthFailure,
  OfflineError,
  readSSE,
  setToken,
  type ConversationSummary,
  type Lang,
  type Me,
  type Notification,
} from "@/lib/api";
import { dictionaries, guessLang, type Dict } from "@/lib/i18n";
import { Offline } from "./Offline";
import { Splash } from "./Splash";

interface Toast {
  id: number;
  title: string;
  body?: string;
  link?: string | null;
}

interface AppState {
  me: Me | null;
  lang: Lang;
  t: Dict;
  setLang: (lang: Lang) => Promise<void>;
  signIn: (token: string, user: Me) => void;
  signOut: () => Promise<void>;
  refreshMe: () => Promise<void>;
  unread: number;
  setUnread: (n: number) => void;
  conversations: ConversationSummary[];
  refreshConversations: () => Promise<void>;
  toasts: Toast[];
  pushToast: (t: Omit<Toast, "id">) => void;
  dismissToast: (id: number) => void;
  /** Mark the server unreachable (shows the offline screen until it's back). */
  reportOffline: () => void;
  /** Wraps a failing call: offline -> offline screen, otherwise a toast. */
  handleError: (err: unknown) => void;
}

const Ctx = createContext<AppState | null>(null);

export function useApp(): AppState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useApp outside AppProvider");
  return ctx;
}

type Phase = "checking" | "offline" | "ready";

export function AppProvider({ children }: { children: React.ReactNode }) {
  // Everything below reads localStorage and talks to the API from the browser,
  // so skip prerendering; the Suspense fallback (Splash) is the static HTML.
  use(browser("Cecil keeps its session in localStorage and talks to the API from the browser."));

  const [phase, setPhase] = useState<Phase>("checking");
  const [me, setMe] = useState<Me | null>(null);
  const [lang, setLangState] = useState<Lang>(() => guessLang());
  const [unread, setUnread] = useState(0);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const toastId = useRef(0);

  const t = dictionaries[lang];

  const applyLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem("cecil.lang", l);
    document.documentElement.lang = l;
  }, []);

  const pushToast = useCallback((toast: Omit<Toast, "id">) => {
    const id = ++toastId.current;
    setToasts((ts) => [...ts.slice(-3), { ...toast, id }]);
    setTimeout(() => setToasts((ts) => ts.filter((x) => x.id !== id)), 7000);
  }, []);
  const dismissToast = useCallback(
    (id: number) => setToasts((ts) => ts.filter((x) => x.id !== id)),
    [],
  );

  const reportOffline = useCallback(() => setPhase("offline"), []);

  const handleError = useCallback(
    (err: unknown) => {
      if (err instanceof OfflineError) setPhase("offline");
      else if (err instanceof ApiError && err.status === 401) return; // handled by auth listener
      else if ((err as Error)?.name === "AbortError") return;
      else
        pushToast({
          title: err instanceof ApiError ? err.message : dictionaries[lang].somethingWrong,
        });
    },
    [pushToast, lang],
  );

  const dropSession = useCallback(() => {
    setToken(null);
    setMe(null);
    setConversations([]);
    setUnread(0);
  }, []);

  const refreshConversations = useCallback(async () => {
    if (!getToken()) return;
    try {
      setConversations(await api.conversations());
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  // Restore the session this browser has (if any), once the server answered.
  const restore = useCallback(async () => {
    if (getToken()) {
      try {
        const [user, convs] = await Promise.all([api.me(), api.conversations()]);
        setMe(user);
        setUnread(user.unread);
        setConversations(convs);
        applyLang(user.lang);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) dropSession();
        else throw err;
      }
    }
    setPhase("ready");
  }, [applyLang, dropSession]);

  // Is the server up? Then restore the session.
  const check = useCallback(
    () =>
      api
        .health()
        .then(restore)
        .catch(() => setPhase("offline")),
    [restore],
  );

  useEffect(() => {
    // service worker: push notifications (and installability)
    void import("@/lib/push").then((m) => m.registerSW());
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    api
      .health()
      .then(restore)
      .catch(() => setPhase("offline"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Any 401 on an authenticated call -> drop the session.
  useEffect(() => onAuthFailure(dropSession), [dropSession]);

  const refreshMe = useCallback(async () => {
    try {
      const user = await api.me();
      setMe(user);
      setUnread(user.unread);
    } catch (err) {
      handleError(err);
    }
  }, [handleError]);

  const signIn = useCallback(
    (token: string, user: Me) => {
      setToken(token);
      setMe(user);
      setUnread(user.unread);
      applyLang(user.lang);
      void refreshConversations();
    },
    [applyLang, refreshConversations],
  );

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      /* the session is dropped locally either way */
    }
    dropSession();
  }, [dropSession]);

  const setLang = useCallback(
    async (l: Lang) => {
      applyLang(l);
      if (me) {
        try {
          setMe(await api.patchMe({ lang: l }));
        } catch (err) {
          handleError(err);
        }
      }
    },
    [applyLang, me, handleError],
  );

  // Live notifications while signed in (reconnects with backoff).
  useEffect(() => {
    if (!me || phase !== "ready") return;
    const ctrl = new AbortController();
    let delay = 2000;
    let stopped = false;

    (async () => {
      while (!stopped) {
        try {
          const res = await api.notificationStream(ctrl.signal);
          delay = 2000;
          for await (const ev of readSSE<{
            type: string;
            unread?: number;
            item?: Notification;
          }>(res, ctrl.signal)) {
            if (ev.type === "hello" && typeof ev.unread === "number") setUnread(ev.unread);
            if (ev.type === "notification" && ev.item) {
              const item = ev.item;
              setUnread((n) => n + 1);
              pushToast({ title: item.title, body: item.body, link: item.link });
            }
          }
        } catch (err) {
          if (stopped || (err as Error)?.name === "AbortError") return;
          if (err instanceof ApiError && err.status === 401) return;
        }
        if (stopped) return;
        await new Promise((r) => setTimeout(r, delay));
        delay = Math.min(delay * 2, 30000);
        // If the stream keeps failing, check whether the whole server is gone.
        if (delay >= 16000) {
          try {
            await api.health();
          } catch {
            if (!stopped) setPhase("offline");
            return;
          }
        }
      }
    })();

    return () => {
      stopped = true;
      ctrl.abort();
    };
  }, [me?.id, phase, pushToast]); // eslint-disable-line react-hooks/exhaustive-deps

  const value = useMemo<AppState>(
    () => ({
      me,
      lang,
      t,
      setLang,
      signIn,
      signOut,
      refreshMe,
      unread,
      setUnread,
      conversations,
      refreshConversations,
      toasts,
      pushToast,
      dismissToast,
      reportOffline,
      handleError,
    }),
    [
      me,
      lang,
      t,
      setLang,
      signIn,
      signOut,
      refreshMe,
      unread,
      conversations,
      refreshConversations,
      toasts,
      pushToast,
      dismissToast,
      reportOffline,
      handleError,
    ],
  );

  if (phase === "checking") return <Splash />;
  if (phase === "offline") return <Offline t={t} onRetry={check} />;

  return <Ctx value={value}>{children}</Ctx>;
}
