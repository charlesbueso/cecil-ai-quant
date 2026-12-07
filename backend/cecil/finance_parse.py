"""Turn the owner's financial files into ledger rows.

- CFDI XML (SAT, 3.3 and 4.0): parsed deterministically, no model involved.
- Fidelity "Accounts History" CSV: parsed deterministically by column name.
- Anything else (bank statement PDFs, unknown CSVs): Claude extracts the movements with a strict
  schema, and the result is checked against the statement's opening/closing balance.

Every row is signed from the owner's side: + money in, - money out.
"""

from __future__ import annotations

import base64
import calendar
import csv
import hashlib
import io
import re
import xml.etree.ElementTree as ET  # noqa: S405 - only parses the owner's own files, see _safe_xml
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


@dataclass
class Row:
    uid: str
    source: str
    date: str
    kind: str
    amount: float
    currency: str = "MXN"
    account: str | None = None
    counterparty: str | None = None
    rfc: str | None = None
    description: str | None = None
    category: str | None = None
    ticker: str | None = None
    quantity: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


class ParseError(ValueError):
    pass


def _f(v: str | None) -> float:
    try:
        return float(str(v).replace(",", "").replace("$", "").strip()) if v not in (None, "") else 0.0
    except ValueError:
        return 0.0


def _occurrence_uids(prefix: str, keys: list[str]) -> list[str]:
    """Stable ids for rows without a natural key; identical rows get #1, #2… so none is lost."""
    seen: Counter[str] = Counter()
    out = []
    for k in keys:
        h = hashlib.sha1(k.encode(), usedforsecurity=False).hexdigest()[:20]
        seen[h] += 1
        out.append(f"{prefix}:{h}#{seen[h]}")
    return out


# ── CFDI (SAT) ───────────────────────────────────────────────────────

USO_CFDI = {
    "G01": "Adquisición de mercancías",
    "G02": "Devoluciones/descuentos",
    "G03": "Gastos en general",
    "I01": "Construcciones",
    "I02": "Mobiliario y equipo de oficina",
    "I03": "Equipo de transporte",
    "I04": "Equipo de cómputo",
    "I08": "Otra maquinaria y equipo",
    "D01": "Honorarios médicos, dentales y hospitalarios",
    "D02": "Gastos médicos por incapacidad",
    "D03": "Gastos funerales",
    "D04": "Donativos",
    "D05": "Intereses de créditos hipotecarios",
    "D06": "Aportaciones voluntarias al SAR",
    "D07": "Primas de seguros de gastos médicos",
    "D08": "Transportación escolar",
    "D09": "Depósitos para el ahorro / planes de pensiones",
    "D10": "Colegiaturas",
    "S01": "Sin efectos fiscales",
    "CP01": "Pagos",
    "CN01": "Nómina",
}


def _safe_xml(data: bytes) -> ET.Element:
    # No DTDs or entities in a CFDI: refuse them instead of expanding (billion-laughs guard).
    head = data[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in data.lower():
        raise ParseError("XML con DTD/entidades: no es un CFDI.")
    try:
        return ET.fromstring(data)  # noqa: S314 - guarded above
    except ET.ParseError as exc:
        raise ParseError(f"XML inválido: {exc}") from exc


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el if _local(c.tag) == name), None)


def _find(el: ET.Element, name: str) -> ET.Element | None:
    return next((c for c in el.iter() if _local(c.tag) == name), None)


@dataclass
class Cfdi:
    uuid: str
    tipo: str  # I, E, N, P, T
    fecha: str
    total: float
    subtotal: float
    moneda: str
    tipo_cambio: float
    emisor_rfc: str
    emisor_nombre: str
    receptor_rfc: str
    receptor_nombre: str
    uso: str
    metodo_pago: str
    forma_pago: str
    conceptos: str
    iva_trasladado: float
    isr_retenido: float
    iva_retenido: float
    nomina: dict[str, Any] | None
    pagos_total: float | None


