"""Mis finanzas: CFDI/Fidelity/statement parsing, dedupe, owner-only API and the chat tool."""

import asyncio
import io
import zipfile

import pytest
from conftest import sse_events, text, tool

from cecil import db, finance
from cecil import finance_parse as fp

ME = "BUEC900101AB1"  # the owner (persona física, 13 chars)
EMPLOYER = "EMP010101AA1"
CLIENT = "CLI020202BB2"
DOCTOR = "MEDG800101CC3"


def cfdi(
    uuid,
    tipo,
    emisor,
    receptor,
    total,
    subtotal=None,
    *,
    fecha="2025-03-15T10:00:00",
    uso="G03",
    impuestos="",
    complemento="",
    moneda="MXN",
    tipo_cambio="",
):
    tc = f' TipoCambio="{tipo_cambio}"' if tipo_cambio else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital"
  xmlns:nomina12="http://www.sat.gob.mx/nomina12" xmlns:pago20="http://www.sat.gob.mx/Pagos20"
  Version="4.0" Fecha="{fecha}" SubTotal="{subtotal if subtotal is not None else total}" Total="{total}"
  Moneda="{moneda}"{tc} TipoDeComprobante="{tipo}" MetodoPago="PUE" FormaPago="03">
  <cfdi:Emisor Rfc="{emisor[0]}" Nombre="{emisor[1]}" RegimenFiscal="612"/>
  <cfdi:Receptor Rfc="{receptor[0]}" Nombre="{receptor[1]}" UsoCFDI="{uso}"/>
  <cfdi:Conceptos><cfdi:Concepto Descripcion="Servicio" Importe="{total}">
    <cfdi:Impuestos><cfdi:Traslados><cfdi:Traslado Impuesto="002" Importe="999"/></cfdi:Traslados></cfdi:Impuestos>
  </cfdi:Concepto></cfdi:Conceptos>
  {impuestos}
  <cfdi:Complemento>{complemento}<tfd:TimbreFiscalDigital UUID="{uuid}" FechaTimbrado="{fecha}"/></cfdi:Complemento>
</cfdi:Comprobante>""".encode()


def payroll(uuid, net, *, fecha_pago="2025-03-15"):
    nomina = f"""<nomina12:Nomina FechaPago="{fecha_pago}" TotalPercepciones="{net + 4000}" TotalDeducciones="4000"
      TotalOtrosPagos="0"><nomina12:Deducciones>
      <nomina12:Deduccion TipoDeduccion="002" Importe="3500"/><nomina12:Deduccion TipoDeduccion="001" Importe="500"/>
    </nomina12:Deducciones></nomina12:Nomina>"""
    return cfdi(uuid, "N", (EMPLOYER, "Empresa SA"), (ME, "Carlos"), net, complemento=nomina, uso="CN01")


def fees_invoice(uuid, subtotal=10000.0):
    iva, isr, iva_ret = subtotal * 0.16, subtotal * 0.10, round(subtotal * 0.106667, 2)
    imp = f"""<cfdi:Impuestos TotalImpuestosTrasladados="{iva}" TotalImpuestosRetenidos="{isr + iva_ret}">
      <cfdi:Retenciones><cfdi:Retencion Impuesto="001" Importe="{isr}"/><cfdi:Retencion Impuesto="002"
      Importe="{iva_ret}"/></cfdi:Retenciones>
      <cfdi:Traslados><cfdi:Traslado Impuesto="002" Importe="{iva}"/></cfdi:Traslados></cfdi:Impuestos>"""
    total = round(subtotal + iva - isr - iva_ret, 2)
    return cfdi(
        uuid,
        "I",
        (ME, "Carlos"),
        (CLIENT, "Cliente SC"),
        total,
        subtotal,
        impuestos=imp,
        fecha="2025-04-02T09:00:00",
    )


def zip_of(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


SAT_ZIP = {
    "a.xml": payroll("UUID-PAY-1", 30000),
    "b.xml": payroll("UUID-PAY-2", 30000, fecha_pago="2025-03-31"),
    "c.xml": fees_invoice("UUID-FEE-1"),
    "d.xml": cfdi(
        "UUID-DOC-1",
        "I",
        (DOCTOR, "Dra. Pérez"),
        (ME, "Carlos"),
        1160,
        1000,
        uso="D01",
        impuestos='<cfdi:Impuestos><cfdi:Traslados><cfdi:Traslado Impuesto="002" Importe="160"/>'
        "</cfdi:Traslados></cfdi:Impuestos>",
        fecha="2025-04-20T12:00:00",
    ),
    "e.xml": cfdi(
        "UUID-PAY-REP",
        "P",
        (ME, "Carlos"),
        (CLIENT, "Cliente SC"),
        0,
        complemento='<pago20:Pagos><pago20:Totales MontoTotalPagos="8933.33"/></pago20:Pagos>',
    ),
}

FIDELITY_CSV = """

