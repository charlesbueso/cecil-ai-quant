"""The owner's private ledger ("Mis finanzas"): upload files, keep one deduplicated ledger, answer questions.

Owner-only everywhere: the API uses owner_user, the chat tool is only offered to the owner and
re-checks the role. Raw files live under <data>/finance/ (0600) so they can be re-read later.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import time
import zipfile
from collections import defaultdict
from datetime import date
from typing import Any

from cecil import budget, db
from cecil import finance_parse as fp
from cecil.config import get_settings

log = logging.getLogger("cecil.finance")

MAX_FILE_BYTES = 25 * 1024 * 1024
ZIP_MAX_MEMBERS = 20_000
ZIP_MAX_MEMBER_BYTES = 10 * 1024 * 1024
ZIP_MAX_TOTAL_BYTES = 400 * 1024 * 1024
INCOME_KINDS = ("payroll", "invoice_issued", "credit_note_issued")
_tasks: set[asyncio.Task] = set()


class FinanceError(ValueError):
    pass


def _dir():
    d = get_settings().cecil_data_dir / "finance"
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _setting(uid: int, key: str) -> str | None:
    row = db.query_one("SELECT value FROM fin_settings WHERE user_id = ? AND key = ?", (uid, key))
    return row["value"] if row else None


def _set(uid: int, key: str, value: str) -> None:
    db.execute(
        "INSERT INTO fin_settings (user_id, key, value) VALUES (?,?,?) "
        "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value",
        (uid, key, value),
    )


# ── Upload and processing ────────────────────────────────────────────


def public_doc(d: dict[str, Any]) -> dict[str, Any]:
    keys = ("id", "filename", "kind", "size", "status", "entries", "skipped", "note", "period", "created_at")
    return {k: d.get(k) for k in keys}


def add_file(user_id: int, filename: str, data: bytes) -> dict[str, Any]:
    """Store the file and queue it. Re-uploading the same file returns the existing one."""
    if not data:
        raise FinanceError("El archivo está vacío.")
    if len(data) > MAX_FILE_BYTES:
        raise FinanceError("Archivo de más de 25 MB: divídelo (por ejemplo, un zip del SAT por año).")
    kind = fp.sniff(filename, data)
    if kind == "unsupported":
        raise FinanceError(f"{filename}: formato no soportado. Sube ZIP, XML, PDF o CSV.")
    sha = hashlib.sha256(data).hexdigest()
    old = db.query_one("SELECT * FROM fin_docs WHERE user_id = ? AND sha256 = ?", (user_id, sha))
    if old:
        return {**public_doc(old), "duplicate": True}
    ext = os.path.splitext(filename)[1].lower()[:6] or ".bin"
    stored = f"{sha[:32]}{ext}"
    path = _dir() / stored
    path.write_bytes(data)
    os.chmod(path, 0o600)
    doc_id = db.execute(
        "INSERT INTO fin_docs (user_id, filename, sha256, size, stored_as) VALUES (?,?,?,?,?)",
        (user_id, os.path.basename(filename)[:200], sha, len(data), stored),
    )
    return public_doc(db.query_one("SELECT * FROM fin_docs WHERE id = ?", (doc_id,)))


def start(doc_id: int) -> None:
    """Process in the background (bank PDFs take Claude ~30-60 s)."""
    task = asyncio.get_running_loop().create_task(process(doc_id))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def resume_pending() -> None:
    for d in db.query("SELECT id FROM fin_docs WHERE status = 'processing'"):
        start(d["id"])


def _insert(user_id: int, doc_id: int, rows: list[fp.Row]) -> tuple[int, int]:
    """One transaction for the whole file; rows already in the ledger are skipped (dedupe by uid)."""
    new = 0
    with db.transaction() as conn:
        for r in rows:
            cur = conn.execute(
                """INSERT OR IGNORE INTO fin_entries (user_id, doc_id, uid, source, account, date, kind,
                   amount, currency, counterparty, rfc, description, category, ticker, quantity, meta)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id,
                    doc_id,
                    r.uid,
                    r.source,
                    r.account,
                    r.date,
                    r.kind,
                    r.amount,
                    r.currency,
                    r.counterparty,
                    r.rfc,
                    r.description,
                    r.category,
                    r.ticker,
                    r.quantity,
                    json.dumps(r.meta),
                ),
            )
            new += cur.rowcount
    return new, len(rows) - new


