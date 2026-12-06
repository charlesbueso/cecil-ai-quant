"use client";

import { useEffect, useState } from "react";
import { api, type Today } from "@/lib/api";
import { useApp } from "../AppProvider";

// One shared copy for the Today screen and the market rail, refreshed every 5 minutes.
let cache: { at: number; data: Today } | null = null;
let inflight: Promise<Today> | null = null;
const TTL_MS = 5 * 60 * 1000;

function fetchToday(): Promise<Today> {
  if (cache && Date.now() - cache.at < TTL_MS) return Promise.resolve(cache.data);
  if (!inflight) {
    inflight = api
      .today()
      .then((data) => {
        cache = { at: Date.now(), data };
        return data;
      })
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

export function useToday(): Today | null {
  const { handleError } = useApp();
  const [data, setData] = useState<Today | null>(() => cache?.data ?? null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetchToday()
        .then((d) => alive && setData(d))
        .catch(handleError);
    load();
    const id = setInterval(load, TTL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [handleError]);
  return data;
}
