"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { Composer, type SendPayload } from "@/components/chat/Composer";
import {
  AssistantMessage,
  newLiveTurn,
  UserMessage,
  type LiveTurn,
} from "@/components/chat/Messages";
import { Shell } from "@/components/Shell";
import { MarketRail, Today } from "@/components/today/Today";
import { api, ApiError, OfflineError, readSSE, type Message, type TurnEvent } from "@/lib/api";

export default function ChatPage() {
  return (
    <Shell>
      <ChatRoute />
    </Shell>
  );
}

function ChatRoute() {
  const param = useSearchParams().get("c");
  const convId = param ? Number(param) || null : null;
  // A fresh Chat per conversation: switching conversations resets all state, and
  // unmounting stops reading a running turn (the server finishes it and notifies).
  return <Chat key={convId ?? "new"} convId={convId} />;
}

// When the first answer creates a conversation, the URL changes to ?c=<id> and Chat
// remounts; hand the messages already on screen to the new instance (no refetch/flicker).
let handoff: { id: number; messages: Message[] } | null = null;

function takeHandoff(id: number | null): Message[] | null {
  if (id === null || handoff?.id !== id) return null;
  const msgs = handoff.messages;
  handoff = null;
  return msgs;
}

function reduce(live: LiveTurn, ev: TurnEvent): LiveTurn {
  switch (ev.type) {
    case "step": {
      const step = { id: ev.id, label: ev.label, status: ev.status, ms: ev.ms };
      const exists = live.steps.some((s) => s.id === ev.id);
      return {
        ...live,
        steps: exists
          ? live.steps.map((s) => (s.id === ev.id ? step : s))
          : [...live.steps, step],
      };
    }
    case "route":
      return { ...live, route: ev };
    case "thinking":
      return { ...live, thinking: live.thinking + ev.delta };
    case "text":
      return { ...live, text: live.text + ev.delta };
    case "chart":
      return { ...live, charts: [...live.charts, ev.chart] };
    case "plan":
      return { ...live, plans: [...live.plans, ev.plan] };
    case "alert":
      return { ...live, alerts: [...live.alerts.filter((a) => a.id !== ev.alert.id), ev.alert] };
    case "clarify":
      return { ...live, clarify: { question: ev.question, options: ev.options } };
    case "notice":
      return { ...live, notices: [...live.notices, ev.message] };
    case "error":
      return { ...live, error: ev.message };
    default:
      return live;
  }
}

