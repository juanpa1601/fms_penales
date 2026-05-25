from __future__ import annotations

import asyncio
import socket
import threading
from typing import Any

from fastapi import WebSocket

from core.automata import PorteroDFA
from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo
from core.red import ClienteTCP, ServidorTCP
from web.estado import EstadoJuego


def obtener_ips_locales() -> list[str]:
    """IPs útiles para que el pateador en la LAN se conecte al portero."""
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ips.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        ips.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    vistos: set[str] = set()
    resultado: list[str] = []
    for ip in ips:
        if ip.startswith("127.") or ip in vistos:
            continue
        vistos.add(ip)
        resultado.append(ip)
    return resultado or ["127.0.0.1"]


class SesionPorteroTCP:
    """
    Portero con UI web: escucha TCP en 0.0.0.0:puerto (protocolo estándar del proyecto).
    Compatible con fsm_client, tui_client u otro web de otro equipo.
    """

    def __init__(self, ws: WebSocket, loop: asyncio.AbstractEventLoop) -> None:
        self._ws = ws
        self._loop = loop
        self._estado = EstadoJuego(mostrar_portero=True)
        self._host_bind = Protocolo.HOST_SERVIDOR
        self._puerto = Protocolo.PUERTO_DEFAULT
        self._hilo: threading.Thread | None = None
        self._activo = True

    def iniciar_servidor(self, posiciones: list[str], puerto: int) -> tuple[bool, str]:
        if not Protocolo.validar_posiciones_portero(posiciones):
            return (
                False,
                f"Se requieren {Protocolo.NUM_POSICIONES_PORTERO} posiciones únicas (A-D, 1-8).",
            )
        if self._hilo is not None and self._hilo.is_alive():
            return False, "El servidor TCP ya está en ejecución."

        pos = frozenset(p.strip().upper() for p in posiciones)
        self._puerto = puerto
        self._estado.configurar_defensa(pos)

        self._hilo = threading.Thread(
            target=self._bucle_servidor,
            args=(pos, puerto),
            daemon=True,
        )
        self._hilo.start()
        return True, ""

    def _bucle_servidor(self, posiciones: frozenset[str], puerto: int) -> None:
        conexion: ServidorTCP | None = None
        try:
            dfa = PorteroDFA(posiciones_portero=posiciones)
            self._estado.dfa = dfa
            conexion = ServidorTCP()
            self._enviar(
                {
                    "tipo": "tcp_escuchando",
                    "fase": "esperando_pateador",
                    "puerto": puerto,
                    "ips": obtener_ips_locales(),
                    **self._estado.snapshot("portero", host=self._host_bind, puerto=puerto),
                }
            )
            conexion.iniciar(self._host_bind, puerto)
            self._estado.fase = "en_juego"
            self._enviar(
                {
                    "tipo": "tcp_conectado",
                    "mensaje": "Pateador conectado por TCP.",
                    **self._estado.snapshot("portero", host=self._host_bind, puerto=puerto),
                }
            )

            while self._activo and self._estado.fase != "fin":
                simbolo = conexion.recibir_simbolo()
                mensaje = dfa.delta(simbolo)
                self._estado.registrar_respuesta(simbolo, mensaje)
                conexion.enviar_respuesta(mensaje)

                payload = self._estado.snapshot(
                    "portero",
                    tipo="tiro",
                    coord=simbolo,
                    mensaje=mensaje,
                    host=self._host_bind,
                    puerto=puerto,
                )
                self._enviar(payload)

                if self._estado.fase == "fin":
                    self._enviar(
                        self._estado.snapshot(
                            "portero",
                            tipo="fin",
                            host=self._host_bind,
                            puerto=puerto,
                        )
                    )
                    break

        except Exception as exc:
            self._enviar({"tipo": "error", "mensaje": str(exc)})
        finally:
            if conexion:
                conexion.cerrar()
            self._activo = False

    def cerrar(self) -> None:
        self._activo = False

    def _enviar(self, data: dict[str, Any]) -> None:
        asyncio.run_coroutine_threadsafe(self._ws.send_json(data), self._loop)


class SesionPateadorTCP:
    """
    Pateador con UI web: el backend abre ClienteTCP hacia el host:puerto del portero
  (mismo protocolo que fsm_client / otro equipo).
    """

    def __init__(self, ws: WebSocket, loop: asyncio.AbstractEventLoop) -> None:
        self._ws = ws
        self._loop = loop
        self._estado = EstadoJuego(mostrar_portero=False)
        self._conexion: ClienteTCP | None = None
        self._lock = threading.Lock()
        self._host = ""
        self._puerto = Protocolo.PUERTO_DEFAULT

    def conectar(self, host: str, puerto: int) -> None:
        self._host = host.strip() or Protocolo.HOST_DEFAULT
        self._puerto = puerto

        def run() -> None:
            try:
                conexion = ClienteTCP()
                conexion.iniciar(self._host, self._puerto)
                self._conexion = conexion
                self._estado.fase = "en_juego"
                self._enviar(
                    {
                        "tipo": "tcp_conectado",
                        "mensaje": f"Conectado a {self._host}:{self._puerto} por TCP.",
                        **self._estado.snapshot(
                            "pateador",
                            host=self._host,
                            puerto=self._puerto,
                        ),
                    }
                )
            except Exception as exc:
                self._enviar(
                    {
                        "tipo": "error",
                        "mensaje": f"No se pudo conectar a {self._host}:{self._puerto} — {exc}",
                    }
                )

        threading.Thread(target=run, daemon=True).start()

    def disparar(self, coord: str) -> None:
        if self._conexion is None:
            self._enviar(
                {"tipo": "error", "mensaje": "Aún no hay conexión TCP con el portero."}
            )
            return

        def run() -> None:
            with self._lock:
                try:
                    if self._estado.fase == "fin":
                        return
                    self._conexion.enviar_simbolo(coord)
                    mensaje = self._conexion.recibir_respuesta()
                    simbolo = coord.strip().upper()
                    tiro_valido = self._estado.registrar_respuesta(simbolo, mensaje)

                    payload = self._estado.snapshot(
                        "pateador",
                        tipo="tiro",
                        coord=simbolo,
                        mensaje=mensaje,
                        host=self._host,
                        puerto=self._puerto,
                    )
                    self._enviar(payload)

                    if self._estado.fase == "fin":
                        self._enviar(
                            self._estado.snapshot(
                                "pateador",
                                tipo="fin",
                                host=self._host,
                                puerto=self._puerto,
                            )
                        )
                    elif not tiro_valido:
                        pass
                except Exception as exc:
                    self._enviar({"tipo": "error", "mensaje": str(exc)})

        threading.Thread(target=run, daemon=True).start()

    def cerrar(self) -> None:
        if self._conexion:
            self._conexion.cerrar()
            self._conexion = None

    def _enviar(self, data: dict[str, Any]) -> None:
        asyncio.run_coroutine_threadsafe(self._ws.send_json(data), self._loop)
