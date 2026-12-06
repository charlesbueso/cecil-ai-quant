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
