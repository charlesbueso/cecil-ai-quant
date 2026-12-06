"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";
import { api, type Alert } from "@/lib/api";
import { useApp } from "../AppProvider";
import { ALERTS } from "./copy";

// One shared store for the user's alerts (chat cards and the Ideas page).
type State = { alerts: Alert[]; loaded: boolean; loadedAt: number };
let state: State = { alerts: [], loaded: false, loadedAt: 0 };
const listeners = new Set<() => void>();
let inflight: Promise<void> | null = null;

function set(next: State) {
  state = next;
  listeners.forEach((l) => l());
}

function load() {
  if (!inflight) {
    inflight = api
      .alerts()
      .then((alerts) => set({ alerts, loaded: true, loadedAt: Date.now() }))
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

/** An alert from a stored chat message, refreshed with what the server knows now. */
export function liveAlert(a: Alert, snap: State): Alert {
  const now = snap.alerts.find((x) => x.id === a.id);
  if (now) return now;
  // Gone from a list fetched after it was created: cancelled since the message was written.
  const gone = snap.loaded && snap.loadedAt > Date.parse(a.created_at) + 5000;
  return gone && a.status === "active" ? { ...a, status: "cancelled" } : a;
}

export function useAlerts() {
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
    const id = setInterval(() => load().catch(() => {}), 3 * 60 * 1000);
    return () => clearInterval(id);
  }, [handleError]);

  const create = useCallback(
    async (data: Parameters<typeof api.createAlert>[0]) => {
      const alert = await api.createAlert(data); // the caller shows validation errors inline
      await load().catch(() => {});
      const c = ALERTS[lang];
      pushToast({ title: c.created(alert.ticker), body: c.createdBody, link: `/ideas/?alert=${alert.id}` });
      return alert;
    },
    [pushToast, lang],
  );

  const cancel = useCallback(
    async (id: number) => {
      try {
        await api.cancelAlert(id);
        await load();
      } catch (err) {
        handleError(err);
      }
    },
    [handleError],
  );

  /** A chat card's alert just arrived: make sure the list knows about it. */
  const reload = useCallback(() => load().catch(() => {}), []);
  return { ...snap, create, cancel, reload };
}