def _cfdi_rows(user_id: int, blobs: list[tuple[str, bytes]]) -> tuple[list[fp.Row], list[str]]:
    cfdis, problems = [], []
    for name, data in blobs:
        try:
            cfdis.append(fp.read_cfdi(data))
        except fp.ParseError as exc:
            problems.append(f"{name}: {exc}")
    me = fp.owner_rfc(cfdis, _setting(user_id, "rfc"))
    if cfdis and not me:
        raise FinanceError(
            "No pude saber cuál es tu RFC: sube tus CFDI emitidos y recibidos juntos, "
            "o al menos un recibo de nómina."
        )
    if me and not _setting(user_id, "rfc"):
        _set(user_id, "rfc", me)
    rows = [r for c in cfdis if (r := fp.cfdi_row(c, me or ""))]
    return rows, problems


def _unzip(data: bytes) -> list[tuple[str, bytes]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise FinanceError("El ZIP está dañado.") from exc
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > ZIP_MAX_MEMBERS:
        raise FinanceError(f"El ZIP tiene más de {ZIP_MAX_MEMBERS:,} archivos.")
    total, out = 0, []
    for i in infos:
        name = i.filename.rsplit("/", 1)[-1]
        if name.startswith(".") or not name.lower().endswith((".xml", ".csv", ".zip")):
            continue
        if i.file_size > ZIP_MAX_MEMBER_BYTES:
            raise FinanceError(f"{name} pesa demasiado dentro del ZIP.")
        total += i.file_size
        if total > ZIP_MAX_TOTAL_BYTES:
            raise FinanceError("El ZIP descomprimido es demasiado grande.")
        with zf.open(i) as fh:
            blob = fh.read(ZIP_MAX_MEMBER_BYTES + 1)  # never trust the declared size alone
        if len(blob) > ZIP_MAX_MEMBER_BYTES:
            raise FinanceError(f"{name} pesa demasiado dentro del ZIP.")
        out.append((i.filename, blob))  # full path: JStock names portfolios by folder
    return out


async def _extract_statement(user_id: int, filename: str, data: bytes) -> fp.Statement:
    from cecil.llm.client import get_client
    from cecil.llm.pricing import usage_from_response

    s = get_settings()
    t0 = time.monotonic()
    resp = await get_client().messages.parse(
        model=s.model_main,
        max_tokens=32000,
        messages=[
            {
                "role": "user",
                "content": [fp.document_block(data, filename), {"type": "text", "text": fp.EXTRACT_PROMPT}],
            }
        ],
        output_format=fp.Statement,
    )
    budget.record(
        user_id,
        None,
        "finance_extract",
        usage_from_response(resp.model, resp.usage),
        ms=int((time.monotonic() - t0) * 1000),
    )
    if resp.parsed_output is None:
        raise FinanceError("No pude leer movimientos en este documento.")
    return resp.parsed_output


# Indirection so tests can swap the model call.
extract_statement = _extract_statement


async def process(doc_id: int) -> None:
    doc = db.query_one("SELECT * FROM fin_docs WHERE id = ?", (doc_id,))
    if not doc:
        return
    uid = doc["user_id"]
    try:
        data = (_dir() / doc["stored_as"]).read_bytes()
        kind, rows, notes = await _rows_for(uid, doc["filename"], data)
        new, skipped = await asyncio.to_thread(_insert, uid, doc_id, rows)
        dates = sorted(r.date for r in rows)
        period = f"{dates[0]} – {dates[-1]}" if dates else None
        note = "; ".join(notes)[:600] or None
        db.execute(
            "UPDATE fin_docs SET status = 'done', kind = ?, entries = ?, skipped = ?, note = ?, period = ? "
            "WHERE id = ?",
            (kind, new, skipped, note, period, doc_id),
        )
    except Exception as exc:  # noqa: BLE001 - every failure is shown on the document
        if not isinstance(exc, (FinanceError, fp.ParseError)):
            log.exception("finance doc %s failed", doc_id)
        msg = str(exc) if isinstance(exc, (FinanceError, fp.ParseError)) else "No pude procesar este archivo."
        db.execute("UPDATE fin_docs SET status = 'error', note = ? WHERE id = ?", (msg[:600], doc_id))


def pdf_text(data: bytes, max_pages: int = 12) -> str:
    """Text layer of a PDF ('' if none or unreadable). Free and local: SAT receipts are plain text."""
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join((pg.extract_text() or "") for pg in reader.pages[:max_pages])
    except Exception:  # noqa: BLE001 - a broken PDF falls back to the model
        log.info("pdf text extraction failed", exc_info=True)
        return ""


async def _rows_for(uid: int, filename: str, data: bytes) -> tuple[str, list[fp.Row], list[str]]:
    kind = fp.sniff(filename, data)
    if kind in ("zip", "xml"):
        blobs = await asyncio.to_thread(_unzip, data) if kind == "zip" else [(filename, data)]
        nested = [(n, b) for n, b in blobs if n.lower().endswith(".zip")]
        for n, b in nested:  # the SAT sometimes nests packages one level down
            blobs += [
                (f"{n}/{m}", mb)
                for m, mb in await asyncio.to_thread(_unzip, b)
                if not m.lower().endswith(".zip")
            ]
        jst = [(n, b) for n, b in blobs if fp.JSTOCK_FILE.search(n)]
        if jst:
            ignore = set(json.loads(_setting(uid, "jstock_ignore") or "[]"))
            rows, notes = fp.read_jstock(jst, ignore)
            if not rows:
                raise FinanceError("El respaldo de JStock no trae compras ni ventas.")
            return "jstock", rows, notes
        xmls = [(n, b) for n, b in blobs if n.lower().endswith(".xml")]
        csvs = [(n, b) for n, b in blobs if n.lower().endswith(".csv")]
        rows, problems = await asyncio.to_thread(_cfdi_rows, uid, xmls)
        notes = [f"{len(xmls)} CFDI"] if xmls else []
        for n, b in csvs:
            fid = fp.read_fidelity(fp.io_text(b))
            if fid is not None:
                rows += fid
                notes.append(f"{n}: {len(fid)} movimientos de Fidelity")
        if problems:
            notes.append(f"{len(problems)} archivos no eran CFDI válidos (p. ej. {problems[0]})")
        if not rows:
            raise FinanceError("No encontré CFDI ni movimientos en este archivo.")
        return ("sat" if xmls else "fidelity"), rows, notes
    if kind == "text":
        fid = fp.read_fidelity(fp.io_text(data))
        if fid is not None:
            return "fidelity", fid, [f"{len(fid)} movimientos de Fidelity"]
    if kind == "pdf":
        text = await asyncio.to_thread(pdf_text, data)
        acuse = fp.read_acuse(text) if text else None
        if acuse:
            row = fp.acuse_row(acuse)
            return "acuse", [row], [row.description or "Declaración"]
        if text and fp.is_cancel_receipt(text):
            raise FinanceError(
                "Es un acuse de cancelación de CFDI, no un movimiento. La descarga del SAT ya deja fuera "
                "las facturas canceladas."
            )
    st = await extract_statement(uid, filename, data)
    rows = fp.statement_rows(st, filename)
    notes = [f"{st.institution} {st.account}: {len(rows)} movimientos"]
    if warn := fp.balance_check(st):
        notes.append(warn)
    return "statement", rows, notes


def delete_doc(user_id: int, doc_id: int) -> None:
    doc = db.query_one("SELECT * FROM fin_docs WHERE id = ? AND user_id = ?", (doc_id, user_id))
    if not doc:
        raise FinanceError("No encontré ese archivo.")
    db.execute("DELETE FROM fin_entries WHERE doc_id = ?", (doc_id,))
    db.execute("DELETE FROM fin_docs WHERE id = ?", (doc_id,))
    (_dir() / doc["stored_as"]).unlink(missing_ok=True)


def docs(user_id: int) -> list[dict[str, Any]]:
    return [
        public_doc(d)
        for d in db.query("SELECT * FROM fin_docs WHERE user_id = ? ORDER BY id DESC", (user_id,))
    ]


# ── Facts (commitments) ──────────────────────────────────────────────


def facts(user_id: int) -> list[dict[str, Any]]:
    return db.query(
        "SELECT id, label, amount, currency, frequency, starts_on, ends_on, note FROM fin_facts "
        "WHERE user_id = ? ORDER BY COALESCE(starts_on, ''), id",
        (user_id,),
    )


def add_fact(user_id: int, f: dict[str, Any]) -> dict[str, Any]:
    fid = db.execute(
        "INSERT INTO fin_facts (user_id, label, amount, currency, frequency, starts_on, ends_on, note) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            user_id,
            f["label"],
            f.get("amount"),
            f.get("currency") or "MXN",
            f.get("frequency") or "monthly",
            f.get("starts_on") or None,
            f.get("ends_on") or None,
            f.get("note") or None,
        ),
    )
    return db.query_one(
        "SELECT id, label, amount, currency, frequency, starts_on, ends_on, note FROM fin_facts WHERE id = ?",
        (fid,),
    )


