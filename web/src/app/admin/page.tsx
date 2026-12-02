"use client";

import { Check, Copy, Link2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { Shell } from "@/components/Shell";
import { api, type AdminUser } from "@/lib/api";

export default function AdminPage() {
  return (
    <Shell>
      <Admin />
    </Shell>
  );
}

const usd = (n: number) => `$${n.toFixed(n < 1 ? 3 : 2)}`;

const USER_COLS = "sm:grid-cols-[minmax(0,1.7fr)_0.7fr_0.8fr_1fr_0.7fr_auto]";

function Cell({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={`min-w-0 ${className}`}>
      <span className="label mb-1 sm:hidden">{label}</span>
      {children}
    </div>
  );
}

function CopyLink({ url }: { url: string }) {
  const { t } = useApp();
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex items-center gap-2 rounded-lg bg-surface-2 p-2 pl-3">
      <code className="min-w-0 flex-1 truncate text-sm">{url}</code>
      <button
        className="btn btn-quiet px-3 py-1.5 text-sm"
        onClick={async () => {
          await navigator.clipboard.writeText(url);
          setCopied(true);
          setTimeout(() => setCopied(false), 2000);
        }}
      >
        {copied ? <Check size={15} /> : <Copy size={15} />}
        {copied ? t.copied : t.copy}
      </button>
    </div>
  );
}

