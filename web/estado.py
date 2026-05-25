from __future__ import annotations

from typing import Any

from core.automata import PorteroDFA
from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo
from core.tablero import Tablero


class EstadoJuego:
    """Contadores y tablero compartidos por las sesiones TCP web."""

    def __init__(self, *, mostrar_portero: bool, dfa: PorteroDFA | None = None) -> None:
        self.dfa = dfa
        self.tablero = Tablero(mostrar_portero=mostrar_portero)
        self.goles = 0
        self.tapadas = 0
        self.tiros = 0
        self.fase = "configurando"
        self.ganador: str | None = None

    def configurar_defensa(self, posiciones: frozenset[str]) -> None:
        self.dfa = PorteroDFA(posiciones_portero=posiciones)
        self.tablero = Tablero(mostrar_portero=True)
        self.tablero.marcar_portero(posiciones)
        self.goles = self.tapadas = self.tiros = 0
        self.ganador = None
        self.fase = "esperando_pateador"

    def registrar_respuesta(self, simbolo: str, mensaje: MensajeProtocolo) -> bool:
        """Actualiza tablero/contadores tras un tiro. Retorna si el tiro fue válido."""
        tiro_valido = mensaje.codigo in (
            CodigoRespuesta.GOL,
            CodigoRespuesta.TAPO,
        )
        if mensaje.codigo == CodigoRespuesta.GOL:
            self.goles += 1
            self.tablero.marcar_gol(simbolo)
        elif mensaje.codigo == CodigoRespuesta.TAPO:
            self.tapadas += 1
            self.tablero.marcar_tapo(simbolo)

        if tiro_valido:
            self.tiros += 1
            self._evaluar_fin()

        return tiro_valido

    def _evaluar_fin(self) -> None:
        if self.dfa is not None:
            if self.dfa.en_estado_final() or self.goles >= Protocolo.GOLES_PARA_GANAR:
                self.fase = "fin"
                self.ganador = (
                    "pateador"
                    if self.goles >= Protocolo.GOLES_PARA_GANAR
                    else "portero"
                )
                return
        elif self.goles >= Protocolo.GOLES_PARA_GANAR:
            self.fase = "fin"
            self.ganador = "pateador"
            return

        if self.tiros >= Protocolo.NUM_TIROS:
            self.fase = "fin"
            self.ganador = (
                "pateador"
                if self.goles >= Protocolo.GOLES_PARA_GANAR
                else "portero"
            )

    def snapshot(
        self,
        rol: str,
        *,
        tipo: str = "estado",
        coord: str = "",
        mensaje: MensajeProtocolo | None = None,
        host: str = "",
        puerto: int = 0,
    ) -> dict[str, Any]:
        mostrar_portero = rol == "portero"
        data: dict[str, Any] = {
            "tipo": tipo,
            "rol": rol,
            "fase": self.fase,
            "goles": self.goles,
            "tapadas": self.tapadas,
            "tiros": self.tiros,
            "max_tiros": Protocolo.NUM_TIROS,
            "goles_para_ganar": Protocolo.GOLES_PARA_GANAR,
            "estado_dfa": self.dfa.estado_actual if self.dfa and mostrar_portero else "",
            "celdas": self.tablero.estado_celdas(mostrar_portero=mostrar_portero),
            "ganador": self.ganador,
            "host": host,
            "puerto": puerto,
            "protocolo": "tcp",
        }
        if tipo in ("tiro", "fin") and coord:
            data["coord"] = coord.strip().upper()
        if mensaje is not None:
            data["codigo_respuesta"] = int(mensaje.codigo)
            data["etiqueta"] = mensaje.etiqueta
        return data
