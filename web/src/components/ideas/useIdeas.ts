"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";
import { api, type Idea, type IdeaStats } from "@/lib/api";
import { useApp } from "../AppProvider";

// One shared store for the user's followed ideas (chat cards, Today, rail, Ideas page).
type State = { ideas: Idea[]; stats: IdeaStats | null; followedRecIds: number[]; loaded: boolean };
let state: State = { ideas: [], stats: null, followedRecIds: [], loaded: false };
const listeners = new Set<() => void>();
let inflight: Promise<void> | null = null;

function set(next: State) {
  state = next;
  listeners.forEach((l) => l());
}

async function load() {
  if (!inflight) {
    inflight = api
      .ideas()
      .then((d) => set({ ideas: d.ideas, stats: d.stats, followedRecIds: d.followed_rec_ids, loaded: true }))
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

export function useIdeas() {
  const { handleError, pushToast, lang } = useApp();
  const snap = useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => state,
    () => state,
  );

  useEffect(() => {
    if (!state.loaded) load().catch(handleError);
    const id = setInterval(() => load().catch(() => {}), 5 * 60 * 1000);
    return () => clearInterval(id);
  }, [handleError]);

  const follow = useCallback(
    async (data: Parameters<typeof api.followIdea>[0]) => {
      try {
        const idea = await api.followIdea(data);
        await load();
        pushToast({
          title: lang === "es" ? `Siguiendo ${idea.ticker} 🔔` : `Following ${idea.ticker} 🔔`,
          body:
            lang === "es"
              ? "Te aviso en tu bandeja cuando llegue al objetivo o toque el stop."
              : "I'll notify you when it hits the target or the stop.",
          link: "/ideas/",
        });
        return idea;
      } catch (err) {
        handleError(err);
        return null;
      }
    },
    [handleError, pushToast, lang],
  );

  const unfollow = useCallback(
    async (id: number) => {
      try {
        await api.unfollowIdea(id);
        await load();
      } catch (err) {
        handleError(err);
      }
    },
    [handleError],
  );

  const reload = useCallback(() => load().catch(handleError), [handleError]);
  return { ...snap, follow, unfollow, reload };
}