def read_cfdi(data: bytes) -> Cfdi:
    root = _safe_xml(data)
    if _local(root.tag) != "Comprobante":
        raise ParseError("No es un CFDI (falta cfdi:Comprobante).")
    a = root.attrib
    emisor, receptor = _child(root, "Emisor"), _child(root, "Receptor")
    tfd = _find(root, "TimbreFiscalDigital")
    if emisor is None or receptor is None or tfd is None:
        raise ParseError("CFDI incompleto (sin emisor, receptor o timbre).")

    iva_t = isr_r = iva_r = 0.0
    imp = _child(root, "Impuestos")  # comprobante-level totals, not per concepto
    if imp is not None:
        for t in imp.iter():
            name, ia = _local(t.tag), t.attrib
            if name == "Traslado" and ia.get("Impuesto") == "002":
                iva_t += _f(ia.get("Importe"))
            elif name == "Retencion":
                if ia.get("Impuesto") == "001":
                    isr_r += _f(ia.get("Importe"))
                elif ia.get("Impuesto") == "002":
                    iva_r += _f(ia.get("Importe"))

    nomina = None
    nom = _find(root, "Nomina")
    if nom is not None:
        isr_nom = sum(
            _f(d.attrib.get("Importe"))
            for d in nom.iter()
            if _local(d.tag) == "Deduccion" and d.attrib.get("TipoDeduccion") == "002"
        )
        nomina = {
            "fecha_pago": nom.attrib.get("FechaPago"),
            "percepciones": _f(nom.attrib.get("TotalPercepciones")),
            "deducciones": _f(nom.attrib.get("TotalDeducciones")),
            "otros_pagos": _f(nom.attrib.get("TotalOtrosPagos")),
            "isr_retenido": round(isr_nom, 2),
        }

    pagos_total = None
    if a.get("TipoDeComprobante") == "P":
        tot = _find(root, "Totales")
        pagos_total = (
            _f(tot.attrib.get("MontoTotalPagos"))
            if tot is not None
            else sum(_f(p.attrib.get("Monto")) for p in root.iter() if _local(p.tag) == "Pago")
        )

    conceptos = [c.attrib.get("Descripcion", "") for c in root.iter() if _local(c.tag) == "Concepto"]
    return Cfdi(
        uuid=tfd.attrib.get("UUID", "").upper(),
        tipo=a.get("TipoDeComprobante", ""),
        fecha=a.get("Fecha", "")[:10],
        total=_f(a.get("Total")),
        subtotal=_f(a.get("SubTotal")) - _f(a.get("Descuento")),
        moneda=a.get("Moneda", "MXN"),
        tipo_cambio=_f(a.get("TipoCambio")) or 1.0,
        emisor_rfc=emisor.attrib.get("Rfc", "").upper(),
        emisor_nombre=emisor.attrib.get("Nombre", ""),
        receptor_rfc=receptor.attrib.get("Rfc", "").upper(),
        receptor_nombre=receptor.attrib.get("Nombre", ""),
        uso=receptor.attrib.get("UsoCFDI", ""),
        metodo_pago=a.get("MetodoPago", ""),
        forma_pago=a.get("FormaPago", ""),
        conceptos="; ".join(c for c in conceptos[:3] if c)[:300],
        iva_trasladado=round(iva_t, 2),
        isr_retenido=round(isr_r, 2),
        iva_retenido=round(iva_r, 2),
        nomina=nomina,
        pagos_total=pagos_total,
    )


def owner_rfc(cfdis: list[Cfdi], known: str | None) -> str | None:
    """The owner's RFC: remembered, else the one present in every CFDI, else the persona física side."""
    if known:
        return known
    if not cfdis:
        return None
    common = set.intersection(*({c.emisor_rfc, c.receptor_rfc} for c in cfdis))
    if len(common) == 1:
        return common.pop()
    if len(cfdis) >= 2 and len(common) > 1:
        return None
    # One CFDI: payroll is always received; otherwise the 13-char RFC (persona física) is the owner.
    c = cfdis[0]
    if c.tipo == "N":
        return c.receptor_rfc
    fisicas = [r for r in (c.emisor_rfc, c.receptor_rfc) if len(r) == 13]
    return fisicas[0] if len(fisicas) == 1 else None


