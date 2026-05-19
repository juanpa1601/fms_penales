from __future__ import annotations

from core.automata import (
    DFABase, 
    PorteroDFA
)
from core.protocolo import (
    CodigoRespuesta,
    MensajeProtocolo, 
    Protocolo
)
from core.red import (
    ConexionBase, 
    JugadorBase, 
    ServidorTCP
)
from core.tablero import Tablero


class Portero(JugadorBase):
    """
    Jugador servidor que defiende la portería aplicando el DFA en cada tiro recibido.
    Implementa el pilar de polimorfismo: procesar_tiro() defiende (recibe → aplica δ → responde),
    comportamiento opuesto al de Pateador aunque compartan la misma firma.
    """

    def __init__(
        self,
        dfa: DFABase,
        conexion: ServidorTCP,
        tablero: Tablero
    ) -> None:
        """
        Inyecta el DFA, la conexión TCP del servidor y el tablero.
        JugadorBase recibe ConexionBase (DIP); Portero guarda también la referencia
        tipada como ServidorTCP para acceder a recibir_simbolo/enviar_respuesta.
        """
        super().__init__(conexion, tablero)
        self.__dfa: DFABase = dfa
        self.__conexion_servidor: ServidorTCP = conexion

    def preparar(self) -> None:
        """Muestra el tablero inicial con las posiciones del portero y bloquea hasta que el pateador se conecte."""
        print("\n=== SERVIDOR PORTERO — FSM Penales ===")
        print(f"Escuchando en {Protocolo.HOST_DEFAULT}:{Protocolo.PUERTO_DEFAULT}\n")
        self._tablero.imprimir(self._goles, self._tapadas, self._tiros)
        self.__conexion_servidor.iniciar(Protocolo.HOST_SERVIDOR, Protocolo.PUERTO_DEFAULT)
        print("\nJuego iniciado. Esperando tiros...\n")

    def estado_dfa_display(self) -> str:
        """Retorna el estado actual del DFA para mostrarlo en el tablero del servidor."""
        return self.__dfa.estado_actual

    def procesar_tiro(self) -> tuple[bool, bool]:
        """
        Recibe un símbolo del cliente, aplica la función de transición δ del DFA,
        actualiza el tablero, envía la respuesta al cliente y determina si el juego continúa.
        Retorna (continuar_juego, tiro_fue_valido).
        """
        simbolo: str = self.__conexion_servidor.recibir_simbolo()
        print(f"  Tiro recibido: {simbolo!r}")

        mensaje: MensajeProtocolo = self.__dfa.delta(simbolo)

        if mensaje.codigo == CodigoRespuesta.GOL:
            self._goles += 1
            self._tablero.marcar_gol(simbolo)
        elif mensaje.codigo == CodigoRespuesta.TAPO:
            self._tapadas += 1
            self._tablero.marcar_tapo(simbolo)

        self.__conexion_servidor.enviar_respuesta(mensaje)
        print(f"  Respuesta: {mensaje.serializar().strip()}  |  Estado DFA: {self.__dfa.estado_actual}")

        tiro_valido: bool = mensaje.codigo in (CodigoRespuesta.GOL, CodigoRespuesta.TAPO)
        # δ(q0,x)→q1 para todo x, por eso también verificamos el contador real de goles.
        derrota: bool = self.__dfa.en_estado_final() or self._goles >= Protocolo.GOLES_PARA_GANAR
        return not derrota, tiro_valido

    def mostrar_resultado_final(self) -> None:
        """Imprime el estado DFA final y el resultado del juego desde la perspectiva del portero."""
        print("\n" + "=" * 40)
        print("FIN DEL JUEGO — Portero")
        print(f"Estado DFA final: {self.__dfa.estado_actual}")
        if self._goles >= Protocolo.GOLES_PARA_GANAR:
            print(f"DERROTA: {self._goles} goles concedidos en {self._tiros} tiros.")
        else:
            print(f"VICTORIA: solo {self._goles} goles concedidos en {self._tiros} tiros.")
        print("=" * 40)


def _solicitar_posiciones() -> frozenset[str]:
    """Solicita al usuario las 12 posiciones del portero en un bucle hasta obtener una entrada válida."""
    n: int = Protocolo.NUM_POSICIONES_PORTERO
    while True:
        entrada = input(
            f"Ingrese {n} posiciones del portero separadas por espacio\n"
            f"  (ej: A1 A2 A3 A4 B1 B2 B3 B4 C1 C2 C3 C4): "
        ).strip().upper()
        posiciones: list[str] = entrada.split()
        if Protocolo.validar_posiciones_portero(posiciones):
            return frozenset(posiciones)
        print(
            f"  Error: se necesitan exactamente {n} posiciones únicas y válidas "
            f"(filas A-D, columnas 1-8). Inténtelo de nuevo.\n"
        )


def main() -> None:
    """Punto de entrada del servidor: construye el grafo de objetos e inicia el juego del portero."""
    posiciones: frozenset[str] = _solicitar_posiciones()
    dfa: PorteroDFA = PorteroDFA(posiciones_portero=posiciones)
    tablero: Tablero = Tablero(mostrar_portero=True)
    tablero.marcar_portero(posiciones)
    conexion: ServidorTCP = ServidorTCP()
    portero: Portero = Portero(
        dfa=dfa, 
        conexion=conexion, 
        tablero=tablero
    )
    portero.ejecutar_juego()


if __name__ == "__main__":
    main()
