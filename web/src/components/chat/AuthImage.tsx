"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

// Uploads need the bearer token, so <img src> can't fetch them directly.
const cache = new Map<string, Promise<string>>();

function blobUrl(id: string): Promise<string> {
  let p = cache.get(id);
  if (!p) {
    p = api.uploadBlob(id).then((b) => URL.createObjectURL(b));
    p.catch(() => cache.delete(id));
    cache.set(id, p);
  }
  return p;
}

/** Remember a local preview so a just-sent image shows instantly. */
export function primeImage(id: string, url: string) {
  cache.set(id, Promise.resolve(url));
}

export function AuthImage({ id, className }: { id: string; className?: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    blobUrl(id)
      .then((u) => alive && setSrc(u))
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [id]);
  if (!src) return <div className={`animate-pulse bg-surface-2 ${className ?? ""}`} />;
  return (
    <a href={src} target="_blank" rel="noopener noreferrer">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={src} alt="" className={`object-cover ${className ?? ""}`} />
    </a>
  );
}