Brokerage

Run Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Accrued Interest ($),Amount ($),Settlement Date
03/03/2025,Electronic Funds Transfer Received (Cash),,No Description,Cash,0,,,,,2000,
03/04/2025,YOU BOUGHT VANGUARD S&P 500 ETF (VOO) (Cash),VOO,VANGUARD S&P 500 ETF,Cash,2,500,,,,-1000,03/05/2025
03/28/2025,DIVIDEND RECEIVED VANGUARD S&P 500 ETF (VOO) (Cash),VOO,VANGUARD S&P 500 ETF,Cash,0,,,,,3.1,
03/28/2025,DIVIDEND RECEIVED VANGUARD S&P 500 ETF (VOO) (Cash),VOO,VANGUARD S&P 500 ETF,Cash,0,,,,,3.1,


"The data and information in this spreadsheet is provided to you solely for your use..."
"""


def run(doc):
    asyncio.run(finance.process(doc["id"]))
    return db.query_one("SELECT * FROM fin_docs WHERE id = ?", (doc["id"],))


# ── Parsing ──────────────────────────────────────────────────────────


def test_cfdi_kinds_signs_and_taxes(make_user):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    doc = run(finance.add_file(uid, "sat-2025.zip", zip_of(SAT_ZIP)))
    assert doc["status"] == "done" and doc["entries"] == 5 and doc["kind"] == "sat", doc
    rows = {r["uid"]: r for r in finance._rows(uid)}
    pay = rows["cfdi:UUID-PAY-1"]
    assert pay["kind"] == "payroll" and pay["amount"] == 30000 and pay["meta"]["isr_retenido"] == 3500
    fee = rows["cfdi:UUID-FEE-1"]
    assert fee["kind"] == "invoice_issued" and fee["amount"] > 0 and fee["counterparty"] == "Cliente SC"
    assert (
        fee["meta"]["isr_retenido"] == 1000 and fee["meta"]["iva_trasladado"] == 1600
    )  # not per-concepto 999
    doc_exp = rows["cfdi:UUID-DOC-1"]
    assert doc_exp["amount"] == -1160 and doc_exp["category"].startswith("Honorarios médicos")
    assert rows["cfdi:UUID-PAY-REP"]["kind"] == "payment_issued"

    s = finance.summary(uid, 2025)
    t = s["totals"]
    assert s["rfc"] == ME and t["payroll_net"] == 60000 and t["isr_payroll"] == 7000
    assert t["invoiced_subtotal"] == 10000 and t["isr_withheld_by_clients"] == 1000
    assert t["personal_deductions"] == 1160 and "8933" not in str(t)  # payment complements never double count
    march = next(m for m in s["months"] if m["month"] == "2025-03")
    assert march["payroll"] == 60000


def test_same_cfdis_again_are_skipped_not_duplicated(make_user):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    run(finance.add_file(uid, "sat.zip", zip_of(SAT_ZIP)))
    again = run(finance.add_file(uid, "sat-again.zip", zip_of({**SAT_ZIP, "x.txt": b"readme"})))
    assert again["entries"] == 0 and again["skipped"] == 5
    assert finance.add_file(uid, "sat.zip", zip_of(SAT_ZIP))["duplicate"]  # identical bytes
    assert db.query_one("SELECT COUNT(*) n FROM fin_entries")["n"] == 5


def test_owner_rfc_needs_a_clear_answer():
    one_invoice = [fp.read_cfdi(fees_invoice("U1"))]
    assert fp.owner_rfc(one_invoice, None) == ME  # the persona física side
    assert fp.owner_rfc([fp.read_cfdi(payroll("U2", 1))], None) == ME
    assert fp.owner_rfc(one_invoice, "KNOWN000000X1") == "KNOWN000000X1"


def test_hostile_files_are_refused(make_user):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><cfdi:Comprobante/>'
    with pytest.raises(fp.ParseError):
        fp.read_cfdi(bomb)
    with pytest.raises(finance.FinanceError):
        finance.add_file(uid, "x.exe", b"MZ\x00\x00binary")
    big = zipfile.ZipInfo("huge.xml")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(big, b"0" * (finance.ZIP_MAX_MEMBER_BYTES + 10))
    doc = run(finance.add_file(uid, "bomb.zip", buf.getvalue()))
    assert doc["status"] == "error" and "demasiado" in doc["note"]


def test_fidelity_csv(make_user):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    doc = run(finance.add_file(uid, "Accounts_History.csv", FIDELITY_CSV.encode()))
    assert doc["kind"] == "fidelity" and doc["entries"] == 4  # two identical dividend rows are both kept
    kinds = [r["kind"] for r in finance._rows(uid)]
    assert kinds == ["deposit", "buy", "dividend", "dividend"]
    t = finance.summary(uid, 2025)["totals"]
    assert t["fidelity_net_deposits"] == 2000 and t["fidelity_bought"] == 1000 and t["fidelity_income"] == 6.2


def test_bank_statement_via_model_with_balance_check(make_user, monkeypatch):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    st = fp.Statement(
        institution="BBVA México",
        account="····1234",
        currency="MXN",
        period_start="2025-03-01",
        period_end="2025-03-31",
        opening_balance=1000,
        closing_balance=31000,
        movements=[
            fp.Movement(
                date="2025-03-15",
                description="NOMINA EMPRESA SA",
                amount=30000,
                kind="payroll",
                counterparty="Empresa SA",
                reference="123",
            ),
            fp.Movement(
                date="2025-03-20",
                description="SPEI ENVIADO FIDELITY",
                amount=-5000,
                kind="transfer_out",
                counterparty="Fidelity",
                reference="456",
            ),
        ],
    )

    async def fake(user_id, filename, data):
        return st

    monkeypatch.setattr(finance, "extract_statement", fake)
    doc = run(finance.add_file(uid, "estado-marzo.pdf", b"%PDF-1.7 fake"))
    assert doc["kind"] == "statement" and doc["entries"] == 2
    assert "puede faltar" in doc["note"]  # moved 25,000 but the balance changed 30,000
    t = finance.summary(uid, 2025)["totals"]
    assert t["bank_in"] == 30000 and t["bank_out"] == 5000


# ── API ──────────────────────────────────────────────────────────────


def test_api_upload_summary_entries_facts_delete(client, owner, monkeypatch):
    started = []
    monkeypatch.setattr(finance, "start", lambda doc_id: started.append(doc_id))
    r = client.post(
        "/api/finance/files",
        headers=owner,
        files=[
            ("files", ("sat.zip", zip_of(SAT_ZIP), "application/zip")),
            ("files", ("virus.exe", b"MZ\x00\x00", "application/octet-stream")),
        ],
    )
    assert r.status_code == 200, r.text
    ok, bad = r.json()
    assert ok["status"] == "processing" and bad["status"] == "error"
    asyncio.run(finance.process(started[0]))
    assert client.get("/api/finance/files", headers=owner).json()[0]["entries"] == 5
    s = client.get("/api/finance/summary?year=2025", headers=owner).json()
    assert s["totals"]["payroll_net"] == 60000 and s["years"] == [2025]
    e = client.get("/api/finance/entries?q=cliente", headers=owner).json()
    assert e["total"] == 2  # the invoice and its payment complement
    f = client.post(
        "/api/finance/facts",
        headers=owner,
        json={
            "label": "Nelnet préstamo estudiantil",
            "amount": 215,
            "currency": "USD",
            "frequency": "monthly",
            "starts_on": "2027-01",
        },
    ).json()
    assert client.get("/api/finance/summary", headers=owner).json()["facts"][0]["label"].startswith("Nelnet")
    client.delete(f"/api/finance/facts/{f['id']}", headers=owner)
    assert client.delete(f"/api/finance/files/{ok['id']}", headers=owner).json()["status"] == "deleted"
    assert db.query_one("SELECT COUNT(*) n FROM fin_entries")["n"] == 0


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/finance/files"),
        ("get", "/api/finance/summary"),
        ("get", "/api/finance/entries"),
        ("delete", "/api/finance/files/1"),
        ("delete", "/api/finance/facts/1"),
    ],
)
def test_friends_never_reach_finance(client, owner, friend, method, path):
    assert getattr(client, method)(path, headers=friend).status_code == 403


def test_friend_upload_and_fact_are_forbidden(client, owner, friend):
    r = client.post("/api/finance/files", headers=friend, files=[("files", ("a.xml", b"<x/>", "text/xml"))])
    assert r.status_code == 403
    assert client.post("/api/finance/facts", headers=friend, json={"label": "x"}).status_code == 403


# ── Chat tool ────────────────────────────────────────────────────────


def chat(client, headers, msg):
    with client.stream("POST", "/api/chat", json={"text": msg, "attachments": []}, headers=headers) as r:
        assert r.status_code == 200
        return sse_events(r)


def test_only_the_owner_gets_the_ledger_tool(client, owner, friend, fake_claude):
    oid = db.query_one("SELECT id FROM users WHERE role = 'owner'")["id"]
    run(finance.add_file(oid, "sat.zip", zip_of(SAT_ZIP)))
    args = {
        "view": "overview",
        "year": 0,
        "source": "any",
        "kind": "any",
        "date_from": "",
        "date_to": "",
        "search": "",
        "group_by": "none",
    }
    fake_claude.turns = [
        ([tool("my_finances", args)], "tool_use"),
        ([text("Ganaste 60 mil de nómina.")], "end_turn"),
    ]
    chat(client, owner, "¿Cuánto me pagaron de nómina este año?")
    chats = [c for c in fake_claude.calls if c["kind"] == "chat"]
    assert "my_finances" in [t["name"] for t in chats[0]["tools"]]
    assert "private ledger" in chats[0]["messages"][-1]["content"]
    result = chats[1]["messages"][-1]["content"][0]["content"]
    assert '"payroll_net": 60000' in result and ME in result

    fake_claude.calls.clear()
    fake_claude.turns = [([text("hola")], "end_turn")]
    chat(client, friend, "¿cuánto gana Carlos?")
    fchat = [c for c in fake_claude.calls if c["kind"] == "chat"][0]
    assert "my_finances" not in [t["name"] for t in fchat["tools"]]
    assert "private ledger" not in fchat["messages"][-1]["content"]


def test_tool_refuses_a_friend_even_if_called(client, friend, fake_claude):
    args = {
        "view": "overview",
        "year": 0,
        "source": "any",
        "kind": "any",
        "date_from": "",
        "date_to": "",
        "search": "",
        "group_by": "none",
    }
    fake_claude.turns = [([tool("my_finances", args)], "tool_use"), ([text("no")], "end_turn")]
    chat(client, friend, "x")
    result = [c for c in fake_claude.calls if c["kind"] == "chat"][1]["messages"][-1]["content"][0]
    assert result["is_error"]


# ── Fidelity: what moves cash and what doesn't ───────────────────────

FIDELITY_EVENTS = """Run Date,Action,Symbol,Description,Type,Quantity,Price ($),Commission ($),Fees ($),Accrued Interest ($),Amount ($),Settlement Date
02/29/2024,TRANSFER OF ASSETS ACAT RECEIVE ALPHABET INC CAP STK CL A (GOOGL) (Cash),GOOGL,ALPHABET INC CAP STK CL A,Cash,15,,,,,2076.9,
02/29/2024,TRANSFER OF ASSETS ACAT RECEIVE (Cash),,No Description,Cash,0,,,,,327.43,
07/18/2022,DISTRIBUTION ALPHABET INC CAP STK CL A (GOOGL) (Cash),GOOGL,ALPHABET INC CAP STK CL A,Cash,19,,,,,2071.57,
06/17/2024,REVERSE SPLIT R/S FROM 92766K106#REOR M0051587780001 VIRGIN GALACTIC (SPCE) (Cash),SPCE,VIRGIN GALACTIC,Cash,5,,,,,58.5,
04/25/2025,OTHER DEBIT transfer to Fidelity Crypto a/c (Cash),,No Description,Cash,0,,,,,-1000,
06/30/2025,OTHER CREDIT transfer from Fidelity Crypto a/c (Cash),,No Description,Cash,0,,,,,850,
12/08/2025,WIRE TRANSFER TO BANK (Cash),,No Description,Cash,0,,,,,-796.95,
08/24/2026,IN LIEU OF FRX SHARE LEU PAYOUT GAMESQUARE (GAME) (Cash),GAME,GAMESQUARE,Cash,0,,,,,2.17,
"""


def test_fidelity_non_cash_events_are_not_money():
    kinds = {(r.date, r.kind) for r in fp.read_fidelity(FIDELITY_EVENTS)}
    assert kinds == {
        ("2024-02-29", "acat_in"),  # shares from another broker
        ("2024-02-29", "deposit"),  # the cash that came with them
        ("2022-07-18", "corporate_action"),  # 20:1 split paid as a share distribution
        ("2024-06-17", "corporate_action"),
        ("2025-04-25", "transfer_out"),
        ("2025-06-30", "transfer_in"),
        ("2025-12-08", "withdrawal"),
        ("2026-08-24", "cash_in_lieu"),
    }


# ── SAT acuses (tax-return receipts) ─────────────────────────────────


def acuse_text(periodo, filed, op, conceptos, *, tipo="Normal", annual=False, total=None):
    head = "DECLARACIÓN DEL EJERCICIO" if annual else "DECLARACIÓN PROVISIONAL O DEFINITIVA"
    lines = []
    for i, (name, fields) in enumerate(conceptos, 1):
        lines.append(f"Concepto de pago {i}: {name}")
        lines += [f"{k}: {v}" for k, v in fields.items()]
    return (
        "Impuestos que declara:\n" + "\n".join(lines) + f"\nACUSE DE RECIBO\n{head} DE IMPUESTOS FEDERALES\n"
        f"RFC: {ME} Hoja 1 de 3\nNombre: CARLOS\nTipo de declaración: {tipo}\n"
        f"Periodicidad: Mensual Período de la declaración: {periodo}\n"
        f"Ejercicio: 2025 Fecha y hora de presentación: {filed}\n"
        "Medio de presentación: Internet Vencimiento Obligación: 17/07/2025\n"
        f"Versión: 16 Número de operación: {op}\nSello digital :\nabc==\n"
        + (f"Línea de\nCaptura: 0425 3TDT Importe totala pagar:\n${total}\n" if total else "")
    )


ISR = "ISR personas físicas. Actividad empresarial y profesional"
IVA = "Impuesto al Valor Agregado. Personas físicas"
JUNE = acuse_text(
    "Junio",
    "15/07/2025 11:01",
    "111",
    [(ISR, {"A cargo": 0, "Cantidad a cargo": 0, "Cantidad a pagar": 0}), (IVA, {"A favor": 110})],
)
MAY = acuse_text(
    "Mayo",
    "01/06/2025 15:54",
    "222",
    [(ISR, {"A cargo": 0, "Cantidad a pagar": 0}), (IVA, {"A cargo": 320, "Cantidad a pagar": 320})],
    total=320,
)
MAY_FIX = acuse_text(
    "Mayo",
    "20/06/2025 09:00",
    "333",
    [(ISR, {"Cantidad a pagar": 150}), (IVA, {"Cantidad a pagar": 320})],
    tipo="Complementaria",
    total="1,470",
)
ANNUAL = acuse_text(
    "Del Ejercicio", "22/04/2026 13:08", "444", [("ISR PERSONAS FÍSICAS", {"A favor": "1,265"})], annual=True
)


def test_read_acuse_monthly_and_annual():
    a = fp.read_acuse(MAY)
    assert (a.rfc, a.ejercicio, a.month, a.tipo, a.operacion) == (ME, 2025, 5, "Normal", "222")
    assert a.filed_at == "2025-06-01T15:54" and a.due_on == "2025-07-17" and a.total_a_pagar == 320
    row = fp.acuse_row(a)
    assert (row.date, row.kind, row.amount, row.uid) == ("2025-05-31", "tax_return", -320, "acuse:222")
    j = fp.acuse_row(fp.read_acuse(JUNE))
    assert j.amount == 0 and "IVA: a favor 110" in j.description
    y = fp.read_acuse(ANNUAL)
    assert y.annual and y.month is None and y.conceptos[0]["a_favor"] == 1265
    assert fp.acuse_row(y).date == "2025-12-31"
    assert fp.read_acuse("RFC Emisor: x\nFolio Fiscal Estatus de Proceso de Cancelación") is None


def test_acuses_upload_and_summary(make_user, monkeypatch):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    texts = {
        b"%PDF-1.4 may": MAY,
        b"%PDF-1.4 jun": JUNE,
        b"%PDF-1.4 fix": MAY_FIX,
        b"%PDF-1.4 annual": ANNUAL,
    }
    texts[b"%PDF-1.4 cancel"] = "RFC Emisor:\nFolio Fiscal Estatus de Proceso de\nCancelación"

    def no_model(*a, **k):
        raise AssertionError("acuses must not reach the model")

    monkeypatch.setattr(finance, "pdf_text", lambda data, **_: texts[data])
    monkeypatch.setattr(finance, "extract_statement", no_model)
    for name, data in [
        ("may.pdf", b"%PDF-1.4 may"),
        ("jun.pdf", b"%PDF-1.4 jun"),
        ("y.pdf", b"%PDF-1.4 annual"),
    ]:
        doc = run(finance.add_file(uid, name, data))
        assert doc["status"] == "done" and doc["kind"] == "acuse" and doc["entries"] == 1
    bad = run(finance.add_file(uid, "acusecancelacion0.pdf", b"%PDF-1.4 cancel"))
    assert bad["status"] == "error" and "cancelación" in bad["note"]

    s = finance.summary(uid, 2025)
    assert [d["period"] for d in s["returns"]] == ["2025-05", "2025-06", "anual"]
    assert s["totals"]["iva_paid_to_sat"] == 320 and s["totals"]["iva_a_favor_declared"] == 110
    assert s["totals"]["annual_isr_a_favor"] == 1265
    assert s["returns_missing"][:2] == ["2025-07", "2025-08"]  # after May, nothing filed for July on

    # A complementaria for May replaces the original return
    run(finance.add_file(uid, "may-fix.pdf", b"%PDF-1.4 fix"))
    s = finance.summary(uid, 2025)
    may = next(d for d in s["returns"] if d["period"] == "2025-05")
    assert may["tipo"] == "Complementaria" and may["isr_a_pagar"] == 150
    assert s["totals"]["isr_provisional_paid"] == 150 and s["totals"]["iva_paid_to_sat"] == 320
    over = finance.tool_query(uid, {"view": "overview", "year": 2025})
    assert over["tax_returns_filed"] and "2025-07" in over["months_without_a_return_acuse"]


# ── JStock journal, reconciled against Fidelity ──────────────────────

JST_HEAD_SELL = (
    '"Code","Symbol","Purchase Date","Date","Units","Selling Price","Purchase Price","Selling Value",'
    '"Purchase Value","Purchase Broker","Purchase Clearing Fee","Purchase Stamp Duty","Gain/Loss Price",'
    '"Gain/Loss Value","Gain/Loss %","Broker","Clearing Fee","Stamp Duty","Net Selling Value",'
    '"Net Gain/Loss Value","Net Gain/Loss %","Comment"\n'
)
JST_HEAD_BUY = (
    '"Code","Symbol","Date","Units","Purchase Price","Current Price","Purchase Value","Current Value",'
    '"Gain/Loss Price","Gain/Loss Value","Gain/Loss %","Broker","Clearing Fee","Stamp Duty",'
    '"Net Purchase Value","Net Gain/Loss Value","Net Gain/Loss %","Comment"\n'
)


def jsell(code, bought, sold, units, buy_px, sell_px):
    cost, value = units * buy_px, units * sell_px
    cells = [code, code, bought, sold, units, sell_px, buy_px, value, cost, 0, 0, 0, sell_px - buy_px]
    cells += [value - cost, 0, 0, 0, 0, value, value - cost, 0, ""]
    return ",".join(f'"{c}"' for c in cells) + "\n"


def jbuy(code, bought, units, px):
    cells = [
        code,
        code,
        bought,
        units,
        px,
        px,
        units * px,
        units * px,
        0,
        0,
        0,
        0,
        0,
        0,
        units * px,
        0,
        0,
        "",
    ]
    return ",".join(f'"{c}"' for c in cells) + "\n"


def jstock_backup():
    raw = zip_of(
        {
            "UnitedState/portfolios/My Portfolio/sellportfolio.csv": JST_HEAD_SELL
            + jsell("NVDA", "Oct 20, 2020", "Nov 5, 2020", 1, 548.3, 564.0)  # earlier broker
            + jsell("VOO", "Mar 4, 2025", "Mar 20, 2025", 2, 500.0, 520.0)  # Fidelity has it
            + jsell("ABC", "Jan 2, 2025", "Jun 1, 2025", 10, 10.0, 12.0),  # Fidelity doesn't
            "UnitedState/portfolios/My Portfolio/buyportfolio.csv": JST_HEAD_BUY
            + jbuy("FVRR", "Oct 20, 2020", 6, 178.35),
            "UnitedState/portfolios/Legacy Corp/buyportfolio.csv": JST_HEAD_BUY
            + jbuy("TSLA", "Sep 9, 2021", 33, 754.86),
        }
    )
    return zip_of({"backup-raw.zip": raw, "backup-info.json": b'{"versionId":1107}'})


FIDELITY_SALES = FIDELITY_CSV.replace(
    "03/28/2025,DIVIDEND",
    "03/20/2025,YOU SOLD VANGUARD S&P 500 ETF (VOO) (Cash),VOO,VANGUARD S&P 500 ETF,Cash,-2,520,,,,1040,03/21/2025\n"
    "07/01/2025,YOU SOLD XYZ CORP (XYZ) (Cash),XYZ,XYZ CORP,Cash,-5,30,,,,150,07/02/2025\n"
    "03/28/2025,DIVIDEND",
    1,
)


def test_jstock_lots_are_reconciled_with_fidelity(make_user):
    uid = make_user("owner2@test.io", "owner-password-1", "Carlos", role="owner")
    finance._set(uid, "jstock_ignore", '["Legacy Corp"]')
    run(finance.add_file(uid, "Accounts_History.csv", FIDELITY_SALES.encode()))
    doc = run(finance.add_file(uid, "jstock_backup.zip", jstock_backup()))
    assert doc["kind"] == "jstock" and doc["entries"] == 4 and "Legacy Corp" in doc["note"]
    assert not finance._rows(uid, "AND ticker = 'TSLA'")  # not the owner's portfolio

    r25 = finance.summary(uid, 2025)
    status = {lot["ticker"]: lot["status"] for lot in r25["realized"]["lots"]}
    assert status == {"VOO": "confirmed", "ABC": "not_in_fidelity"}
    assert r25["totals"]["realized_gain_usd"] == 40 and r25["totals"]["realized_unconfirmed_usd"] == 20
    assert [s["ticker"] for s in r25["realized"]["sales_without_cost"]] == ["XYZ"]
    assert r25["totals"]["fidelity_sales_without_cost_usd"] == 150
    r20 = finance.summary(uid, 2020)
    assert (
        r20["realized"]["lots"][0]["status"] == "before_fidelity"
        and r20["totals"]["realized_gain_usd"] == 15.7
    )

    # Until the old broker's shares arrive at Fidelity (ACAT), a sale Fidelity lacks happened there
    acat = FIDELITY_CSV.replace(
        "03/28/2025,DIVIDEND",
        "07/15/2025,TRANSFER OF ASSETS ACAT RECEIVE ABC CORP (ABC) (Cash),ABC,ABC CORP,Cash,3,,,,,99,\n"
        "03/28/2025,DIVIDEND",
        1,
    )
    run(finance.add_file(uid, "acat.csv", acat.encode()))
    lots = finance.summary(uid, 2025)["realized"]["lots"]
    assert {lot["ticker"]: lot["status"] for lot in lots} == {"VOO": "confirmed", "ABC": "before_fidelity"}

    again = run(finance.add_file(uid, "jstock_backup (1).zip", jstock_backup() + b""))
    assert again.get("duplicate") or again["entries"] == 0  # same backup twice adds nothing
