"""Download your own CFDIs from the SAT (Descarga Masiva) - runs on YOUR computer, never on the Zero.

Uses your e.firma (FIEL). The .key never leaves this machine and the password is asked for each
time (never stored). The result is one ZIP per package in --out; drag them into Cecil → Mis finanzas.

Setup (once, in its own environment so nothing touches Cecil's):
    python -m venv %USERPROFILE%\\sat-venv
    %USERPROFILE%\\sat-venv\\Scripts\\pip install satcfdi        # MIT, github.com/SAT-CFDI/python-satcfdi

Run:
    %USERPROFILE%\\sat-venv\\Scripts\\python backend/scripts/sat_descarga.py ^
        --cer C:\\ruta\\a\\tu_efirma.cer --key C:\\ruta\\a\\tu_efirma.key --year 2025 --out C:\\sat

    --year can repeat (--year 2024 --year 2025). Both issued (emitidos: your invoices) and received
    (recibidos: payroll, expenses) are requested. The SAT prepares packages asynchronously: this
    script waits and polls; it can take minutes to hours. If you stop it, re-run with --resume to
    keep polling the same requests (saved in --out/solicitudes.json) instead of asking again
    (the SAT limits repeated identical requests).
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import sys
import time
from datetime import date
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cer", required=True, type=Path, help="e.firma certificate (.cer)")
    ap.add_argument("--key", required=True, type=Path, help="e.firma private key (.key)")
    ap.add_argument("--year", type=int, action="append", help="year to download (repeatable)")
    ap.add_argument("--out", type=Path, default=Path("sat-descargas"))
    ap.add_argument("--only", choices=["emitidos", "recibidos"], help="just one side")
    ap.add_argument("--resume", action="store_true", help="keep polling saved requests")
    ap.add_argument("--every", type=int, default=60, help="seconds between status checks")
    args = ap.parse_args()

    try:
        from satcfdi.models import Signer
        from satcfdi.pacs.sat import SAT, EstadoComprobante, EstadoSolicitud, TipoDescargaMasivaTerceros
    except ImportError:
        print("Falta satcfdi. Instálalo en su propio venv:  pip install satcfdi", file=sys.stderr)
        return 2

    password = getpass.getpass("Contraseña de tu e.firma (no se guarda): ")
    signer = Signer.load(certificate=args.cer.read_bytes(), key=args.key.read_bytes(), password=password)
    del password
    sat = SAT(signer=signer)
    if signer.rfc is None:
        print("Ese .cer no trae RFC. ¿Es el de tu e.firma (no el del sello digital)?", file=sys.stderr)
        return 2
    rfc = str(signer.rfc)  # satcfdi gives an RFC object; the SAT calls want the plain string
    print(f"RFC: {rfc}")
    args.out.mkdir(parents=True, exist_ok=True)
    state_file = args.out / "solicitudes.json"
    pending: dict[str, dict] = json.loads(state_file.read_text()) if state_file.exists() else {}

    if not args.resume:
        years = args.year or [date.today().year]
        sides = [args.only] if args.only else ["emitidos", "recibidos"]
        for y in years:
            start, end = date(y, 1, 1), min(date(y, 12, 31), date.today())
            for side in sides:
                common = {
                    "fecha_inicial": start,
                    "fecha_final": end,
                    "tipo_solicitud": TipoDescargaMasivaTerceros.CFDI,
                    "estado_comprobante": EstadoComprobante.VIGENTE,  # the SAT requires it for XML
                }
                if side == "emitidos":
                    r = sat.recover_comprobante_emitted_request(rfc_emisor=rfc, **common)
                else:
                    r = sat.recover_comprobante_received_request(rfc_receptor=rfc, **common)
                sid = r.get("IdSolicitud")
                print(f"{y} {side}: {r.get('CodEstatus')} {r.get('Mensaje')} → solicitud {sid}")
                if sid:
                    pending[sid] = {"year": y, "side": side, "packages": []}
        state_file.write_text(json.dumps(pending, indent=2))

    while any(not v.get("done") for v in pending.values()):
        for sid, info in pending.items():
            if info.get("done"):
                continue
            r = sat.recover_comprobante_status(sid)
            est = r.get("EstadoSolicitud")
            label = f"{info['year']} {info['side']}"
            if est == EstadoSolicitud.TERMINADA:
                for pid in r.get("IdsPaquetes") or []:
                    target = args.out / f"{info['year']}-{info['side']}-{pid}.zip"
                    if target.exists():
                        continue
                    _, paquete = sat.recover_comprobante_download(id_paquete=pid)
                    target.write_bytes(base64.b64decode(paquete))
                    info["packages"].append(target.name)
                    print(f"  ✓ {target}")
                info["done"] = True
                print(f"{label}: listo ({r.get('NumeroCFDIs', '?')} CFDI)")
            elif int(est or 0) in (1, 2):  # SAT codes: 1 aceptada, 2 en proceso
                print(f"{label}: el SAT sigue preparando el paquete…")
            else:
                info["done"] = True
                why = r.get("Mensaje") or r.get("CodigoEstadoSolicitud")
                print(f"{label}: terminó sin paquetes ({est}: {why})")
            state_file.write_text(json.dumps(pending, indent=2))
        if any(not v.get("done") for v in pending.values()):
            time.sleep(max(args.every, 15))

    zips = sorted(args.out.glob("*.zip"))
    print(f"\nListo: {len(zips)} ZIP en {args.out.resolve()}. Arrástralos a Cecil → Mis finanzas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
