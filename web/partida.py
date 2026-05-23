from __future__ import annotations

import asyncio
import random
import string
from enum import Enum
from typing import Any

from fastapi import WebSocket

from core.automata import PorteroDFA
from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo
from core.tablero import Tablero


class FasePartida(str, Enum):
    """Fases del ciclo de vida de una sala."""

    ESPERANDO_PATEADOR = "esperando_pateador"
    CONFIGURANDO = "configurando"
    EN_JUEGO = "en_juego"
    FIN = "fin"


class GestorSalas:
    """Registro global de partidas activas indexadas por código de sala."""

    def __init__(self) -> None:
        self._salas: dict[str, Partida] = {}
        self._lock = asyncio.Lock()

    async def crear(self) -> Partida:
        async with self._lock:
            for _ in range(50):
                codigo = _generar_codigo()
                if codigo not in self._salas:
                    partida = Partida(codigo=codigo)
                    self._salas[codigo] = partida
                    return partida
            raise RuntimeError("No se pudo generar un código de sala único.")

    async def obtener(self, codigo: str) -> Partida | None:
        async with self._lock:
            return self._salas.get(codigo.upper())

    async def eliminar(self, codigo: str) -> None:
        async with self._lock:
            self._salas.pop(codigo.upper(), None)


def _generar_codigo(longitud: int = 6) -> str:
    alfabeto = string.ascii_uppercase + string.digits
    return "".join(random.choices(alfabeto, k=longitud))


