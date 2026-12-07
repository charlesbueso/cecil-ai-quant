"use client";

import {
  FileUp,
  Loader2,
  MessageCircle,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useApp } from "@/components/AppProvider";
import { Shell } from "@/components/Shell";
import {
  api,
  type FinDoc,
  type FinEntry,
  type FinFact,
  type FinReturn,
  type FinSummary,
} from "@/lib/api";

export default function FinanzasPage() {
  return (
    <Shell>
      <FinanzasView />
    </Shell>
  );
}

// ── Copy (owner-only page, kept local) ───────────────────────────────

const L = {
  es: {
    title: "Mis finanzas",
    sub: "Tu nómina, facturas, gastos, Fidelity y banco en un solo lugar. Solo tú lo ves; Cecil lo usa para contestarte.",
    ownerOnly: "Esta sección es solo para el dueño.",
    drop: "Arrastra aquí tus archivos o elige",
    dropHint:
      "ZIP o XML del SAT · acuses de tus declaraciones (PDF) · CSV de Fidelity (Activity) · estado de cuenta PDF de BBVA · hasta 20 a la vez",
    choose: "Elegir archivos",
    uploading: "Subiendo…",
    files: "Archivos",
    noFiles: "Todavía no subes nada.",
    processing: "Procesando…",
    error: "Error",
    dup: (f: string) => `${f} ya estaba subido.`,
    entries: (n: number, s: number) =>
      `${n} movimientos${s ? ` · ${s} omitidos` : ""}`,
    kind: {
      sat: "SAT",
      fidelity: "Fidelity",
      statement: "Estado de cuenta",
      acuse: "Declaración",
      jstock: "JStock",
      unknown: "Archivo",
    } as Record<string, string>,
    del: "Borrar",
    confirmDel: (f: string) => `¿Borrar ${f} y sus movimientos?`,
    year: "Año",
    empty: "Sube algo para ver tu resumen.",
    k: {
      payroll_net: "Nómina neta",
      isr_payroll: "ISR retenido en nómina",
      invoiced_subtotal: "Facturado (sin IVA)",
      isr_withheld_by_clients: "ISR que te retuvieron clientes",
      expenses_invoiced: "Gastos con factura",
      personal_deductions: "Deducciones personales",
      fidelity_net_deposits: "Aportaciones netas a Fidelity",
      fidelity_income: "Dividendos e intereses",
      bank_in: "Entradas al banco",
      bank_out: "Salidas del banco",
      isr_provisional_paid: "ISR pagado en declaraciones",
      iva_paid_to_sat: "IVA pagado al SAT",
      iva_a_favor_declared: "IVA a favor declarado",
      annual_isr_a_favor: "Saldo a favor (anual)",
      realized_gain_usd: "Ganancia realizada en acciones",
      fidelity_acat_in: "Acciones traspasadas a Fidelity",
    } as Record<string, string>,
    monthly: "Mes a mes",
    month: "Mes",
    cols: {
      payroll: "Nómina",
      invoiced: "Facturado",
      expenses_invoiced: "Gastos fact.",
      fidelity_net_deposits: "Fidelity (USD)",
      bank_in: "Banco entra",
      bank_out: "Banco sale",
      taxes_paid: "Impuestos pagados",
    } as Record<string, string>,
    returns: "Declaraciones",
    returnsSub:
      "Lo que dicen tus acuses del SAT. Si presentaste una complementaria, cuenta esa.",
    period: "Periodo",
    annual: "Anual",
    isr: "ISR",
    iva: "IVA",
    favor: "A favor",
    filed: "Presentada",
    missing: (m: string) => `Sin acuse: ${m}`,
    realized: "Ganancias realizadas",
    realizedSub:
      "Ventas de acciones con su costo de compra (de JStock). Fidelity manda: desde que traspasaste tus acciones, una venta que Fidelity no muestra no cuenta.",
    st: {
      confirmed: "Confirmada",
      before_fidelity: "Bróker anterior",
      not_in_fidelity: "No está en Fidelity",
    } as Record<string, string>,
    sold: "Venta",
    bought: "Compra",
    gain: "Ganancia",
    noCost: (n: number, v: string) =>
      `${n} ventas en Fidelity sin costo conocido (${v}): súbelas a JStock o dime el costo.`,
    facts: "Datos fijos",
    factsSub:
      "Cosas que no vienen en un archivo: préstamos, rentas, metas. Cecil las toma en cuenta.",
    noFacts: "Sin datos fijos.",
    nelnet: "Agregar Nelnet: US$215 al mes desde ene 2027",
    label: "Concepto",
    amount: "Monto",
    freq: {
      monthly: "al mes",
      yearly: "al año",
      once: "una vez",
      none: "—",
    } as Record<string, string>,
    starts: "Desde (AAAA-MM)",
    add: "Agregar",
    from: (d: string) => `desde ${d}`,
    movements: "Movimientos",
    search: "Buscar (quién, RFC, concepto, ticker)",
    all: "Todo",
    src: {
      sat: "SAT",
      fidelity: "Fidelity",
      bank: "Banco",
      jstock: "JStock",
    } as Record<string, string>,
    kinds: {
      payroll: "nómina",
      payroll_paid: "nómina pagada",
      invoice_issued: "factura emitida",
      invoice_received: "gasto con factura",
      credit_note_issued: "nota de crédito emitida",
      credit_note_received: "nota de crédito recibida",
      payment_issued: "complemento de pago emitido",
      payment_received: "complemento de pago recibido",
      deposit: "depósito",
      withdrawal: "retiro",
      buy: "compra",
      sell: "venta",
      dividend: "dividendo",
      interest: "interés",
      fee: "comisión",
      transfer_in: "transferencia recibida",
      transfer_out: "transferencia enviada",
      card_purchase: "compra con tarjeta",
      reinvest: "reinversión",
      tax: "impuesto",
      loan_payment: "pago de préstamo",
      investment: "inversión",
      refund: "reembolso",
      tax_return: "declaración",
      lot_closed: "venta (lote cerrado)",
      lot_open: "posición abierta en JStock",
      acat_in: "traspaso de acciones (sin efectivo)",
      corporate_action: "evento corporativo (sin efectivo)",
      cash_in_lieu: "efectivo por fracción",
      other: "otro",
    } as Record<string, string>,
    noRows: "Nada con ese filtro.",
    prev: "Anterior",
    next: "Siguiente",
    of: (a: number, b: number, n: number) => `${a}–${b} de ${n}`,
    ask: "Pregúntale a Cecil",
    prompts: [
      "¿Cuánto gané en total este año entre nómina y honorarios, y cuánto ISR ya me retuvieron?",
      "¿Cuáles son mis gastos facturados más grandes y cuáles son deducibles?",
      "¿Cuánto he metido a Fidelity este año y en qué lo invertí?",
      "Con mi pago de Nelnet desde 2027, ¿cuánto puedo invertir al mes sin apretarme?",
    ],
    satTitle: "Cómo bajar tus CFDI del SAT de golpe",
    sat: [
      "Lo más rápido para empezar: en el portal del SAT (Factura electrónica → Consultar facturas emitidas / recibidas) descarga los XML del año y sube el ZIP aquí.",
      "Para bajar todo de un jalón usa el script del repo en TU computadora (nunca en el servidor): backend/scripts/sat_descarga.py. Usa la librería abierta satcfdi (MIT) y el servicio oficial de Descarga Masiva del SAT.",
      "Necesita tu e.firma (.cer y .key). La contraseña la pide cada vez y no se guarda; tu e.firma nunca sale de tu compu.",
      "El SAT prepara los paquetes en minutos u horas; el script espera y deja los ZIP en una carpeta. Arrástralos aquí.",
    ],
    satCmd:
      "python backend/scripts/sat_descarga.py --cer tu.cer --key tu.key --year 2025 --out C:\\sat",
  },
  en: {
    title: "My finances",
    sub: "Payroll, invoices, expenses, Fidelity and bank in one place. Only you see it; Cecil uses it to answer you.",
    ownerOnly: "This section is for the owner only.",
    drop: "Drop your files here or",
    dropHint:
      "SAT ZIP or XML · tax-return receipts (PDF) · Fidelity CSV (Activity) · BBVA PDF statement · up to 20 at a time",
    choose: "Choose files",
    uploading: "Uploading…",
    files: "Files",
    noFiles: "Nothing uploaded yet.",
    processing: "Processing…",
    error: "Error",
    dup: (f: string) => `${f} was already uploaded.`,
    entries: (n: number, s: number) =>
      `${n} entries${s ? ` · ${s} skipped` : ""}`,
    kind: {
      sat: "SAT",
      fidelity: "Fidelity",
      statement: "Statement",
      acuse: "Tax return",
      jstock: "JStock",
      unknown: "File",
    } as Record<string, string>,
    del: "Delete",
    confirmDel: (f: string) => `Delete ${f} and its entries?`,
    year: "Year",
    empty: "Upload something to see your summary.",
    k: {
      payroll_net: "Net payroll",
      isr_payroll: "ISR withheld on payroll",
      invoiced_subtotal: "Invoiced (before VAT)",
      isr_withheld_by_clients: "ISR withheld by clients",
      expenses_invoiced: "Invoiced expenses",
      personal_deductions: "Personal deductions",
      fidelity_net_deposits: "Net deposits to Fidelity",
      fidelity_income: "Dividends & interest",
      bank_in: "Bank money in",
      bank_out: "Bank money out",
      isr_provisional_paid: "ISR paid in returns",
      iva_paid_to_sat: "VAT paid to the SAT",
      iva_a_favor_declared: "VAT in your favor (declared)",
      annual_isr_a_favor: "Annual balance in your favor",
      realized_gain_usd: "Realized gains on stocks",
      fidelity_acat_in: "Shares moved into Fidelity",
    } as Record<string, string>,
    monthly: "Month by month",
    month: "Month",
    cols: {
      payroll: "Payroll",
      invoiced: "Invoiced",
      expenses_invoiced: "Inv. expenses",
      fidelity_net_deposits: "Fidelity (USD)",
      bank_in: "Bank in",
      bank_out: "Bank out",
      taxes_paid: "Taxes paid",
    } as Record<string, string>,
    returns: "Tax returns",
    returnsSub:
      "What your SAT receipts say. If you filed a complementaria, that one counts.",
    period: "Period",
    annual: "Annual",
    isr: "ISR",
    iva: "VAT",
    favor: "In your favor",
    filed: "Filed",
    missing: (m: string) => `No receipt: ${m}`,
    realized: "Realized gains",
    realizedSub:
      "Stock sales with their cost (from JStock). Fidelity rules: since your shares moved there, a sale Fidelity does not show does not count.",
    st: {
      confirmed: "Confirmed",
      before_fidelity: "Earlier broker",
      not_in_fidelity: "Not in Fidelity",
    } as Record<string, string>,
    sold: "Sold",
    bought: "Bought",
    gain: "Gain",
    noCost: (n: number, v: string) =>
      `${n} Fidelity sales with no known cost (${v}).`,
    facts: "Fixed facts",
    factsSub:
      "Things no file says: loans, rent, goals. Cecil takes them into account.",
    noFacts: "No fixed facts.",
    nelnet: "Add Nelnet: US$215 a month from Jan 2027",
    label: "Label",
    amount: "Amount",
    freq: {
      monthly: "a month",
      yearly: "a year",
      once: "once",
      none: "—",
    } as Record<string, string>,
    starts: "From (YYYY-MM)",
    add: "Add",
    from: (d: string) => `from ${d}`,
    movements: "Entries",
    search: "Search (who, RFC, concept, ticker)",
    all: "All",
    src: {
      sat: "SAT",
      fidelity: "Fidelity",
      bank: "Bank",
      jstock: "JStock",
    } as Record<string, string>,
    kinds: {
      payroll: "payroll",
      payroll_paid: "payroll paid",
      invoice_issued: "invoice issued",
      invoice_received: "invoiced expense",
      credit_note_issued: "credit note issued",
      credit_note_received: "credit note received",
      payment_issued: "payment complement issued",
      payment_received: "payment complement received",
      tax_return: "tax return",
      lot_closed: "sale (closed lot)",
      lot_open: "open position in JStock",
      acat_in: "shares transferred in (no cash)",
      corporate_action: "corporate action (no cash)",
      cash_in_lieu: "cash in lieu",
    } as Record<string, string>,
    noRows: "Nothing matches.",
    prev: "Previous",
    next: "Next",
    of: (a: number, b: number, n: number) => `${a}–${b} of ${n}`,
    ask: "Ask Cecil",
    prompts: [
      "How much did I earn this year between payroll and fees, and how much ISR was already withheld?",
      "What are my biggest invoiced expenses and which ones are deductible?",
      "How much did I put into Fidelity this year and what did I buy?",
      "With my Nelnet payment from 2027, how much can I invest each month comfortably?",
    ],
    satTitle: "How to bulk-download your CFDIs from the SAT",
    sat: [
      "Quickest start: on the SAT portal (Factura electrónica → Consultar facturas emitidas / recibidas) download the year's XML and upload the ZIP here.",
      "To pull everything at once, run the repo script on YOUR computer (never on the server): backend/scripts/sat_descarga.py. It uses the open-source satcfdi library (MIT) and the SAT's official Descarga Masiva service.",
      "It needs your e.firma (.cer and .key). The password is asked each time and never stored; your e.firma never leaves your computer.",
      "The SAT prepares packages in minutes to hours; the script waits and saves the ZIPs to a folder. Drop them here.",
    ],
    satCmd:
      "python backend/scripts/sat_descarga.py --cer your.cer --key your.key --year 2025 --out C:\\sat",
  },
};

