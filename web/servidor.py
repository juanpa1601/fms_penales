from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from core.protocolo import Protocolo
from web.tcp_sesion import SesionPateadorTCP, SesionPorteroTCP, obtener_ips_locales

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="FSM Penales", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def inicio() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/info-red")
async def info_red() -> dict:
    """Datos de red para la presentación (mismo criterio que README / CLI)."""
    return {
        "puerto_default": Protocolo.PUERTO_DEFAULT,
        "host_servidor": Protocolo.HOST_SERVIDOR,
        "host_cliente_default": Protocolo.HOST_DEFAULT,
        "ips_locales": obtener_ips_locales(),
        "protocolo_tiro": "COORD\\n (ej: B7\\n)",
        "protocolo_respuesta": "CODIGO:ETIQUETA\\n (ej: 202:GOL\\n)",
    }


@app.websocket("/ws")
async def websocket_juego(ws: WebSocket) -> None:
    """
    WebSocket solo para la UI del navegador.
    El juego entre equipos usa TCP (puerto 5000 por defecto), igual que fsm_* / tui_*.
    """
    await ws.accept()
    import asyncio

    event_loop = asyncio.get_event_loop()
    sesion_portero: SesionPorteroTCP | None = None
    sesion_pateador: SesionPateadorTCP | None = None
    rol: str = ""

    try:
        while True:
            datos = await ws.receive_json()
            tipo = datos.get("tipo", "")

            if tipo == "iniciar_portero":
                rol = "portero"
                posiciones = datos.get("posiciones", [])
                if not isinstance(posiciones, list):
                    posiciones = []
                puerto_str = str(datos.get("puerto", Protocolo.PUERTO_DEFAULT))
                puerto = (
                    int(puerto_str)
                    if puerto_str.isdigit()
                    else Protocolo.PUERTO_DEFAULT
                )

                sesion_portero = SesionPorteroTCP(ws, event_loop)
                ok, msg = sesion_portero.iniciar_servidor(posiciones, puerto)
                if not ok:
                    await ws.send_json({"tipo": "error", "mensaje": msg})
                    sesion_portero = None
                    rol = ""
                else:
                    await ws.send_json(
                        {
                            "tipo": "rol_asignado",
                            "rol": "portero",
                            "puerto": puerto,
                            "ips": obtener_ips_locales(),
                        }
                    )

            elif tipo == "conectar_portero":
                rol = "pateador"
                host = str(datos.get("host", "")).strip() or Protocolo.HOST_DEFAULT
                puerto_str = str(datos.get("puerto", Protocolo.PUERTO_DEFAULT))
                puerto = (
                    int(puerto_str)
                    if puerto_str.isdigit()
                    else Protocolo.PUERTO_DEFAULT
                )

                sesion_pateador = SesionPateadorTCP(ws, event_loop)
                await ws.send_json(
                    {
                        "tipo": "rol_asignado",
                        "rol": "pateador",
                        "host": host,
                        "puerto": puerto,
                    }
                )
                sesion_pateador.conectar(host, puerto)

            elif tipo == "disparar":
                if rol != "pateador" or sesion_pateador is None:
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "Solo el pateador puede disparar.",
                        }
                    )
                    continue
                coord = str(datos.get("coord", "")).strip().upper()
                if not Protocolo.validar_simbolo(coord):
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "Coordenada fuera de rango (A1–D8).",
                        }
                    )
                    continue
                sesion_pateador.disparar(coord)

            elif tipo == "ping":
                await ws.send_json({"tipo": "pong"})

            else:
                await ws.send_json(
                    {
                        "tipo": "error",
                        "mensaje": f"Mensaje desconocido: {tipo!r}",
                    }
                )

    except WebSocketDisconnect:
        pass
    finally:
        if sesion_portero:
            sesion_portero.cerrar()
        if sesion_pateador:
            sesion_pateador.cerrar()
