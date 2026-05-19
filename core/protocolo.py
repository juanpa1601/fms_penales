from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

class CodigoRespuesta(IntEnum):
    """Códigos numéricos del protocolo TCP que el servidor envía al cliente tras cada tiro."""

    TAPO = 200
    GOL = 202
    INVALIDO = 404
    REPETIDO = 409

@dataclass(frozen=True)
class MensajeProtocolo:
    """Representa un mensaje del protocolo (código + etiqueta) de forma inmutable."""

    codigo: CodigoRespuesta
    etiqueta: str

    def serializar(self) -> str:
        """Convierte el mensaje al formato de texto '202:GOL\\n' para enviarlo por socket."""
        return f"{self.codigo}:{self.etiqueta}\n"

    @staticmethod
    def deserializar(raw: str) -> MensajeProtocolo:
        """Parsea una cadena '202:GOL\\n' y retorna un MensajeProtocolo. Lanza ValueError si el formato es inválido."""
        partes: list[str] = raw.strip().split(":", 1)
        if len(partes) != 2:
            raise ValueError(f"Formato de mensaje inválido: {raw!r}")
        codigo: CodigoRespuesta = CodigoRespuesta(int(partes[0]))
        return MensajeProtocolo(
            codigo=codigo, 
            etiqueta=partes[1]
        )


class Protocolo:
    """Constantes del juego y validadores estáticos del alfabeto y las posiciones del portero."""

    FILAS: tuple[str, ...] = ("A", "B", "C", "D")
    COLUMNAS: tuple[str, ...] = ("1", "2", "3", "4", "5", "6", "7", "8")
    NUM_POSICIONES_PORTERO: int = 12
    NUM_TIROS: int = 5
    GOLES_PARA_GANAR: int = 3
    HOST_DEFAULT: str = "localhost"
    HOST_SERVIDOR: str = "0.0.0.0"
    PUERTO_DEFAULT: int = 5000
    BUFFER_SIZE: int = 1024

    @staticmethod
    def construir_alfabeto() -> frozenset[str]:
        """Genera el alfabeto Σ con las 32 coordenadas válidas A1–D8."""
        return frozenset(
            f"{fila}{col}"
            for fila in Protocolo.FILAS
            for col in Protocolo.COLUMNAS
        )

    @staticmethod
    def validar_simbolo(simbolo: str) -> bool:
        """Retorna True si el símbolo pertenece al alfabeto Σ (filas A-D, columnas 1-8)."""
        return simbolo.strip().upper() in Protocolo.construir_alfabeto()

    @staticmethod
    def validar_posiciones_portero(posiciones: list[str]) -> bool:
        """Retorna True si la lista contiene exactamente 12 posiciones únicas y válidas dentro del alfabeto."""
        alfabeto: frozenset[str] = Protocolo.construir_alfabeto()
        normalizadas: list[str] = [p.strip().upper() for p in posiciones]
        return (
            len(normalizadas) == Protocolo.NUM_POSICIONES_PORTERO
            and len(set(normalizadas)) == Protocolo.NUM_POSICIONES_PORTERO
            and all(p in alfabeto for p in normalizadas)
        )