type Copy = (typeof L)["es"];

const KPI_KEYS = [
  ["payroll_net", "MXN"],
  ["isr_payroll", "MXN"],
  ["invoiced_subtotal", "MXN"],
  ["isr_withheld_by_clients", "MXN"],
  ["expenses_invoiced", "MXN"],
  ["personal_deductions", "MXN"],
  ["fidelity_net_deposits", "USD"],
  ["fidelity_income", "USD"],
  ["isr_provisional_paid", "MXN"],
  ["iva_paid_to_sat", "MXN"],
  ["iva_a_favor_declared", "MXN"],
  ["annual_isr_a_favor", "MXN"],
  ["realized_gain_usd", "USD"],
  ["fidelity_acat_in", "USD"],
  ["bank_in", "MXN"],
  ["bank_out", "MXN"],
] as const;

const MONTH_COLS = [
  "payroll",
  "invoiced",
  "expenses_invoiced",
  "taxes_paid",
  "fidelity_net_deposits",
  "bank_in",
  "bank_out",
];

const PAGE = 50;

function fmt(v: number, ccy = "MXN", lang = "es") {
  return new Intl.NumberFormat(lang === "es" ? "es-MX" : "en-US", {
    style: "currency",
    currency: ccy,
    maximumFractionDigits: Math.abs(v) >= 1000 ? 0 : 2,
  }).format(v);
}