def delete_fact(user_id: int, fact_id: int) -> None:
    db.execute("DELETE FROM fin_facts WHERE id = ? AND user_id = ?", (fact_id, user_id))


# ── Reading the ledger ───────────────────────────────────────────────


def _rows(user_id: int, where: str = "", params: tuple = ()) -> list[dict[str, Any]]:
    rows = db.query(
        f"SELECT * FROM fin_entries WHERE user_id = ? {where} ORDER BY date, id", (user_id, *params)
    )
    for r in rows:
        r["meta"] = json.loads(r["meta"] or "{}")
    return rows


def coverage(user_id: int) -> list[dict[str, Any]]:
    return db.query(
        "SELECT source, account, currency, COUNT(*) n, MIN(date) first, MAX(date) last "
        "FROM fin_entries WHERE user_id = ? GROUP BY source, account, currency ORDER BY source",
        (user_id,),
    )


def years(user_id: int) -> list[int]:
    return [
        int(r["y"])
        for r in db.query(
            "SELECT DISTINCT substr(date, 1, 4) y FROM fin_entries WHERE user_id = ? ORDER BY y DESC",
            (user_id,),
        )
    ]


def _mxn(r: dict[str, Any]) -> float:
    """CFDI amounts in pesos (foreign-currency invoices carry their exchange rate)."""
    return r["amount"] * (r["meta"].get("tipo_cambio") or 1.0) if r["currency"] != "MXN" else r["amount"]