def cfdi_row(c: Cfdi, me: str) -> Row | None:
    issued = c.emisor_rfc == me
    other_rfc, other_name = (c.receptor_rfc, c.receptor_nombre) if issued else (c.emisor_rfc, c.emisor_nombre)
    meta: dict[str, Any] = {
        "subtotal": round(c.subtotal, 2),
        "iva_trasladado": c.iva_trasladado,
        "isr_retenido": c.isr_retenido,
        "iva_retenido": c.iva_retenido,
        "tipo": c.tipo,
        "metodo_pago": c.metodo_pago,
        "forma_pago": c.forma_pago,
        "uso": c.uso,
    }
    if c.moneda not in ("MXN", "XXX"):
        meta["tipo_cambio"] = c.tipo_cambio
    if c.tipo == "T":
        return None
    if c.tipo == "N":
        kind = "payroll" if not issued else "payroll_paid"
        n = c.nomina or {}
        meta.update({k: v for k, v in n.items() if k != "fecha_pago"})
        meta["isr_retenido"] = n.get("isr_retenido", 0.0)
        amount, date = c.total, (n.get("fecha_pago") or c.fecha)[:10]
    elif c.tipo == "P":
        kind = "payment_issued" if issued else "payment_received"
        amount, date = c.pagos_total or 0.0, c.fecha
    elif c.tipo == "E":
        kind = "credit_note_issued" if issued else "credit_note_received"
        amount, date = c.total, c.fecha
    else:
        kind = "invoice_issued" if issued else "invoice_received"
        amount, date = c.total, c.fecha
    money_in = kind in ("payroll", "invoice_issued", "credit_note_received", "payment_issued")
    return Row(
        uid=f"cfdi:{c.uuid}",
        source="sat",
        date=date,
        kind=kind,
        amount=round(amount if money_in else -amount, 2),
        currency="MXN" if c.moneda == "XXX" else c.moneda,
        account=f"SAT {me}",
        counterparty=other_name or other_rfc,
        rfc=other_rfc,
        description=c.conceptos or None,
        category=USO_CFDI.get(c.uso) if not issued else None,
        meta=meta,
    )


# ── Fidelity ─────────────────────────────────────────────────────────

# First match wins, so the specific patterns go first. Kinds that move no cash (shares arriving
# from another broker, splits, mergers) are kept apart: their Amount is a market value, not money.
FIDELITY_KINDS = [
    ("YOU BOUGHT", "buy"),
    ("YOU SOLD", "sell"),
    ("REINVESTMENT", "reinvest"),
    ("DIVIDEND RECEIVED", "dividend"),
    ("IN LIEU OF FRX SHARE", "cash_in_lieu"),
    ("CAP GAIN", "dividend"),
    ("INTEREST EARNED", "interest"),
    ("FOREIGN TAX", "tax"),
    ("TRANSFER OF ASSETS", "acat_in"),
    ("REVERSE SPLIT", "corporate_action"),
    ("STOCK SPLIT", "corporate_action"),
    ("MERGER", "corporate_action"),
    ("SPIN-OFF", "corporate_action"),
    ("DISTRIBUTION", "distribution"),
    ("TO FIDELITY CRYPTO", "transfer_out"),
    ("FROM FIDELITY CRYPTO", "transfer_in"),
    ("WIRE TRANSFER TO", "withdrawal"),
    ("WIRE TRANSFER FROM", "deposit"),
    ("INTEREST", "interest"),
    ("FEE", "fee"),
    ("ELECTRONIC FUNDS TRANSFER RECEIVED", "deposit"),
    ("DIRECT DEPOSIT", "deposit"),
    ("TRANSFERRED FROM", "deposit"),
    ("CONTRIBUTION", "deposit"),
    ("DEPOSIT", "deposit"),
    ("ELECTRONIC FUNDS TRANSFER PAID", "withdrawal"),
    ("TRANSFERRED TO", "withdrawal"),
    ("WITHDRAWAL", "withdrawal"),
    ("DIRECT DEBIT", "withdrawal"),
]

# Kinds whose Amount is not cash in or out of the account.
NON_CASH_KINDS = {"acat_in", "corporate_action"}