function monthName(ym: string, lang: string) {
  const [y, m] = ym.split("-").map(Number);
  return new Date(y, m - 1, 1).toLocaleDateString(
    lang === "es" ? "es-MX" : "en-US",
    { month: "short" },
  );
}

// ── Page ─────────────────────────────────────────────────────────────

function FinanzasView() {
  const { me, lang, handleError, pushToast } = useApp();
  const c = L[lang];
  const [docs, setDocs] = useState<FinDoc[] | null>(null);
  const [year, setYear] = useState<number | undefined>();
  const [sum, setSum] = useState<FinSummary | null>(null);
  const [tick, setTick] = useState(0); // bumps when data changes → refetch summary + entries
  const owner = me?.role === "owner";

  useEffect(() => {
    document.title = `${c.title} · Cecil`;
  }, [c.title]);

  const loadDocs = useCallback(
    () => api.financeFiles().then(setDocs).catch(handleError),
    [handleError],
  );

  useEffect(() => {
    if (owner) loadDocs();
  }, [owner, loadDocs]);

  // Poll while anything is still being processed; refresh the numbers when it finishes.
  const busy = docs?.some((d) => d.status === "processing") ?? false;
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !busy) setTick((t) => t + 1);
    wasBusy.current = busy;
    if (!busy) return;
    const id = setInterval(loadDocs, 3000);
    return () => clearInterval(id);
  }, [busy, loadDocs]);

  useEffect(() => {
    if (!owner) return;
    let alive = true;
    api
      .financeSummary(year)
      .then((s) => alive && setSum(s))
      .catch(handleError);
    return () => {
      alive = false;
    };
  }, [owner, year, tick, handleError]);

  if (!owner)
    return <p className="p-10 text-center text-muted">{c.ownerOnly}</p>;

  const onUploaded = (res: Awaited<ReturnType<typeof api.financeUpload>>) => {
    for (const r of res) {
      if (r.status === "error")
        pushToast({
          title: `${c.error}: ${r.filename}`,
          body: r.note ?? undefined,
        });
      else if ("duplicate" in r && r.duplicate)
        pushToast({ title: c.dup(r.filename) });
    }
    loadDocs();
  };

  const removeDoc = async (d: FinDoc) => {
    if (!window.confirm(c.confirmDel(d.filename))) return;
    try {
      await api.financeDeleteFile(d.id);
      await loadDocs();
      setTick((t) => t + 1);
    } catch (e) {
      handleError(e);
    }
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto w-full max-w-6xl space-y-7 px-4 py-8 sm:px-6 sm:py-10">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <h1 className="font-display text-4xl font-black tracking-tight">
              {c.title}
            </h1>
            <p className="mt-1 max-w-2xl text-muted">{c.sub}</p>
          </div>
          {sum && sum.years.length > 1 ? (
            <div
              role="radiogroup"
              aria-label={c.year}
              className="inline-flex flex-wrap rounded-xl border-2 border-line bg-surface p-0.5 text-sm shadow-[2px_2px_0_var(--line)]"
            >
              {sum.years.map((y) => (
                <button
                  key={y}
                  role="radio"
                  aria-checked={sum.year === y}
                  onClick={() => setYear(y)}
                  className={`touch-target rounded-lg px-3 py-1 font-bold ${
                    sum.year === y
                      ? "bg-accent text-accent-ink"
                      : "text-muted hover:text-ink"
                  }`}
                >
                  {y}
                </button>
              ))}
            </div>
          ) : null}
        </header>

        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <Dropzone c={c} onDone={onUploaded} onError={handleError} />
          <Files c={c} docs={docs} onDelete={removeDoc} />
        </div>

        {!sum ? (
          <div className="h-40 animate-pulse rounded-2xl bg-surface-2" />
        ) : sum.entries === 0 && sum.years.length === 0 ? (
          <p className="card p-8 text-center text-muted">{c.empty}</p>
        ) : (
          <>
            <Kpis c={c} sum={sum} lang={lang} />
            <Monthly c={c} sum={sum} lang={lang} />
            <Returns c={c} sum={sum} lang={lang} />
            <Realized c={c} sum={sum} lang={lang} />
          </>
        )}

        <div className="grid gap-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Facts
            c={c}
            facts={sum?.facts ?? []}
            lang={lang}
            onChange={() => setTick((t) => t + 1)}
          />
          <AskCecil c={c} />
        </div>

        <Entries c={c} lang={lang} tick={tick} />

        <SatHelp c={c} />
      </div>
    </div>
  );
}