def summary(user_id: int, year: int | None = None) -> dict[str, Any]:
    ys = years(user_id)
    year = year or (ys[0] if ys else date.today().year)
    rows = _rows(user_id, "AND date >= ? AND date <= ?", (f"{year}-01-01", f"{year}-12-31"))
    months: dict[str, dict[str, float]] = {f"{year}-{m:02d}": defaultdict(float) for m in range(1, 13)}
    t: dict[str, float] = defaultdict(float)
    returns: list[dict[str, Any]] = []
    for r in rows:
        m = months.get(r["date"][:7])
        if m is None:
            continue
        k, meta = r["kind"], r["meta"]
        if k == "tax_return":
            returns.append(r)
            continue
        if r["source"] == "sat":
            v = _mxn(r)
            rate = (meta.get("tipo_cambio") or 1.0) if r["currency"] != "MXN" else 1.0
            if k == "payroll":
                m["payroll"] += v
                t["payroll_net"] += v
                t["payroll_gross"] += (meta.get("percepciones", 0) + meta.get("otros_pagos", 0)) * rate
                t["isr_payroll"] += meta.get("isr_retenido", 0) * rate
            elif k in ("invoice_issued", "credit_note_issued"):
                sign = 1 if k == "invoice_issued" else -1
                m["invoiced"] += sign * meta.get("subtotal", 0) * rate
                t["invoiced_subtotal"] += sign * meta.get("subtotal", 0) * rate
                t["iva_charged"] += sign * meta.get("iva_trasladado", 0) * rate
                t["isr_withheld_by_clients"] += sign * meta.get("isr_retenido", 0) * rate
                t["iva_withheld_by_clients"] += sign * meta.get("iva_retenido", 0) * rate
                t["invoiced_total"] += v
            elif k in ("invoice_received", "credit_note_received"):
                m["expenses_invoiced"] += -v
                t["expenses_invoiced"] += -v
                t["iva_paid"] += (meta.get("iva_trasladado", 0) * rate) * (
                    1 if k == "invoice_received" else -1
                )
                if (meta.get("uso") or "").startswith("D"):
                    t["personal_deductions"] += -v
        elif r["source"] == "fidelity":
            if k in ("deposit", "withdrawal"):
                m["fidelity_net_deposits"] += r["amount"]
                t["fidelity_net_deposits"] += r["amount"]
            elif k == "buy":
                t["fidelity_bought"] += -r["amount"]
            elif k == "sell":
                t["fidelity_sold"] += r["amount"]
            elif k in ("dividend", "interest"):
                t["fidelity_income"] += r["amount"]
            elif k == "cash_in_lieu":
                t["fidelity_sold"] += r["amount"]
            elif k == "acat_in":  # shares moved in from another broker (market value, not cash)
                t["fidelity_acat_in"] += r["amount"]
            elif k in ("transfer_in", "transfer_out"):  # to/from their Fidelity Crypto account
                t["fidelity_crypto_net"] += r["amount"]
        elif r["source"] == "bank":
            key = "bank_in" if r["amount"] > 0 else "bank_out"
            cur = "" if r["currency"] == "MXN" else f"_{r['currency'].lower()}"
            m[key + cur] += abs(r["amount"])
            t[key + cur] += abs(r["amount"])
    realized = _realized(user_id, year)
    for k in ("realized_gain_usd", "realized_unconfirmed_usd", "fidelity_sales_without_cost_usd"):
        if realized[k]:
            t[k] = realized[k]
    decl, missing = _declarations(returns, year)
    for d in decl:
        if d["period"] == "anual":
            t["annual_isr_a_favor"] += d["isr_a_favor"]
            t["annual_isr_a_pagar"] += d["isr_a_pagar"]
        else:
            t["isr_provisional_paid"] += d["isr_a_pagar"]
            t["iva_paid_to_sat"] += d["iva_a_pagar"]
            t["iva_a_favor_declared"] += d["iva_a_favor"]
            if d["total_a_pagar"]:
                months[d["period"]]["taxes_paid"] += d["total_a_pagar"]
    return {
        "year": year,
        "years": ys,
        "rfc": _setting(user_id, "rfc"),
        "returns": decl,
        "returns_missing": missing,
        "realized": {"lots": realized["lots"], "sales_without_cost": realized["sales_without_cost"]},
        "totals": {k: round(v, 2) for k, v in t.items()},
        "months": [{"month": k, **{kk: round(vv, 2) for kk, vv in v.items()}} for k, v in months.items()],
        "coverage": coverage(user_id),
        "facts": facts(user_id),
        "entries": len(rows),
    }


