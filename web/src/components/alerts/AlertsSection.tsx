"use client";

import { Archive, BellPlus, ChevronDown, Newspaper, TrendingDown, TrendingUp } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiError, type Alert } from "@/lib/api";
import { useApp } from "../AppProvider";
import { AlertCard } from "./AlertCard";
import { ALERTS } from "./copy";
import { useAlerts } from "./useAlerts";

const KINDS = [
  ["below", TrendingDown],
  ["above", TrendingUp],
  ["news", Newspaper],
] as const;

/** The server explains refusals for Cecil (in English); say the common ones in the user's language. */
function friendly(msg: string, lang: "es" | "en"): string {
  if (lang !== "es") return msg;
  const PX = String.raw`\$[\d,]*\d(?:\.\d+)?(?: MXN)?`;
  const now = msg.match(new RegExp(`at (${PX})`))?.[1];
  if (msg.includes("at or above")) return `Ya está en ${now}, arriba de ese nivel. Usa "Baja a" o un nivel más alto.`;
  if (msg.includes("at or below")) return `Ya está en ${now}, abajo de ese nivel. Usa "Sube a" o un nivel más bajo.`;
  if (msg.includes("implausibly")) return `Ese nivel está demasiado lejos del precio actual (${msg.match(new RegExp(`trades at (${PX})`))?.[1] ?? "?"}). Revisa la cifra.`;
  if (msg.includes("active alerts")) return "Ya tienes el máximo de alertas activas. Cancela una primero.";
  if (msg.includes("positive price")) return "Pon el precio al que quieres que te avise.";
  return msg;
}

export function AlertsSection({ focus }: { focus: number | null }) {
  const { lang } = useApp();
  const c = ALERTS[lang];
  const { alerts, loaded, create } = useAlerts();
  const [kind, setKind] = useState<Alert["kind"]>("below");
  const [ticker, setTicker] = useState("");
  const [price, setPrice] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const active = alerts.filter((a) => a.status === "active");
  // Once an alert has fired (or run out) it's done: it moves to the archive, out of the way.
  const archived = alerts.filter((a) => a.status !== "active");
  // Closed unless the user opens it, or arrives from a fired alert's notification.
  const [archiveToggle, setArchiveToggle] = useState<boolean | null>(null);
  const showArchive = archiveToggle ?? (focus !== null && archived.some((a) => a.id === focus));

  useEffect(() => {
    if (!focus || !loaded) return;
    requestAnimationFrame(() =>
      document.getElementById(`alert-${focus}`)?.scrollIntoView({ block: "center" }),
    );
  }, [focus, loaded]);
  const needsPrice = kind !== "news";
  const ready = ticker.trim() && (!needsPrice || Number(price) > 0);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      await create({
        ticker: ticker.trim(),
        kind,
        price: needsPrice ? Number(price) : null,
        note: note.trim(),
      });
      setTicker("");
      setPrice("");
      setNote("");
    } catch (err) {
      setError(err instanceof ApiError ? friendly(err.message, lang) : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="alerts" className="space-y-4">
      <div>
        <h2 className="font-display text-2xl font-black">
          {c.title} {active.length ? <span className="text-muted">({active.length})</span> : null}
        </h2>
        <p className="text-sm text-muted">{c.sub}</p>
      </div>

      <form onSubmit={submit} className="card space-y-3 p-4 sm:p-5">
        <div role="radiogroup" className="grid grid-cols-3 gap-2 sm:flex sm:flex-wrap">
          {KINDS.map(([k, Icon]) => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={kind === k}
              onClick={() => setKind(k)}
              className={`btn rounded-full px-2 py-1.5 text-sm whitespace-nowrap sm:px-3.5 ${kind === k ? "btn-yellow" : "btn-quiet"}`}
            >
              <Icon size={15} className="hidden shrink-0 min-[400px]:block" /> {c.kind[k]}
            </button>
          ))}
        </div>
        <div className={`grid gap-3 ${needsPrice ? "sm:grid-cols-[1fr_1fr_1.5fr_auto]" : "sm:grid-cols-[1fr_2.5fr_auto]"}`}>
          <label className="min-w-0">
            <span className="label">{c.ticker}</span>
            <input
              className="field uppercase placeholder:normal-case"
              value={ticker}
              onChange={(e) => setTicker(e.target.value.toUpperCase().replace(/\s/g, ""))}
              placeholder={c.tickerPh}
              maxLength={15}
              autoCapitalize="characters"
              autoComplete="off"
              spellCheck={false}
            />
          </label>
          {needsPrice ? (
            <label className="min-w-0">
              <span className="label">
                {c.price} ({ticker.endsWith(".MX") ? "MXN" : "USD"})
              </span>
              <input
                className="field tabular-nums"
                value={price}
                onChange={(e) => setPrice(e.target.value.replace(",", "."))}
                placeholder={c.pricePh}
                inputMode="decimal"
                autoComplete="off"
              />
            </label>
          ) : null}
          <label className="min-w-0">
            <span className="label">{c.note}</span>
            <input
              className="field"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={c.notePh}
              maxLength={140}
            />
          </label>
          <div className="flex items-end">
            <button type="submit" className="btn btn-primary w-full whitespace-nowrap sm:w-auto" disabled={!ready || busy}>
              <BellPlus size={16} /> {c.create}
            </button>
          </div>
        </div>
        {error ? <p className="text-sm font-semibold text-bad">{error}</p> : null}
        <p className="text-xs text-muted">{c.tip}</p>
      </form>

      {!loaded ? (
        <div className="h-28 animate-pulse rounded-2xl bg-surface-2" />
      ) : active.length ? (
        <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
          {active.map((a) => (
            <AlertCard key={a.id} alert={a} focused={focus === a.id} />
          ))}
        </div>
      ) : (
        <p className="text-sm text-muted">{c.empty}</p>
      )}

      {loaded && archived.length ? (
        <div className="space-y-3">
          <button
            type="button"
            className="btn btn-quiet rounded-full px-3.5 py-1.5 text-sm"
            aria-expanded={showArchive}
            aria-controls="alerts-archive"
            onClick={() => setArchiveToggle(!showArchive)}
          >
            <Archive size={15} /> {c.archived(archived.length)}
            <ChevronDown size={15} className={`transition-transform ${showArchive ? "rotate-180" : ""}`} />
          </button>
          {showArchive ? (
            <div id="alerts-archive" className="space-y-3">
              <p className="text-xs text-muted">{c.archivedSub}</p>
              <div className="grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
                {archived.map((a) => (
                  <AlertCard key={a.id} alert={a} focused={focus === a.id} />
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
