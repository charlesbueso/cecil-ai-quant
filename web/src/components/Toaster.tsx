"use client";

import { X } from "lucide-react";
import { useRouter } from "next/navigation";
import { openLink } from "@/lib/links";
import { useApp } from "./AppProvider";

export function Toaster() {
  const { toasts, dismissToast } = useApp();
  const router = useRouter();
  if (!toasts.length) return null;
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-[max(1rem,env(safe-area-inset-bottom))] z-50 flex flex-col items-center gap-2 px-4 sm:inset-x-auto sm:right-4 sm:items-end">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          role="status"
          className="card pointer-events-auto flex w-full max-w-sm animate-rise items-start gap-3 p-4 shadow-lg"
        >
          <button
            className="min-w-0 flex-1 text-left"
            onClick={() => {
              if (toast.link) openLink(toast.link, router.push);
              dismissToast(toast.id);
            }}
          >
            <p className="font-medium">{toast.title}</p>
            {toast.body ? <p className="mt-0.5 line-clamp-2 text-sm text-muted">{toast.body}</p> : null}
          </button>
          <button
            aria-label="Dismiss"
            className="icon-btn -m-1"
            onClick={() => dismissToast(toast.id)}
          >
            <X size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