def _norm(h: str) -> str:
    return re.sub(r"[^a-z]", "", h.lower())


def read_fidelity(text: str) -> list[Row] | None:
    """Rows from a Fidelity activity export, or None if this isn't one."""
    lines = text.lstrip("﻿").splitlines()
    start = next(
        (
            i
            for i, ln in enumerate(lines[:40])
            if "run date" in ln.lower() and "action" in ln.lower() and "amount" in ln.lower()
        ),
        None,
    )
    if start is None:
        return None
    reader = csv.reader(lines[start:])
    header = [_norm(h) for h in next(reader)]

    def col(*names: str) -> int | None:
        return next((header.index(n) for n in names if n in header), None)

    i_date, i_action, i_sym = col("rundate"), col("action"), col("symbol")
    i_desc, i_qty, i_price, i_amt = col("description"), col("quantity"), col("price"), col("amount")
    i_acct = col("account", "accountname")
    i_acctno = col("accountnumber")
    if i_date is None or i_action is None or i_amt is None:
        return None
    raw: list[tuple[str, list[str]]] = []
    for cells in reader:
        if not cells or len(cells) <= max(i_date, i_action, i_amt):
            continue
        d = cells[i_date].strip()
        try:
            date = datetime.strptime(d, "%m/%d/%Y").date().isoformat()
        except ValueError:
            continue  # disclaimers and footers
        raw.append((date, cells))
    keys = ["|".join([date, *(c.strip() for c in cells)]) for date, cells in raw]
    rows = []
    for uid, (date, cells) in zip(_occurrence_uids("fid", keys), raw, strict=True):
        action = cells[i_action].strip()
        up = action.upper()
        kind = next((k for pat, k in FIDELITY_KINDS if pat in up), "other")
        sym = cells[i_sym].strip() if i_sym is not None else ""
        qty = _f(cells[i_qty]) if i_qty is not None else 0.0
        if kind == "acat_in" and not sym and not qty:
            kind = "deposit"  # cash that came over with an account transfer
        elif kind == "distribution":
            kind = "corporate_action" if qty else "dividend"  # shares (e.g. a split) vs. cash
        acct = " ".join(
            x
            for x in (
                cells[i_acct].strip() if i_acct is not None else "",
                cells[i_acctno].strip() if i_acctno is not None else "",
            )
            if x
        )
        rows.append(
            Row(
                uid=uid,
                source="fidelity",
                date=date,
                kind=kind,
                amount=round(_f(cells[i_amt]), 2),
                currency="USD",
                account=f"Fidelity {acct}".strip(),
                description=(cells[i_desc].strip() if i_desc is not None else "") or action,
                ticker=sym or None,
                quantity=_f(cells[i_qty]) if i_qty is not None and cells[i_qty].strip() else None,
                meta={"action": action, "price": _f(cells[i_price]) if i_price is not None else None},
            )
        )
    return rows


# ── JStock backups (the owner's own trade journal) ───────────────────

JSTOCK_FILE = re.compile(r"(?:^|/)([^/]+)/portfolios/([^/]+)/(buy|sell)portfolio\.csv$", re.I)


def _jdate(v: str) -> str:
    return datetime.strptime(v.strip(), "%b %d, %Y").date().isoformat()