class Partida:
    """
    Estado de una partida web: dos WebSockets (portero y pateador),
    DFA del portero y tablero compartido. Toda la lógica de tiros pasa por delta().
    """

    def __init__(self, codigo: str) -> None:
        self.codigo = codigo
        self.fase = FasePartida.CONFIGURANDO
        self._lock = asyncio.Lock()
        self.ws_portero: WebSocket | None = None
        self.ws_pateador: WebSocket | None = None
        self._dfa: PorteroDFA | None = None
        self._tablero = Tablero(mostrar_portero=True)
        self._posiciones_portero: frozenset[str] | None = None
        self.goles = 0
        self.tapadas = 0
        self.tiros = 0
        self.ganador: str | None = None  # "pateador" | "portero"

    # ── Conexiones ───────────────────────────────────────────────────────────

    async def asignar_portero(self, ws: WebSocket) -> None:
        async with self._lock:
            self.ws_portero = ws

    async def asignar_pateador(self, ws: WebSocket) -> None:
        async with self._lock:
            self.ws_pateador = ws
            if self._dfa is not None:
                self.fase = FasePartida.EN_JUEGO
            elif self._posiciones_portero is not None:
                self.fase = FasePartida.ESPERANDO_PATEADOR

    def tiene_pateador(self) -> bool:
        return self.ws_pateador is not None

    # ── Configuración del portero ────────────────────────────────────────────

    async def configurar_defensa(self, posiciones: list[str]) -> tuple[bool, str]:
        async with self._lock:
            if not Protocolo.validar_posiciones_portero(posiciones):
                return (
                    False,
                    f"Se requieren {Protocolo.NUM_POSICIONES_PORTERO} "
                    "posiciones únicas (A-D, 1-8).",
                )
            pos = frozenset(p.strip().upper() for p in posiciones)
            self._posiciones_portero = pos
            self._dfa = PorteroDFA(posiciones_portero=pos)
            self._tablero = Tablero(mostrar_portero=True)
            self._tablero.marcar_portero(pos)
            self.goles = self.tapadas = self.tiros = 0
            self.ganador = None

            if self.ws_pateador is not None:
                self.fase = FasePartida.EN_JUEGO
            else:
                self.fase = FasePartida.ESPERANDO_PATEADOR
            return True, ""

    # ── Tiros (misma lógica que ServidorTCP + PorteroDFA) ─────────────────────

    async def procesar_disparo(self, coord: str) -> tuple[MensajeProtocolo, bool]:
        """Aplica delta() y actualiza tablero/contadores. Retorna (mensaje, tiro_valido)."""
        async with self._lock:
            if self.fase != FasePartida.EN_JUEGO or self._dfa is None:
                return (
                    MensajeProtocolo(CodigoRespuesta.INVALIDO, "INVALIDO"),
                    False,
                )

            mensaje = self._dfa.delta(coord)
            simbolo = coord.strip().upper()

            if mensaje.codigo == CodigoRespuesta.GOL:
                self.goles += 1
                self._tablero.marcar_gol(simbolo)
            elif mensaje.codigo == CodigoRespuesta.TAPO:
                self.tapadas += 1
                self._tablero.marcar_tapo(simbolo)

            tiro_valido = mensaje.codigo in (
                CodigoRespuesta.GOL,
                CodigoRespuesta.TAPO,
            )
            if tiro_valido:
                self.tiros += 1

            if tiro_valido and (
                self._dfa.en_estado_final()
                or self.goles >= Protocolo.GOLES_PARA_GANAR
            ):
                self.fase = FasePartida.FIN
                self.ganador = (
                    "pateador"
                    if self.goles >= Protocolo.GOLES_PARA_GANAR
                    else "portero"
                )
            elif tiro_valido and self.tiros >= Protocolo.NUM_TIROS:
                self.fase = FasePartida.FIN
                self.ganador = (
                    "pateador"
                    if self.goles >= Protocolo.GOLES_PARA_GANAR
                    else "portero"
                )

            return mensaje, tiro_valido

    # ── Mensajes de estado ───────────────────────────────────────────────────

    def estado_para(self, rol: str) -> dict[str, Any]:
        mostrar_portero = rol == "portero"
        estado_dfa = self._dfa.estado_actual if self._dfa else "q0"
        return {
            "tipo": "estado",
            "codigo": self.codigo,
            "fase": self.fase.value,
            "rol": rol,
            "goles": self.goles,
            "tapadas": self.tapadas,
            "tiros": self.tiros,
            "max_tiros": Protocolo.NUM_TIROS,
            "goles_para_ganar": Protocolo.GOLES_PARA_GANAR,
            "estado_dfa": estado_dfa if mostrar_portero else "",
            "celdas": self._tablero.estado_celdas(mostrar_portero=mostrar_portero),
            "posiciones_portero": (
                sorted(self._posiciones_portero)
                if mostrar_portero and self._posiciones_portero
                else []
            ),
            "ganador": self.ganador,
        }

    def evento_tiro(
        self,
        coord: str,
        mensaje: MensajeProtocolo,
        *,
        rol: str,
    ) -> dict[str, Any]:
        base = self.estado_para(rol)
        base["tipo"] = "tiro"
        base["coord"] = coord.strip().upper()
        base["codigo_respuesta"] = int(mensaje.codigo)
        base["etiqueta"] = mensaje.etiqueta
        return base

    def evento_fin(self, *, rol: str) -> dict[str, Any]:
        base = self.estado_para(rol)
        base["tipo"] = "fin"
        return base

    async def notificar_ambos(self, payload_portero: dict[str, Any] | None = None) -> None:
        """Envía estado actualizado a portero y pateador (payloads distintos si hace falta)."""
        if self.ws_portero:
            data = payload_portero or self.estado_para("portero")
            await self.ws_portero.send_json(data)
        if self.ws_pateador:
            await self.ws_pateador.send_json(self.estado_para("pateador"))

    async def broadcast_tiro(self, coord: str, mensaje: MensajeProtocolo) -> None:
        if self.ws_portero:
            await self.ws_portero.send_json(
                self.evento_tiro(coord, mensaje, rol="portero")
            )
        if self.ws_pateador:
            await self.ws_pateador.send_json(
                self.evento_tiro(coord, mensaje, rol="pateador")
            )

    async def broadcast_fin(self) -> None:
        if self.ws_portero:
            await self.ws_portero.send_json(self.evento_fin(rol="portero"))
        if self.ws_pateador:
            await self.ws_pateador.send_json(self.evento_fin(rol="pateador"))


gestor = GestorSalas()