// ── Upload ───────────────────────────────────────────────────────────

function Dropzone({
  c,
  onDone,
  onError,
}: {
  c: Copy;
  onDone: (r: Awaited<ReturnType<typeof api.financeUpload>>) => void;
  onError: (e: unknown) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState(false);

  const send = async (list: FileList | null) => {
    const files = Array.from(list ?? []).slice(0, 20);
    if (!files.length || sending) return;
    setSending(true);
    try {
      onDone(await api.financeUpload(files));
    } catch (e) {
      onError(e);
    } finally {
      setSending(false);
      if (input.current) input.current.value = "";
    }
  };

  return (
    <section
      className={`card flex min-h-48 flex-col items-center justify-center gap-3 border-dashed p-6 text-center transition-colors ${
        over ? "bg-yellow/30" : ""
      }`}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        send(e.dataTransfer.files);
      }}
    >
      {sending ? (
        <Loader2 className="animate-spin" size={30} />
      ) : (
        <FileUp size={30} />
      )}
      <p className="font-bold">{sending ? c.uploading : c.drop}</p>
      <button
        className="btn btn-primary"
        disabled={sending}
        onClick={() => input.current?.click()}
      >
        {c.choose}
      </button>
      <p className="max-w-sm text-xs text-muted">{c.dropHint}</p>
      <input
        ref={input}
        type="file"
        multiple
        accept=".zip,.xml,.csv,.pdf,.txt,application/zip,application/pdf,text/csv,text/xml"
        className="hidden"
        onChange={(e) => send(e.target.files)}
      />
    </section>
  );
}