def read_jstock(files: list[tuple[str, bytes]], ignore: set[str]) -> tuple[list[Row], list[str]]:
    """Closed lots (sellportfolio) and open lots (buyportfolio) from a JStock backup.

    A journal, not a statement: a closed lot's amount is its realized gain in USD (cash flows come from
    the broker's own history), and an open lot's amount is 0 with its cost in meta."""
    keyed: list[tuple[str, Row]] = []
    skipped: Counter[str] = Counter()
    for path, data in files:
        m = JSTOCK_FILE.search(path)
        if not m:
            continue
        country, portfolio, side = m.group(1), m.group(2), m.group(3).lower()
        if portfolio in ignore or country.lower() != "unitedstate":
            skipped[portfolio] += 1
            continue
        for r in csv.DictReader(io.StringIO(data.decode("utf-8-sig", errors="replace"))):
            try:
                code, units = r["Code"].strip(), _f(r["Units"])
                if side == "sell":
                    buy_d, sell_d = _jdate(r["Purchase Date"]), _jdate(r["Date"])
                    cost = _f(r["Purchase Value"])
                    proceeds = _f(r.get("Net Selling Value") or r["Selling Value"])
                    gain = _f(r.get("Net Gain/Loss Value") or r["Gain/Loss Value"])
                    days = (datetime.fromisoformat(sell_d) - datetime.fromisoformat(buy_d)).days
                    row = Row(
                        uid="",
                        source="jstock",
                        date=sell_d,
                        kind="lot_closed",
                        amount=round(gain, 2),
                        currency="USD",
                        account=f"JStock {portfolio}",
                        counterparty=(r.get("Symbol") or code).strip(),
                        description=f"{units:g} {code}: compra {buy_d} @ {_f(r['Purchase Price']):g} → "
                        f"venta @ {_f(r['Selling Price']):g}",
                        ticker=code,
                        quantity=units,
                        meta={
                            "buy_date": buy_d,
                            "buy_price": _f(r["Purchase Price"]),
                            "sell_price": _f(r["Selling Price"]),
                            "cost": round(cost, 2),
                            "proceeds": round(proceeds, 2),
                            "holding_days": days,
                            "portfolio": portfolio,
                        },
                    )
                else:
                    buy_d = _jdate(r["Date"])
                    row = Row(
                        uid="",
                        source="jstock",
                        date=buy_d,
                        kind="lot_open",
                        amount=0.0,
                        currency="USD",
                        account=f"JStock {portfolio}",
                        counterparty=(r.get("Symbol") or code).strip(),
                        description=f"{units:g} {code} compradas @ {_f(r['Purchase Price']):g} "
                        "(abierta en JStock)",
                        ticker=code,
                        quantity=units,
                        meta={
                            "buy_price": _f(r["Purchase Price"]),
                            "cost": round(_f(r.get("Net Purchase Value") or r["Purchase Value"]), 2),
                            "portfolio": portfolio,
                        },
                    )
            except (KeyError, ValueError):
                continue
            keyed.append(("|".join([side, portfolio, *(str(v) for v in r.values())]), row))
    for uid, (_, row) in zip(_occurrence_uids("jst", [k for k, _ in keyed]), keyed, strict=True):
        row.uid = uid
    rows = [row for _, row in keyed]
    closed = sum(1 for r in rows if r.kind == "lot_closed")
    notes = [f"{closed} lotes cerrados y {len(rows) - closed} abiertos de JStock"]
    if skipped:
        notes.append("Ignoré: " + ", ".join(sorted(skipped)))
    return rows, notes


# ── SAT tax-return receipts (acuses de declaración) ──────────────────

MESES = {
    m: i
    for i, m in enumerate(
        "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1
    )
}


@dataclass
class Acuse:
    rfc: str
    ejercicio: int
    periodo: str  # "Mayo", "Del Ejercicio"…
    month: int | None  # 1-12 for monthly returns, None for the annual one
    tipo: str  # Normal / Complementaria
    annual: bool
    filed_at: str  # ISO date-time
    due_on: str | None
    operacion: str
    conceptos: list[dict[str, Any]]
    total_a_pagar: float
    ingresos: list[str]


def _dmy(v: str) -> str:
    d, m, rest = v.strip().split("/", 2)
    y, _, hm = rest.partition(" ")
    return f"{y}-{m}-{d}" + (f"T{hm}" if hm else "")


def _key(label: str) -> str:
    """'Cantidad a pagar' -> 'cantidad_a_pagar' (accents dropped)."""
    plain = label.lower().translate(str.maketrans("áéíóúñ", "aeioun"))
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_")


def is_cancel_receipt(text: str) -> bool:
    return "Folio Fiscal" in text and "Cancelaci" in text and "Impuestos que declara" not in text