def _realized(user_id: int, year: int) -> dict[str, Any]:
    """Realized gains for a year from the JStock journal, checked against Fidelity (the source of truth).

    A lot sold while Fidelity has history counts only if Fidelity shows that sale (same ticker, within
    5 days, price within 2%); JStock then just supplies its cost. Until the old broker's shares arrived
    at Fidelity (the last ACAT transfer in, or Fidelity's first entry), a sale Fidelity doesn't show
    happened at the old broker and counts as it is. Fidelity sales with no lot have no known cost."""
    lots = _rows(user_id, "AND source = 'jstock' AND kind = 'lot_closed'")
    sells = _rows(user_id, "AND source = 'fidelity' AND kind = 'sell'")
    first = db.query_one(
        "SELECT MIN(date) d FROM fin_entries WHERE user_id = ? AND source = 'fidelity'", (user_id,)
    )
    acat = db.query_one(
        "SELECT MAX(date) d FROM fin_entries WHERE user_id = ? AND source = 'fidelity' AND kind = 'acat_in'",
        (user_id,),
    )
    fid_start = (acat["d"] if acat and acat["d"] else None) or (first["d"] if first else None)

    def same_sale(lot: dict[str, Any], sale: dict[str, Any]) -> bool:
        if sale["ticker"] and lot["ticker"] and sale["ticker"].upper() != lot["ticker"].upper():
            return False
        days = abs((date.fromisoformat(sale["date"]) - date.fromisoformat(lot["date"])).days)
        a, b = sale["meta"].get("price") or 0.0, lot["meta"].get("sell_price") or 0.0
        return days <= 5 and a > 0 and b > 0 and abs(a - b) <= 0.02 * max(a, b)

    matched: set[int] = set()
    out: list[dict[str, Any]] = []
    tot = {"realized_gain_usd": 0.0, "realized_unconfirmed_usd": 0.0}
    for lot in lots:
        hits = [s for s in sells if same_sale(lot, s)]
        matched.update(s["id"] for s in hits)
        if not lot["date"].startswith(str(year)):
            continue
        if hits:
            status = "confirmed"
        elif not fid_start or lot["date"] < fid_start:
            status = "before_fidelity"  # sold at the earlier broker
        else:
            status = "not_in_fidelity"
        tot["realized_gain_usd" if status != "not_in_fidelity" else "realized_unconfirmed_usd"] += lot[
            "amount"
        ]
        m = lot["meta"]
        out.append(
            {
                "sold": lot["date"],
                "ticker": lot["ticker"],
                "units": lot["quantity"],
                "bought": m.get("buy_date"),
                "cost": m.get("cost"),
                "proceeds": m.get("proceeds"),
                "gain": lot["amount"],
                "status": status,
            }
        )
    orphans = [
        {"date": s["date"], "ticker": s["ticker"], "units": -(s["quantity"] or 0), "proceeds": s["amount"]}
        for s in sells
        if s["id"] not in matched and s["date"].startswith(str(year))
    ]
    return {
        "lots": out,
        "sales_without_cost": orphans,
        "realized_gain_usd": round(tot["realized_gain_usd"], 2),
        "realized_unconfirmed_usd": round(tot["realized_unconfirmed_usd"], 2),
        "fidelity_sales_without_cost_usd": round(sum(o["proceeds"] for o in orphans), 2),
    }