function Chat({ convId }: { convId: number | null }) {
  const { t, handleError, refreshConversations, refreshMe, conversations } = useApp();
  const router = useRouter();

  const [handed] = useState(() => takeHandoff(convId));
  const [messages, setMessages] = useState<Message[]>(handed ?? []);
  const [live, setLive] = useState<LiveTurn | null>(null);
  const [loading, setLoading] = useState(convId !== null && !handed);
  const [missing, setMissing] = useState(false);
  const liveRef = useRef<LiveTurn | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const messagesRef = useRef<Message[]>(messages);
  const scroller = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  // Load the conversation once (unless it was handed over).
  useEffect(() => {
    if (convId === null || handed) return;
    let alive = true;
    api
      .conversation(convId)
      .then((c) => alive && setMessages(c.messages))
      .catch((err) => {
        if (!alive) return;
        if (err instanceof ApiError && err.status === 404) setMissing(true);
        else handleError(err);
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [convId, handed, handleError]);

  useEffect(() => () => abortRef.current?.abort(), []);

  // A question handed over by the onboarding ("?ask=..."): send it once, then clean the URL.
  const askParam = useSearchParams().get("ask");
  const asked = useRef(false);

  // Tab title follows the conversation.
  useEffect(() => {
    const title = conversations.find((c) => c.id === convId)?.title;
    document.title = title ? `${title} · Cecil` : "Cecil";
  }, [conversations, convId]);

  // Keep the view pinned to the bottom while content streams, unless the user scrolled up.
  useEffect(() => {
    const el = scroller.current;
    // Only once there's a conversation: the welcome screen must start at the top.
    if (el && stick.current && (messages.length > 0 || live)) el.scrollTop = el.scrollHeight;
  }, [messages, live]);

  const send = useCallback(
    async ({ text, attachments, deepDive }: SendPayload) => {
      if (liveRef.current) return;
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      stick.current = true;
      setMessages((ms) => [
        ...ms,
        { id: `local-${Date.now()}`, role: "user", text, attachments },
      ]);
      const apply = (ev: TurnEvent) => {
        if (!liveRef.current) return;
        liveRef.current = reduce(liveRef.current, ev);
        setLive(liveRef.current);
      };
      liveRef.current = newLiveTurn();
      setLive(liveRef.current);

      let finished = false;
      try {
        const res = await api.chat(
          { conversation_id: convId, text, attachments, deep_dive: deepDive },
          ctrl.signal,
        );
        for await (const ev of readSSE<TurnEvent>(res, ctrl.signal)) {
          if (ev.type === "ping") continue;
          if (ev.type === "done") {
            finished = true;
            const l = liveRef.current!;
            const answer: Message = {
              id: ev.message_id ?? `local-a-${Date.now()}`,
              role: "assistant",
              text: l.text,
              charts: l.charts,
              plans: l.plans,
              alerts: l.alerts,
              steps: l.steps,
              route: l.route?.route,
              model: l.route?.model,
              cost_usd: ev.cost_usd,
              clarify: l.clarify ?? undefined,
              notices: l.notices,
              error: l.error,
            };
            setMessages((ms) => [...ms, answer]);
            liveRef.current = null;
            setLive(null);
            if (convId === null) {
              // messagesRef already holds the user message (rendered while streaming).
              handoff = { id: ev.conversation_id, messages: [...messagesRef.current, answer] };
              router.replace(`/chat?c=${ev.conversation_id}`);
            }
            void refreshConversations();
            void refreshMe();
            continue;
          }
          apply(ev);
        }
        if (!finished && !ctrl.signal.aborted) apply({ type: "error", message: t.somethingWrong });
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
        if (err instanceof OfflineError) {
          handleError(err);
          return;
        }
        apply({
          type: "error",
          message: err instanceof ApiError ? err.message : t.somethingWrong,
        });
      } finally {
        if (abortRef.current === ctrl) abortRef.current = null;
        // A failed turn stays on screen as a finished message with its error.
        if (liveRef.current && !ctrl.signal.aborted) {
          const l = liveRef.current;
          setMessages((ms) => [
            ...ms,
            {
              id: `local-e-${Date.now()}`,
              role: "assistant",
              text: l.text,
              charts: l.charts,
              steps: l.steps,
              notices: l.notices,
              error: l.error,
            },
          ]);
          liveRef.current = null;
          setLive(null);
        }
      }
    },
    [convId, router, refreshConversations, refreshMe, handleError, t],
  );

  useEffect(() => {
    if (!askParam || asked.current || convId !== null) return;
    asked.current = true;
    window.history.replaceState(null, "", "/chat/");
    void send({ text: askParam, attachments: [], deepDive: false });
  }, [askParam, convId, send]);

  const busy = live !== null;
  const empty = !loading && !missing && messages.length === 0 && !live;
  const lastIndex = messages.length - 1;

  return (
    <div className="flex min-h-0 flex-1">
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div
        ref={scroller}
        className="min-h-0 flex-1 overflow-y-auto"
        onScroll={(e) => {
          const el = e.currentTarget;
          stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
      >
        <div
          className={`mx-auto w-full px-3 py-5 sm:px-6 sm:py-10 ${
            empty
              ? "max-w-3xl xl:max-w-6xl 2xl:max-w-7xl min-[1900px]:max-w-[1680px]"
              : "max-w-3xl xl:max-w-4xl min-[1900px]:max-w-5xl"
          }`}
        >
          {missing ? (
            <div className="py-20 text-center">
              <p className="text-muted">{t.notFound}</p>
              <Link href="/chat" className="btn btn-quiet mt-5">
                {t.newChat}
              </Link>
            </div>
          ) : empty ? (
            <Today onAsk={(text) => void send({ text, attachments: [], deepDive: false })} />
          ) : (
            <div className="space-y-7">
              {loading ? <LoadingLines /> : null}
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <UserMessage key={m.id} msg={m} />
                ) : (
                  <AssistantMessage
                    key={m.id}
                    msg={m}
                    canPick={!busy && i === lastIndex}
                    convId={convId}
                    onPick={(o) => void send({ text: o, attachments: [], deepDive: false })}
                  />
                ),
              )}
              {live ? <AssistantMessage live={live} canPick={false} onPick={() => {}} /> : null}
            </div>
          )}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl shrink-0 px-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] sm:px-6 sm:pb-[max(1.25rem,env(safe-area-inset-bottom))] xl:max-w-4xl min-[1900px]:max-w-5xl">
        <Composer busy={busy} onSend={(p) => void send(p)} autoFocus />
        <p className="mt-1 truncate text-center text-[0.6875rem] leading-tight text-muted sm:mt-2 sm:text-xs [@media(max-height:500px)]:hidden">
          <span className="sm:hidden">{t.disclaimerShort}</span>
          <span className="hidden sm:inline">{t.disclaimer}</span>
        </p>
      </div>
    </div>
    {/* Market rail beside a conversation on very wide screens (traders' monitors) */}
    {!empty && !missing ? (
      <aside className="hidden w-80 shrink-0 overflow-y-auto border-l-[3px] border-line bg-surface 2xl:block min-[1900px]:w-96">
        <MarketRail onAsk={(text) => void send({ text, attachments: [], deepDive: false })} />
      </aside>
    ) : null}
    </div>
  );
}

function LoadingLines() {
  return (
    <div className="space-y-3">
      {[70, 90, 55].map((w) => (
        <div key={w} className="h-4 animate-pulse rounded-full bg-surface-2" style={{ width: `${w}%` }} />
      ))}
    </div>
  );
}