def read_acuse(text: str) -> Acuse | None:
    """Parse the text of a SAT 'Acuse de recibo' for a monthly or annual return, or None."""
    if "ACUSE DE RECIBO" not in text or "IMPUESTOS FEDERALES" not in text:
        return None

    rfc = re.search(r"RFC:\s*([A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3})", text)
    ejercicio = re.search(r"Ejercicio:\s*(\d{4})", text)
    filed = re.search(r"Fecha y hora de presentaci.n:\s*(\d{2}/\d{2}/\d{4} \d{2}:\d{2})", text)
    operacion = re.search(r"N.mero de operaci.n:\s*(\d+)", text)
    periodo = re.search(r"Per.odo de la declaraci.n:\s*(Del Ejercicio|[A-Za-zÁÉÍÓÚáéíóú]+)", text)
    if not (rfc and ejercicio and filed and operacion and periodo):
        return None
    due = re.search(r"(?:Vencimiento Obligaci.n|Fecha de vencimiento):\s*(\d{2}/\d{2}/\d{4})", text)
    tipo = re.search(r"Tipo de declaraci.n:\s*(\w+)", text)
    per = periodo.group(1).strip()
    annual = "EJERCICIO" in text.split("IMPUESTOS FEDERALES", 1)[0].upper() or per.lower() == "del ejercicio"

    conceptos: list[dict[str, Any]] = []
    block = re.search(
        r"Impuestos que declara:(.*?)(?:INGRESOS QUE DECLARA|Sello digital|ACUSE DE RECIBO|$)", text, re.S
    )
    for ln in block.group(1).splitlines() if block else []:
        label, sep, value = ln.partition(":")
        if not sep:
            continue
        if label.strip().lower().startswith("concepto de pago"):
            conceptos.append({"concepto": value.strip()})
        elif conceptos and re.fullmatch(r"\s*-?\$?[\d,]+(\.\d+)?\s*", value):
            conceptos[-1][_key(label)] = _f(value)
    ingresos: list[str] = []
    inc = re.search(r"INGRESOS QUE DECLARA:(.*?)(?:Sello digital|$)", text, re.S)
    if inc:
        ingresos = [x.strip() for x in inc.group(1).splitlines() if x.strip()]
    total = re.search(r"Importe total\s*a\s*pagar:\s*\$?([\d,]+(?:\.\d+)?)", text)
    return Acuse(
        rfc=rfc.group(1),
        ejercicio=int(ejercicio.group(1)),
        periodo=per,
        month=None if annual else MESES.get(per.lower()),
        tipo=tipo.group(1) if tipo else "Normal",
        annual=annual,
        filed_at=_dmy(filed.group(1)),
        due_on=_dmy(due.group(1)) if due else None,
        operacion=operacion.group(1),
        conceptos=conceptos,
        total_a_pagar=_f(total.group(1)) if total else sum(c.get("cantidad_a_pagar", 0) for c in conceptos),
        ingresos=ingresos,
    )


def acuse_row(a: Acuse) -> Row:
    """One ledger entry per return, dated at the end of the period it declares; amount = what it asked
    to pay."""
    month = 12 if a.annual or not a.month else a.month
    date = f"{a.ejercicio}-{month:02d}-{calendar.monthrange(a.ejercicio, month)[1]:02d}"
    parts = []
    for c in a.conceptos:
        name = c["concepto"]
        short = "IVA" if "valor agregado" in name.lower() or name.upper().startswith("IVA") else name
        short = "ISR" if short.upper().startswith("ISR PERSONAS") else short
        if c.get("a_favor"):
            parts.append(f"{short}: a favor {c['a_favor']:,.0f}")
        else:
            parts.append(f"{short}: {c.get('cantidad_a_pagar', 0):,.0f}")
    label = "Declaración anual" if a.annual else f"Declaración mensual {a.periodo}"
    return Row(
        uid=f"acuse:{a.operacion}",
        source="sat",
        date=date,
        kind="tax_return",
        amount=-round(a.total_a_pagar, 2) or 0.0,  # never -0.0
        currency="MXN",
        account=f"SAT {a.rfc}",
        counterparty="SAT",
        description=f"{label} {a.ejercicio} ({a.tipo}) · " + "; ".join(parts),
        category="impuestos",
        meta={
            "ejercicio": a.ejercicio,
            "periodo": a.periodo,
            "month": a.month,
            "annual": a.annual,
            "tipo": a.tipo,
            "filed_at": a.filed_at,
            "due_on": a.due_on,
            "operacion": a.operacion,
            "conceptos": a.conceptos,
            "ingresos": a.ingresos,
        },
    )


