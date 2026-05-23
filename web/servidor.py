from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from web.partida import FasePartida, Partida, gestor

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="FSM Penales", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def inicio() -> FileResponse:
    """Página principal del juego."""
    return FileResponse(STATIC_DIR / "index.html")


@app.websocket("/ws")
async def websocket_partida(ws: WebSocket) -> None:
    await ws.accept()
    partida: Partida | None = None
    rol: str = ""

    try:
        while True:
            datos = await ws.receive_json()
            tipo = datos.get("tipo", "")

            if tipo == "crear_sala":
                partida = await gestor.crear()
                rol = "portero"
                await partida.asignar_portero(ws)
                await ws.send_json(
                    {
                        "tipo": "sala_creada",
                        "codigo": partida.codigo,
                        "rol": rol,
                    }
                )
                await ws.send_json(partida.estado_para(rol))

            elif tipo == "unirse":
                codigo = str(datos.get("codigo", "")).strip().upper()
                partida = await gestor.obtener(codigo)
                if partida is None:
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": f"No existe la sala '{codigo}'.",
                        }
                    )
                    continue
                if partida.tiene_pateador():
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "La sala ya tiene un pateador conectado.",
                        }
                    )
                    continue

                rol = "pateador"
                await partida.asignar_pateador(ws)
                await ws.send_json(
                    {
                        "tipo": "unido",
                        "codigo": partida.codigo,
                        "rol": rol,
                    }
                )
                await ws.send_json(partida.estado_para(rol))

                if partida.ws_portero:
                    await partida.ws_portero.send_json(
                        {"tipo": "pateador_conectado", "codigo": partida.codigo}
                    )
                    await partida.ws_portero.send_json(
                        partida.estado_para("portero")
                    )

            elif tipo == "configurar_defensa":
                if partida is None or rol != "portero":
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "Solo el portero puede configurar la defensa.",
                        }
                    )
                    continue

                posiciones = datos.get("posiciones", [])
                if not isinstance(posiciones, list):
                    posiciones = []
                ok, msg = await partida.configurar_defensa(posiciones)
                if not ok:
                    await ws.send_json({"tipo": "error", "mensaje": msg})
                    continue

                await ws.send_json(
                    {
                        "tipo": "defensa_configurada",
                        "codigo": partida.codigo,
                        "fase": partida.fase.value,
                    }
                )
                await partida.notificar_ambos()

                if partida.tiene_pateador() and partida.fase == FasePartida.EN_JUEGO:
                    if partida.ws_pateador:
                        await partida.ws_pateador.send_json(
                            {"tipo": "partida_iniciada", "codigo": partida.codigo}
                        )
                    if partida.ws_portero:
                        await partida.ws_portero.send_json(
                            {"tipo": "partida_iniciada", "codigo": partida.codigo}
                        )

            elif tipo == "disparar":
                if partida is None or rol != "pateador":
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "Solo el pateador puede disparar.",
                        }
                    )
                    continue

                if partida.fase != FasePartida.EN_JUEGO:
                    await ws.send_json(
                        {
                            "tipo": "error",
                            "mensaje": "La partida no está en curso.",
                        }
                    )
                    continue

                coord = str(datos.get("coord", "")).strip().upper()
                mensaje, _ = await partida.procesar_disparo(coord)
                await partida.broadcast_tiro(coord, mensaje)

                if partida.fase == FasePartida.FIN:
                    await partida.broadcast_fin()

            elif tipo == "ping":
                await ws.send_json({"tipo": "pong"})

            else:
                await ws.send_json(
                    {
                        "tipo": "error",
                        "mensaje": f"Tipo de mensaje desconocido: {tipo!r}",
                    }
                )

    except WebSocketDisconnect:
        pass
    finally:
        if partida is not None:
            codigo = partida.codigo
            if rol == "portero":
                partida.ws_portero = None
            elif rol == "pateador":
                partida.ws_pateador = None
            if partida.ws_portero is None and partida.ws_pateador is None:
                await gestor.eliminar(codigo)