function Admin() {
  const { t, me, handleError } = useApp();
  const [note, setNote] = useState("");
  const [invite, setInvite] = useState<string | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [pool, setPool] = useState<{ spent_usd: number; cap_usd: number } | null>(null);
  const [usage, setUsage] = useState<
    { who: string; purpose: string; model: string; calls: number; cost_usd: number }[]
  >([]);
  const [resetLinks, setResetLinks] = useState<Record<number, string>>({});

  const load = useCallback(
    () =>
      Promise.all([api.adminUsers(), api.adminUsage()])
        .then(([u, g]) => {
          setUsers(u.users);
          setPool(u.friends_pool);
          setUsage(g.rows);
        })
        .catch(handleError),
    [handleError],
  );

  useEffect(() => {
    document.title = `${t.admin} · Cecil`;
  }, [t]);

  useEffect(() => {
    if (me?.role !== "owner") return;
    Promise.all([api.adminUsers(), api.adminUsage()])
      .then(([u, g]) => {
        setUsers(u.users);
        setPool(u.friends_pool);
        setUsage(g.rows);
      })
      .catch(handleError);
  }, [me?.role, handleError]);

  if (me?.role !== "owner") {
    return <p className="p-10 text-center text-muted">{t.ownerOnly}</p>;
  }

  async function makeInvite(e: React.FormEvent) {
    e.preventDefault();
    try {
      setInvite((await api.makeInvite(note.trim())).url);
      setNote("");
    } catch (err) {
      handleError(err);
    }
  }

  async function patch(id: number, data: { monthly_cap_usd?: number; disabled?: boolean }) {
    try {
      await api.adminPatchUser(id, data);
      await load();
    } catch (err) {
      handleError(err);
    }
  }

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-4xl space-y-6 px-4 py-8 sm:px-6 sm:py-12">
        <h1 className="font-display text-4xl font-black tracking-tight">{t.admin}</h1>

        <section className="card space-y-4 p-5 sm:p-6">
          <h2 className="font-display text-2xl font-black">{t.invites}</h2>
          <form onSubmit={makeInvite} className="flex flex-col gap-3 sm:flex-row">
            <input
              className="field min-w-0 flex-1"
              placeholder={t.inviteNote}
              maxLength={120}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            <button className="btn btn-primary">
              <Link2 size={16} />
              {t.makeInvite}
            </button>
          </form>
          {invite ? (
            <div className="space-y-2">
              <CopyLink url={invite} />
              <p className="text-sm text-muted">{t.linkValid}</p>
            </div>
          ) : null}
        </section>

        <section className="card space-y-4 p-5 sm:p-6">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-display text-2xl font-black">{t.users}</h2>
            {pool ? (
              <span className="text-sm text-muted tabular-nums">
                {t.sharedPool}: {usd(pool.spent_usd)} / {usd(pool.cap_usd)}
              </span>
            ) : null}
          </div>
          {/* One markup for every width: columns on wide screens, stacked with labels on phones */}
          <div className="text-sm">
            <div className={`hidden gap-x-4 border-b-2 border-line pb-2 text-xs font-bold tracking-wider text-muted uppercase sm:grid ${USER_COLS}`}>
              <span>{t.displayName}</span>
              <span>{t.role}</span>
              <span className="text-right">{t.spent}</span>
              <span>{t.monthlyCap}</span>
              <span>{t.disabled}</span>
              <span />
            </div>
            <ul className="divide-y-2 divide-line-soft">
              {users.map((u) => (
                <li key={u.id} className={`grid grid-cols-2 gap-x-4 gap-y-3 py-3.5 sm:items-center ${USER_COLS}`}>
                  <div className="col-span-2 min-w-0 sm:col-span-1">
                    <p className="truncate font-bold">{u.display_name}</p>
                    <p className="truncate text-xs text-muted">{u.email}</p>
                  </div>
                  <Cell label={t.role}>{u.role}</Cell>
                  <Cell label={t.spent} className="sm:text-right">
                    <span className="tabular-nums">{usd(u.spent_this_month_usd)}</span>
                  </Cell>
                  <Cell label={t.monthlyCap}>
                    {u.role === "owner" ? (
                      <span className="text-muted">-</span>
                    ) : (
                      <input
                        type="number"
                        inputMode="decimal"
                        min={0}
                        max={1000}
                        step={0.5}
                        defaultValue={u.monthly_cap_usd ?? ""}
                        placeholder="5"
                        aria-label={t.monthlyCap}
                        className="field w-24 py-1.5 text-base"
                        onBlur={(e) => {
                          const v = e.target.value;
                          if (v !== "" && Number(v) !== u.monthly_cap_usd)
                            void patch(u.id, { monthly_cap_usd: Number(v) });
                        }}
                      />
                    )}
                  </Cell>
                  <Cell label={t.disabled}>
                    {u.role === "owner" ? (
                      <span className="text-muted">-</span>
                    ) : (
                      <label className="hit-area inline-flex cursor-pointer">
                        <input
                          type="checkbox"
                          aria-label={t.disabled}
                          className="h-6 w-6 cursor-pointer accent-[var(--accent)]"
                          checked={u.disabled}
                          onChange={(e) => void patch(u.id, { disabled: e.target.checked })}
                        />
                      </label>
                    )}
                  </Cell>
                  <div className="col-span-2 sm:col-span-1 sm:justify-self-end">
                    <button
                      className="btn btn-quiet px-3 py-1.5 text-xs"
                      onClick={async () => {
                        try {
                          const { url } = await api.adminResetLink(u.id);
                          setResetLinks((r) => ({ ...r, [u.id]: url }));
                        } catch (err) {
                          handleError(err);
                        }
                      }}
                    >
                      {t.resetLink}
                    </button>
                  </div>
                  {resetLinks[u.id] ? (
                    <div className="col-span-full">
                      <CopyLink url={resetLinks[u.id]} />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card space-y-4 p-5 sm:p-6">
          <h2 className="font-display text-2xl font-black">{t.usageThisMonth}</h2>
          {usage.length === 0 ? (
            <p className="text-muted">{t.noUsage}</p>
          ) : (
            <ul className="divide-y-2 divide-line-soft text-sm">
              {usage.map((r, i) => (
                <li key={i} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2.5">
                  <div className="min-w-0">
                    <span className="font-bold">{r.who}</span>{" "}
                    <span className="text-muted">· {r.purpose}</span>
                    <p className="truncate text-xs text-muted">{r.model}</p>
                  </div>
                  <div className="flex gap-4 tabular-nums">
                    <span className="text-muted">
                      {r.calls} {t.calls.toLowerCase()}
                    </span>
                    <span className="font-bold">{usd(r.cost_usd ?? 0)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
