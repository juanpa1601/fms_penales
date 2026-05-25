"""
Punto de entrada del modo web.

Uso:
    python web_main.py
    python web_main.py --puerto 8080

Abre http://127.0.0.1:<puerto> en el navegador.
Portero: «Crear partida» — Pateador: unirse con el código de sala.
"""

from __future__ import annotations

import argparse
import os
import socket
import sys

import uvicorn

from web.servidor import app

PUERTO_DEFAULT = 8080


def _puerto_libre(host: str, puerto: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, puerto))
            return True
        except OSError:
            return False


def main() -> None:
    parser = argparse.ArgumentParser(description="FSM Penales — servidor web")
    parser.add_argument(
        "--puerto",
        "-p",
        type=int,
        default=int(os.environ.get("PUERTO", PUERTO_DEFAULT)),
        help=f"Puerto HTTP (por defecto {PUERTO_DEFAULT})",
    )
    args = parser.parse_args()
    host = "0.0.0.0"

    if not _puerto_libre(host, args.puerto):
        print(
            f"Error: el puerto {args.puerto} ya está en uso.\n"
            f"  • Cierra la otra instancia de web_main.py, o\n"
            f"  • Usa otro puerto: python web_main.py --puerto 8080\n"
            f"  • En Windows, ver qué proceso lo usa:\n"
            f"      Get-NetTCPConnection -LocalPort {args.puerto} | Select OwningProcess",
            file=sys.stderr,
        )
        sys.exit(1)

    puerto = args.puerto
    print()
    print("  Abre en el navegador (no uses 0.0.0.0):")
    print(f"    http://127.0.0.1:{puerto}")
    print(f"    http://localhost:{puerto}")
    print()
    uvicorn.run(app, host=host, port=puerto, log_level="info")


if __name__ == "__main__":
    main()