def _declarations(rows: list[dict[str, Any]], year: int) -> tuple[list[dict[str, Any]], list[str]]:
    """The returns in force for each period (a later complementaria replaces what came before),
    and the months between the first monthly return and last month that have none."""
    latest: dict[Any, dict[str, Any]] = {}
    for r in rows:
        meta = r["meta"]
        key = "annual" if meta.get("annual") else meta.get("month")
        if key is None:
            continue
        if key not in latest or (meta.get("filed_at") or "") > (latest[key]["meta"].get("filed_at") or ""):
            latest[key] = r
    out = []
    for key, r in latest.items():
        meta = r["meta"]
        isr = iva = isr_fav = iva_fav = 0.0
        for c in meta.get("conceptos", []):
            name = (c.get("concepto") or "").lower()
            if "retenc" in name:  # returns filed as a withholding agent: kept in the row, not totaled
                continue
            if "valor agregado" in name or name.startswith("iva"):
                iva += c.get("cantidad_a_pagar", 0.0)
                iva_fav += c.get("a_favor", 0.0)
            elif name.startswith("isr"):
                isr += c.get("cantidad_a_pagar", 0.0)
                isr_fav += c.get("a_favor", 0.0)
        out.append(
            {
                "period": "anual" if key == "annual" else f"{year}-{key:02d}",
                "tipo": meta.get("tipo"),
                "filed_at": meta.get("filed_at"),
                "isr_a_pagar": isr,
                "iva_a_pagar": iva,
                "isr_a_favor": isr_fav,
                "iva_a_favor": iva_fav,
                "total_a_pagar": -r["amount"],
                "operacion": meta.get("operacion"),
            }
        )
    out.sort(key=lambda d: d["period"])
    monthly = [k for k in latest if k != "annual"]
    missing: list[str] = []
    if monthly:
        today = date.today()
        last = 12 if year < today.year else today.month - 1
        missing = [f"{year}-{m:02d}" for m in range(min(monthly), last + 1) if m not in latest]
    return out, missing