# ── Bank statements and anything else (Claude) ───────────────────────

MoveKind = Literal[
    "deposit",
    "withdrawal",
    "transfer_in",
    "transfer_out",
    "card_purchase",
    "payroll",
    "fee",
    "interest",
    "tax",
    "loan_payment",
    "investment",
    "refund",
    "other",
]


class Movement(BaseModel):
    date: str = Field(description="YYYY-MM-DD")
    description: str = Field(description="As printed, cleaned up")
    amount: float = Field(description="Signed from the account holder's side: + money in, - money out")
    kind: MoveKind
    counterparty: str = Field(description="Who paid or was paid, if identifiable; empty otherwise")
    reference: str = Field(description="Bank reference / folio if printed; empty otherwise")


class Statement(BaseModel):
    institution: str = Field(description="e.g. BBVA México, Nelnet, Fidelity")
    account: str = Field(description="Account or card number, last 4 digits only, e.g. ····1234")
    currency: Literal["MXN", "USD"]
    period_start: str = Field(description="YYYY-MM-DD, empty if not printed")
    period_end: str = Field(description="YYYY-MM-DD, empty if not printed")
    opening_balance: float | None
    closing_balance: float | None
    movements: list[Movement]


EXTRACT_PROMPT = (
    "This is one of the account holder's own financial documents (bank or loan statement, or an "
    "export). Extract EVERY movement in the period, in order, exactly as printed - do not merge, "
    "summarize or skip any. Sign each amount from the holder's side (+ money in, - money out). "
    "Mask account numbers to the last 4 digits. If the document has no movements, return an empty list."
)


def statement_rows(st: Statement, doc_label: str) -> list[Row]:
    account = f"{st.institution} {st.account}".strip()
    keys = [f"{account}|{m.date}|{m.amount:.2f}|{m.description}|{m.reference}" for m in st.movements]
    rows = []
    for uid, m in zip(_occurrence_uids("st", keys), st.movements, strict=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", m.date):
            continue
        rows.append(
            Row(
                uid=uid,
                source="bank",
                date=m.date,
                kind=m.kind,
                amount=round(m.amount, 2),
                currency=st.currency,
                account=account,
                counterparty=m.counterparty or None,
                description=m.description[:300],
                meta={"reference": m.reference, "doc": doc_label},
            )
        )
    return rows


def balance_check(st: Statement) -> str | None:
    """A warning when the movements don't add up to the statement's own balances."""
    if st.opening_balance is None or st.closing_balance is None or not st.movements:
        return None
    moved = round(sum(m.amount for m in st.movements), 2)
    expected = round(st.closing_balance - st.opening_balance, 2)
    if abs(moved - expected) > 1.0:
        return (
            f"Los movimientos suman {moved:,.2f} pero el saldo cambió {expected:,.2f}: "
            "puede faltar algún movimiento."
        )
    return None


def document_block(data: bytes, filename: str) -> dict[str, Any]:
    if data[:5] == b"%PDF-":
        return {
            "type": "document",
            "title": filename[:100],
            "source": {
                "type": "base64",
                "media_type": "application/pdf",
                "data": base64.standard_b64encode(data).decode(),
            },
        }
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return {
        "type": "document",
        "title": filename[:100],
        "source": {"type": "text", "media_type": "text/plain", "data": text[:400_000]},
    }


def looks_like_text(data: bytes) -> bool:
    sample = data[:2048]
    return b"\x00" not in sample


def sniff(name: str, data: bytes) -> str:
    n = name.lower()
    if n.endswith(".zip") or data[:4] == b"PK\x03\x04":
        return "zip"
    if n.endswith(".xml") or (data.lstrip()[:200].find(b"Comprobante") >= 0):
        return "xml"
    if data[:5] == b"%PDF-":
        return "pdf"
    if looks_like_text(data):
        return "text"
    return "unsupported"


def io_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return io.TextIOWrapper(io.BytesIO(data), errors="replace").read()