function Files({
  c,
  docs,
  onDelete,
}: {
  c: Copy;
  docs: FinDoc[] | null;
  onDelete: (d: FinDoc) => void;
}) {
  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">{c.files}</h2>
      {!docs ? (
        <div className="mt-3 h-20 animate-pulse rounded-xl bg-surface-2" />
      ) : docs.length === 0 ? (
        <p className="mt-3 text-sm text-muted">{c.noFiles}</p>
      ) : (
        <ul className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
          {docs.map((d) => (
            <li
              key={d.id}
              className="flex items-start gap-3 rounded-xl border-2 border-line-soft p-2.5"
            >
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-bold" title={d.filename}>
                  {d.filename}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
                  <span className="chip py-0 text-[0.65rem]">
                    {c.kind[d.kind] ?? d.kind}
                  </span>
                  {d.status === "processing" ? (
                    <span className="inline-flex items-center gap-1">
                      <Loader2 size={12} className="animate-spin" />{" "}
                      {c.processing}
                    </span>
                  ) : d.status === "error" ? (
                    <span className="font-bold text-red">{c.error}</span>
                  ) : (
                    <span>{c.entries(d.entries, d.skipped)}</span>
                  )}
                  {d.period ? <span>· {d.period}</span> : null}
                </p>
                {d.note ? (
                  <p className="mt-1 text-xs text-muted [overflow-wrap:anywhere]">
                    {d.note}
                  </p>
                ) : null}
              </div>
              <button
                className="icon-btn h-9 w-9 shrink-0"
                aria-label={c.del}
                title={c.del}
                disabled={d.status === "processing"}
                onClick={() => onDelete(d)}
              >
                <Trash2 size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

// ── Summary ──────────────────────────────────────────────────────────

function Kpis({ c, sum, lang }: { c: Copy; sum: FinSummary; lang: string }) {
  const tiles = KPI_KEYS.filter(([k]) => sum.totals[k]);
  if (!tiles.length) return null;
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {tiles.map(([k, ccy]) => (
        <div key={k} className="card @container min-w-0 p-4">
          <p className="text-xs font-bold tracking-wide text-muted uppercase">
            {c.k[k]}
          </p>
          <p className="mt-1 font-display text-[clamp(1.1rem,14cqi,1.7rem)] leading-none font-black tabular-nums [overflow-wrap:anywhere]">
            {fmt(sum.totals[k], ccy, lang)}
          </p>
        </div>
      ))}
    </div>
  );
}

function Monthly({ c, sum, lang }: { c: Copy; sum: FinSummary; lang: string }) {
  const cols = MONTH_COLS.filter((k) => sum.months.some((m) => m[k]));
  const rows = sum.months.filter((m) => cols.some((k) => m[k]));
  if (!cols.length) return null;
  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">
        {c.monthly} · {sum.year}
      </h2>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[480px] text-sm tabular-nums">
          <thead>
            <tr className="border-b-2 border-line text-left text-xs tracking-wide text-muted uppercase">
              <th className="py-2 pr-3">{c.month}</th>
              {cols.map((k) => (
                <th key={k} className="py-2 pl-3 text-right">
                  {c.cols[k]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((m) => (
              <tr
                key={m.month}
                className="border-b border-line-soft last:border-0"
              >
                <td className="py-2 pr-3 font-bold capitalize">
                  {monthName(m.month, lang)}
                </td>
                {cols.map((k) => (
                  <td key={k} className="py-2 pl-3 text-right">
                    {m[k]
                      ? fmt(
                          m[k],
                          k === "fidelity_net_deposits" ? "USD" : "MXN",
                          lang,
                        )
                      : "—"}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Realized({
  c,
  sum,
  lang,
}: {
  c: Copy;
  sum: FinSummary;
  lang: string;
}) {
  const { lots, sales_without_cost: orphans } = sum.realized ?? {
    lots: [],
    sales_without_cost: [],
  };
  if (!lots.length && !orphans.length) return null;
  const tone: Record<string, string> = {
    confirmed: "border-good text-good",
    before_fidelity: "",
    not_in_fidelity: "border-red text-red",
  };
  const orphanTotal = orphans.reduce((a, o) => a + o.proceeds, 0);
  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">
        {c.realized} · {sum.year}
      </h2>
      <p className="mt-1 text-sm text-muted">{c.realizedSub}</p>
      {orphans.length ? (
        <p className="mt-3 text-sm font-bold text-red">
          {c.noCost(orphans.length, fmt(orphanTotal, "USD", lang))}
        </p>
      ) : null}
      {lots.length ? (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm tabular-nums sm:min-w-[560px]">
            <thead>
              <tr className="border-b-2 border-line text-left text-xs tracking-wide text-muted uppercase">
                <th className="py-2 pr-3">{c.sold}</th>
                <th className="py-2 pr-3">Ticker</th>
                <th className="hidden py-2 pl-3 text-right sm:table-cell">
                  {c.bought}
                </th>
                <th className="py-2 pl-3 text-right">{c.gain}</th>
                <th className="hidden py-2 pl-3 text-right sm:table-cell" />
              </tr>
            </thead>
            <tbody>
              {lots.map((l, i) => (
                <tr
                  key={`${l.sold}-${l.ticker}-${i}`}
                  className="border-b border-line-soft last:border-0"
                >
                  <td className="py-2 pr-3 text-xs whitespace-nowrap text-muted">
                    {l.sold}
                  </td>
                  <td className="py-2 pr-3 font-bold">
                    {l.ticker}{" "}
                    <span className="font-normal text-muted">× {l.units}</span>
                  </td>
                  <td className="hidden py-2 pl-3 text-right text-xs text-muted sm:table-cell">
                    {l.bought}
                  </td>
                  <td
                    className={`py-2 pl-3 text-right font-bold ${l.gain > 0 ? "text-good" : l.gain < 0 ? "text-red" : ""}`}
                  >
                    {fmt(l.gain, "USD", lang)}
                    <span className="block text-[0.65rem] font-normal text-muted sm:hidden">
                      {c.st[l.status]}
                    </span>
                  </td>
                  <td className="hidden py-2 pl-3 text-right sm:table-cell">
                    <span
                      className={`chip py-0 text-[0.6rem] whitespace-nowrap ${tone[l.status]}`}
                    >
                      {c.st[l.status]}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

function Returns({ c, sum, lang }: { c: Copy; sum: FinSummary; lang: string }) {
  if (!sum.returns?.length) return null;
  const label = (r: FinReturn) =>
    r.period === "anual"
      ? `${c.annual} ${sum.year}`
      : `${monthName(r.period, lang)} ${r.period.slice(0, 4)}`;
  const money = (v: number) => (v ? fmt(v, "MXN", lang) : "—");
  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">
        {c.returns} · {sum.year}
      </h2>
      <p className="mt-1 text-sm text-muted">{c.returnsSub}</p>
      {sum.returns_missing.length ? (
        <p className="mt-3 flex flex-wrap gap-1.5">
          {sum.returns_missing.map((m) => (
            <span
              key={m}
              className="chip border-red py-0 text-[0.7rem] text-red capitalize"
            >
              {c.missing(`${monthName(m, lang)} ${m.slice(0, 4)}`)}
            </span>
          ))}
        </p>
      ) : null}
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[520px] text-sm tabular-nums">
          <thead>
            <tr className="border-b-2 border-line text-left text-xs tracking-wide text-muted uppercase">
              <th className="py-2 pr-3">{c.period}</th>
              <th className="py-2 pl-3 text-right">{c.isr}</th>
              <th className="py-2 pl-3 text-right">{c.iva}</th>
              <th className="py-2 pl-3 text-right">{c.favor}</th>
              <th className="py-2 pl-3 text-right">{c.filed}</th>
            </tr>
          </thead>
          <tbody>
            {sum.returns.map((r) => (
              <tr
                key={r.period}
                className="border-b border-line-soft last:border-0"
              >
                <td className="py-2 pr-3 font-bold capitalize">
                  {label(r)}
                  {r.tipo && r.tipo !== "Normal" ? (
                    <span className="chip ml-2 py-0 text-[0.6rem] normal-case">
                      {r.tipo}
                    </span>
                  ) : null}
                </td>
                <td className="py-2 pl-3 text-right">{money(r.isr_a_pagar)}</td>
                <td className="py-2 pl-3 text-right">{money(r.iva_a_pagar)}</td>
                <td className="py-2 pl-3 text-right text-good">
                  {money(r.isr_a_favor + r.iva_a_favor)}
                </td>
                <td className="py-2 pl-3 text-right text-xs text-muted">
                  {r.filed_at.slice(0, 10)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

// ── Facts ────────────────────────────────────────────────────────────

function Facts({
  c,
  facts,
  lang,
  onChange,
}: {
  c: Copy;
  facts: FinFact[];
  lang: string;
  onChange: () => void;
}) {
  const { handleError } = useApp();
  const [label, setLabel] = useState("");
  const [amount, setAmount] = useState("");
  const [currency, setCurrency] = useState<"MXN" | "USD">("MXN");
  const [frequency, setFrequency] = useState<FinFact["frequency"]>("monthly");
  const [starts, setStarts] = useState("");
  const [saving, setSaving] = useState(false);

  const add = async (f: Parameters<typeof api.financeAddFact>[0]) => {
    setSaving(true);
    try {
      await api.financeAddFact(f);
      setLabel("");
      setAmount("");
      setStarts("");
      onChange();
    } catch (e) {
      handleError(e);
    } finally {
      setSaving(false);
    }
  };

  const remove = async (id: number) => {
    try {
      await api.financeDeleteFact(id);
      onChange();
    } catch (e) {
      handleError(e);
    }
  };

  const hasNelnet = facts.some((f) => /nelnet/i.test(f.label));
  const validStart = !starts || /^\d{4}-\d{2}$/.test(starts);

  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">{c.facts}</h2>
      <p className="mt-1 text-sm text-muted">{c.factsSub}</p>
      {facts.length === 0 ? (
        <p className="mt-3 text-sm text-muted">{c.noFacts}</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {facts.map((f) => (
            <li
              key={f.id}
              className="flex items-center gap-3 rounded-xl border-2 border-line-soft p-2.5 text-sm"
            >
              <div className="min-w-0 flex-1">
                <p className="font-bold [overflow-wrap:anywhere]">{f.label}</p>
                <p className="text-xs text-muted">
                  {f.amount != null
                    ? `${fmt(f.amount, f.currency, lang)} ${c.freq[f.frequency] ?? ""}`
                    : ""}
                  {f.starts_on ? ` · ${c.from(f.starts_on)}` : ""}
                </p>
              </div>
              <button
                className="icon-btn h-9 w-9 shrink-0"
                aria-label={c.del}
                onClick={() => remove(f.id)}
              >
                <Trash2 size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {!hasNelnet ? (
        <button
          className="btn btn-quiet mt-3 text-sm"
          disabled={saving}
          onClick={() =>
            add({
              label: "Nelnet (préstamo estudiantil)",
              amount: 215,
              currency: "USD",
              frequency: "monthly",
              starts_on: "2027-01",
            })
          }
        >
          <Plus size={16} /> {c.nelnet}
        </button>
      ) : null}
      <form
        className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-[minmax(0,1.2fr)_auto_auto_minmax(0,1fr)]"
        onSubmit={(e) => {
          e.preventDefault();
          if (!label.trim() || !validStart) return;
          add({
            label: label.trim(),
            amount: amount ? Number(amount) : null,
            currency,
            frequency,
            starts_on: starts || null,
          });
        }}
      >
        <input
          className="field col-span-2 sm:col-span-4"
          placeholder={c.label}
          aria-label={c.label}
          maxLength={120}
          value={label}
          onChange={(e) => setLabel(e.target.value)}
        />
        <input
          className="field"
          placeholder={c.amount}
          aria-label={c.amount}
          inputMode="decimal"
          type="number"
          step="0.01"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
        <select
          className="field"
          aria-label="Moneda"
          value={currency}
          onChange={(e) => setCurrency(e.target.value as "MXN" | "USD")}
        >
          <option>MXN</option>
          <option>USD</option>
        </select>
        <select
          className="field"
          aria-label="Frecuencia"
          value={frequency}
          onChange={(e) => setFrequency(e.target.value as FinFact["frequency"])}
        >
          {(["monthly", "yearly", "once", "none"] as const).map((f) => (
            <option key={f} value={f}>
              {c.freq[f]}
            </option>
          ))}
        </select>
        <input
          className={`field ${validStart ? "" : "border-red"}`}
          placeholder={c.starts}
          aria-label={c.starts}
          value={starts}
          maxLength={7}
          onChange={(e) => setStarts(e.target.value)}
        />
        <button
          className="btn btn-primary col-span-2 sm:col-span-4 sm:justify-self-end"
          disabled={saving || !label.trim() || !validStart}
        >
          {c.add}
        </button>
      </form>
    </section>
  );
}

function AskCecil({ c }: { c: Copy }) {
  const router = useRouter();
  return (
    <section className="card min-w-0 p-5">
      <h2 className="font-display text-xl font-black">{c.ask}</h2>
      <div className="mt-3 flex flex-col gap-2">
        {c.prompts.map((p) => (
          <button
            key={p}
            className="flex items-start gap-2 rounded-xl border-2 border-line-soft p-2.5 text-left text-sm hover:border-line hover:bg-surface-2"
            onClick={() => router.push(`/chat/?ask=${encodeURIComponent(p)}`)}
          >
            <MessageCircle size={16} className="mt-0.5 shrink-0" />
            <span>{p}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

// ── Entries ──────────────────────────────────────────────────────────

function Entries({ c, lang, tick }: { c: Copy; lang: string; tick: number }) {
  const { handleError } = useApp();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [source, setSource] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ total: number; items: FinEntry[] } | null>(
    null,
  );

  useEffect(() => {
    const id = setTimeout(() => {
      setDebounced(q.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(id);
  }, [q]);

  useEffect(() => {
    let alive = true;
    api
      .financeEntries({ q: debounced, source, limit: PAGE, offset })
      .then((d) => alive && setData(d))
      .catch(handleError);
    return () => {
      alive = false;
    };
  }, [debounced, source, offset, tick, handleError]);

  return (
    <section className="card min-w-0 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-xl font-black">{c.movements}</h2>
        <div className="flex w-full gap-2 sm:w-auto">
          <label className="relative min-w-0 flex-1 sm:w-80 sm:flex-none">
            <Search
              size={16}
              className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-muted"
            />
            <input
              className="field w-full pl-9"
              placeholder={c.search}
              aria-label={c.search}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </label>
          <select
            className="field w-auto shrink-0"
            aria-label="Fuente"
            value={source}
            onChange={(e) => {
              setSource(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">{c.all}</option>
            {Object.entries(c.src).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </div>
      </div>

      {!data ? (
        <div className="mt-3 h-24 animate-pulse rounded-xl bg-surface-2" />
      ) : data.items.length === 0 ? (
        <p className="mt-4 text-sm text-muted">{c.noRows}</p>
      ) : (
        <>
          <ul className="mt-3 divide-y divide-line-soft">
            {data.items.map((e) => (
              <li key={e.id} className="flex items-start gap-3 py-2.5 text-sm">
                <span className="w-20 shrink-0 text-xs text-muted tabular-nums sm:w-24">
                  {e.date}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="font-bold [overflow-wrap:anywhere]">
                    {e.counterparty || e.ticker || e.description || e.kind}
                  </p>
                  <p className="text-xs text-muted [overflow-wrap:anywhere]">
                    {c.src[e.source] ?? e.source} · {c.kinds[e.kind] ?? e.kind}
                    {e.account && e.source !== "sat" ? ` · ${e.account}` : ""}
                    {e.description && (e.counterparty || e.ticker)
                      ? ` · ${e.description}`
                      : ""}
                  </p>
                </div>
                <span
                  className={`shrink-0 text-right font-bold tabular-nums ${e.amount > 0 ? "text-good" : ""}`}
                >
                  {fmt(e.amount, e.currency, lang)}
                </span>
              </li>
            ))}
          </ul>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm">
            <span className="text-muted">
              {c.of(offset + 1, offset + data.items.length, data.total)}
            </span>
            <div className="flex gap-2">
              <button
                className="btn btn-quiet text-sm"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE))}
              >
                {c.prev}
              </button>
              <button
                className="btn btn-quiet text-sm"
                disabled={offset + PAGE >= data.total}
                onClick={() => setOffset(offset + PAGE)}
              >
                {c.next}
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function SatHelp({ c }: { c: Copy }) {
  return (
    <details className="card p-5">
      <summary className="cursor-pointer font-display text-lg font-black">
        {c.satTitle}
      </summary>
      <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm">
        {c.sat.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      <pre className="mt-3 overflow-x-auto rounded-xl border-2 border-line-soft bg-surface-2 p-3 text-xs">
        {c.satCmd}
      </pre>
    </details>
  );
}