def entries(
    user_id: int,
    *,
    q: str = "",
    source: str = "",
    kind: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    where, params = _filters(q=q, source=source, kind=kind, date_from=date_from, date_to=date_to)
    total = db.query_one(f"SELECT COUNT(*) n FROM fin_entries WHERE user_id = ? {where}", (user_id, *params))[
        "n"
    ]
    rows = db.query(
        f"SELECT id, source, account, date, kind, amount, currency, counterparty, rfc, description, "
        f"category, ticker, quantity FROM fin_entries WHERE user_id = ? {where} "
        f"ORDER BY date DESC, id DESC LIMIT ? OFFSET ?",
        (user_id, *params, min(max(limit, 1), 500), max(offset, 0)),
    )
    return {"total": total, "items": rows}


def _filters(
    *, q: str = "", source: str = "", kind: str = "", date_from: str = "", date_to: str = ""
) -> tuple[str, tuple]:
    where, params = "", []
    if source:
        where += " AND source = ?"
        params.append(source)
    if kind:
        where += " AND kind = ?"
        params.append(kind)
    if date_from:
        where += " AND date >= ?"
        params.append(date_from)
    if date_to:
        where += " AND date <= ?"
        params.append(date_to)
    if q:
        like = f"%{q.lower()}%"
        where += (
            " AND (lower(COALESCE(counterparty,'')) LIKE ? OR lower(COALESCE(description,'')) LIKE ?"
            " OR lower(COALESCE(rfc,'')) LIKE ? OR lower(COALESCE(ticker,'')) LIKE ?)"
        )
        params += [like] * 4
    return where, tuple(params)


# ── Chat tool (owner only) ───────────────────────────────────────────


def tool_query(user_id: int, a: dict[str, Any]) -> dict[str, Any]:
    """What the my_finances tool returns to Claude: compact, aggregated, with what the data covers."""
    if a["view"] == "overview":
        s = summary(user_id, a.get("year") or None)
        active = [
            {"month": m["month"], **{k: v for k, v in m.items() if k != "month" and v}}
            for m in s["months"]
            if len(m) > 1
        ]
        return {
            "year": s["year"],
            "years_with_data": s["years"],
            "owner_rfc": s["rfc"],
            "totals_mxn_unless_named": s["totals"],
            "by_month": active,
            "coverage": s["coverage"],
            "commitments": s["facts"],
            "tax_returns_filed": s["returns"],
            "realized_gains_usd": s["realized"],
            "months_without_a_return_acuse": s["returns_missing"],
        }
    where, params = _filters(
        q=a.get("search", ""),
        source="" if a["source"] == "any" else a["source"],
        kind="" if a["kind"] == "any" else a["kind"],
        date_from=a.get("date_from", ""),
        date_to=a.get("date_to", ""),
    )
    rows = _rows(user_id, where, params)
    group = a["group_by"]
    groups: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = {
            "month": r["date"][:7],
            "counterparty": r["counterparty"] or r["rfc"] or "?",
            "kind": r["kind"],
            "source": r["source"],
            "none": "all",
        }[group]
        g = groups.setdefault(key, {"group": key, "count": 0, "sum": defaultdict(float)})
        g["count"] += 1
        g["sum"][r["currency"]] += r["amount"]
    out = sorted(groups.values(), key=lambda g: -sum(abs(v) for v in g["sum"].values()))
    for g in out:
        g["sum"] = {k: round(v, 2) for k, v in g["sum"].items()}
    biggest = sorted(rows, key=lambda r: -abs(_mxn(r) if r["source"] == "sat" else r["amount"]))[:40]
    return {
        "matched": len(rows),
        "groups": out[:60],
        "largest_rows": [
            {
                k: r[k]
                for k in (
                    "date",
                    "source",
                    "kind",
                    "amount",
                    "currency",
                    "counterparty",
                    "description",
                    "ticker",
                )
            }
            | (
                {"isr_retenido": r["meta"].get("isr_retenido"), "subtotal": r["meta"].get("subtotal")}
                if r["source"] == "sat"
                else {}
            )
            for r in biggest
        ],
        "coverage": coverage(user_id),
    }


TOOL: dict[str, Any] = {
    "name": "my_finances",
    "description": (
        "The owner's private ledger: SAT CFDIs (payroll receipts, invoices they issued as a "
        "professional, invoices they received), bank statements, Fidelity activity, and fixed "
        "commitments (e.g. student loan payments), plus the SAT receipts (acuses) of the tax returns they "
        "filed. Amounts are signed from the owner's side "
        "(+ in, - out). view 'overview' = a year's totals by month, taxes withheld, returns filed "
        "(ISR/IVA paid or in their favor, months missing), coverage and commitments; view 'query' = "
        "filter rows and group them. Fidelity kinds acat_in and corporate_action carry a market value, "
        "not cash. Source jstock is the owner's own trade journal (cost per lot, history from the earlier "
        "broker): a lot_closed amount is its realized gain in USD. Fidelity is the source of truth; the "
        "overview's realized_gains_usd already reconciles both (status confirmed / before_fidelity / "
        "not_in_fidelity, plus Fidelity sales with no known cost). Use it for any question about the "
        "owner's own income, spending, taxes, savings or how much they can invest."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["view", "year", "source", "kind", "date_from", "date_to", "search", "group_by"],
        "properties": {
            "view": {"type": "string", "enum": ["overview", "query"]},
            "year": {"type": "integer", "description": "For overview; 0 = the latest year with data."},
            "source": {"type": "string", "enum": ["any", "sat", "bank", "fidelity", "jstock"]},
            "kind": {
                "type": "string",
                "description": "Row kind or 'any': payroll, invoice_issued, "
                "invoice_received, credit_note_issued, credit_note_received, payment_issued, "
                "payment_received, buy, sell, dividend, interest, deposit, withdrawal, fee, tax, "
                "transfer_in, transfer_out, card_purchase, loan_payment, tax_return, acat_in, "
                "corporate_action, cash_in_lieu, reinvest, lot_closed, lot_open, other.",
            },
            "date_from": {"type": "string", "description": "YYYY-MM-DD or empty."},
            "date_to": {"type": "string", "description": "YYYY-MM-DD or empty."},
            "search": {
                "type": "string",
                "description": "Text in counterparty/description/RFC/ticker, or empty.",
            },
            "group_by": {"type": "string", "enum": ["none", "month", "counterparty", "kind", "source"]},
        },
    },
    "strict": True,
}

NOTE = (
    "Owner only: you can read their private ledger with my_finances (SAT CFDIs, bank statements, "
    "Fidelity, commitments like the Nelnet student loan). Use it whenever the question touches their "
    "own money or a recommendation depends on their cash flow (e.g. how much they can invest). Say "
    "which period and sources the numbers cover; if something is missing, say exactly what to "
    "upload in Mis finanzas. CFDI tax figures are estimates; the acuses show what they actually declared "
    "and paid, so compare both (e.g. IVA charged minus withheld minus IVA on expenses vs. IVA paid) and "
    "point out gaps, missing months or balances in their favor they could claim."
)


def has_data(user_id: int) -> bool:
    return (
        db.query_one("SELECT 1 FROM fin_entries WHERE user_id = ? LIMIT 1", (user_id,)) is not None
        or db.query_one("SELECT 1 FROM fin_facts WHERE user_id = ? LIMIT 1", (user_id,)) is not None
    )
