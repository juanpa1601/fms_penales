from __future__ import annotations

from abc import (
    ABC, 
    abstractmethod
)    

from core.protocolo import (
    CodigoRespuesta, 
    MensajeProtocolo, 
    Protocolo
)

class DFABase(ABC):
    """
    Contrato formal de un Autómata Finito Determinista M = (Q, Σ, δ, q₀, F).
    Define la interfaz que toda implementación de DFA debe respetar.
    """

    @property
    @abstractmethod
    def estados(self) -> frozenset[str]:
        """Retorna Q, el conjunto finito de estados del autómata."""
        ...

    @property
    @abstractmethod
    def alfabeto(self) -> frozenset[str]:
        """Retorna Σ, el conjunto de símbolos de entrada válidos."""
        ...

    @property
    @abstractmethod
    def estado_inicial(self) -> str:
        """Retorna q₀, el estado en el que arranca el autómata."""
        ...

    @property
    @abstractmethod
    def estados_finales(self) -> frozenset[str]:
        """Retorna F, el subconjunto de estados de aceptación."""
        ...

    @property
    @abstractmethod
    def estado_actual(self) -> str:
        """Retorna el estado en el que se encuentra el autómata en este momento."""
        ...

    @abstractmethod
    def delta(
        self, 
        simbolo: str
    ) -> MensajeProtocolo:
        """Aplica la función de transición δ al símbolo dado y retorna la respuesta del protocolo."""
        ...

    @abstractmethod
    def en_estado_final(self) -> bool:
        """Retorna True si el estado actual pertenece a F (condición de aceptación/derrota)."""
        ...

    @abstractmethod
    def resetear(self) -> None:
        """Devuelve el autómata a q₀, borrando el historial de tiros."""
        ...

class PorteroDFA(DFABase):
    """
    Implementación concreta del DFA del portero para el shootout de penales.

    Q = {q0, q1, q2, q3, q4}
      q0: inicio (antes del primer tiro)
      q1: 0 goles concedidos
      q2: 1 gol concedido
      q3: 2 goles concedidos
      q4: 3 goles concedidos — derrota del portero (estado absorbente)
    F = {q4}
    δ(q0, x) → q1   para todo x ∈ Σ  (primer tiro inicia el juego)
    δ(qi, x) → qi   si x ∈ P, i ∈ {1,2,3}  (TAPO, estado estable)
    δ(qi, x) → qi+1 si x ∉ P, i ∈ {1,2,3}  (GOL, avanza estado)
    δ(q4, x) → q4   para todo x ∈ Σ  (absorbente)
    Los códigos 404 y 409 no modifican el estado ni el historial de goles.
    """

    _Q0: str = "q0"
    _Q1: str = "q1"
    _Q2: str = "q2"
    _Q3: str = "q3"
    _Q4: str = "q4"

    def __init__(
        self, 
        posiciones_portero: frozenset[str]
    ) -> None:
        """Inicializa el DFA con las 12 posiciones cubiertas por el portero. Lanza ValueError si son inválidas."""
        self.__alfabeto: frozenset[str] = Protocolo.construir_alfabeto()

        normalizadas: frozenset[str] = frozenset(p.strip().upper() for p in posiciones_portero)
        if len(normalizadas) != Protocolo.NUM_POSICIONES_PORTERO:
            raise ValueError(
                f"Se requieren exactamente {Protocolo.NUM_POSICIONES_PORTERO} "
                f"posiciones únicas; se recibieron {len(normalizadas)}."
            )
        if not normalizadas.issubset(self.__alfabeto):
            invalidas = normalizadas - self.__alfabeto
            raise ValueError(f"Posiciones fuera del alfabeto: {invalidas}")

        self.__posiciones_portero: frozenset[str] = normalizadas
        self.__estado_actual: str = self._Q0
        self.__ataques_recibidos: set[str] = set()
        self.__goles_concedidos: int = 0

        self.__mapa_gol: dict[str, str] = {
            self._Q0: self._Q1,
            self._Q1: self._Q2,
            self._Q2: self._Q3,
            self._Q3: self._Q4,
            self._Q4: self._Q4,
        }
        self.__mapa_tapo: dict[str, str] = {
            self._Q0: self._Q1,
            self._Q1: self._Q1,
            self._Q2: self._Q2,
            self._Q3: self._Q3,
            self._Q4: self._Q4,
        }

    # ── Propiedades del contrato DFABase ────────────────────────────────────

    @property
    def estados(self) -> frozenset[str]:
        """Retorna Q = {q0, q1, q2, q3, q4}."""
        return frozenset({self._Q0, self._Q1, self._Q2, self._Q3, self._Q4})

    @property
    def alfabeto(self) -> frozenset[str]:
        """Retorna Σ con las 32 coordenadas válidas A1–D8."""
        return self.__alfabeto

    @property
    def estado_inicial(self) -> str:
        """Retorna q0, el estado antes del primer tiro."""
        return self._Q0

    @property
    def estados_finales(self) -> frozenset[str]:
        """Retorna F = {q4}, el estado de derrota del portero."""
        return frozenset({self._Q4})

    @property
    def estado_actual(self) -> str:
        """Retorna el estado presente del autómata (solo lectura)."""
        return self.__estado_actual

    # ── Propiedades de solo lectura adicionales ──────────────────────────────

    @property
    def goles_concedidos(self) -> int:
        """Retorna el número de goles efectivamente concedidos desde que se inició el DFA."""
        return self.__goles_concedidos

    @property
    def posiciones_portero(self) -> frozenset[str]:
        """Retorna el conjunto inmutable de las 12 posiciones cubiertas por el portero."""
        return self.__posiciones_portero

    # ── Función de transición δ ──────────────────────────────────────────────

    def delta(
        self, 
        simbolo: str
    ) -> MensajeProtocolo:
        """
        Aplica δ al símbolo recibido y actualiza el estado interno.

        Orden de evaluación:
          1. Si el símbolo no pertenece a Σ → 404:INVALIDO (sin cambio de estado).
          2. Si el símbolo ya fue enviado → 409:REPETIDO (sin cambio de estado).
          3. Si está en las posiciones del portero → 200:TAPO (transición por mapa_tapo).
          4. Si no está en las posiciones → 202:GOL (transición por mapa_gol, incrementa goles).
        """
        simbolo = simbolo.strip().upper()

        if simbolo not in self.__alfabeto:
            return MensajeProtocolo(
                CodigoRespuesta.INVALIDO, 
                "INVALIDO"
            )

        if simbolo in self.__ataques_recibidos:
            return MensajeProtocolo(
                CodigoRespuesta.REPETIDO, 
                "REPETIDO"
            )

        self.__ataques_recibidos.add(simbolo)

        if simbolo in self.__posiciones_portero:
            self.__estado_actual = self.__mapa_tapo[self.__estado_actual]
            return MensajeProtocolo(
                CodigoRespuesta.TAPO, 
                "TAPO"
            )
        else:
            self.__estado_actual = self.__mapa_gol[self.__estado_actual]
            self.__goles_concedidos += 1
            return MensajeProtocolo(
                CodigoRespuesta.GOL, 
                "GOL"
            )

    def en_estado_final(self) -> bool:
        """Retorna True si el autómata alcanzó q4 (3 goles vía DFA, derrota del portero)."""
        return self.__estado_actual == self._Q4

    def resetear(self) -> None:
        """Reinicia el autómata a q0 y borra el historial de ataques y el contador de goles."""
        self.__estado_actual = self._Q0
        self.__ataques_recibidos = set()
        self.__goles_concedidos = 0
