from __future__ import annotations

from core.protocolo import (
    CodigoRespuesta,
    MensajeProtocolo, 
    Protocolo
)
from core.red import (
    ClienteTCP, 
    ConexionBase, 
    JugadorBase
)
from core.tablero import Tablero

class Pateador(JugadorBase):
    """
    Jugador cliente que ataca la portería enviando coordenadas al servidor.
    Implementa el pilar de polimorfismo: procesar_tiro() ataca (pide coord → envía → recibe),
    comportamiento opuesto al de Portero aunque compartan la misma firma.
    """

    def __init__(
        self, 
        conexion: ClienteTCP, 
        tablero: Tablero
    ) -> None:
        """
        Inyecta la conexión TCP del cliente y el tablero.
        JugadorBase recibe ConexionBase (DIP); Pateador guarda también la referencia
        tipada como ClienteTCP para acceder a enviar_simbolo/recibir_respuesta.
        """
        super().__init__(conexion, tablero)
        self.__conexion_cliente: ClienteTCP = conexion

    def preparar(self) -> None:
        """Solicita host y puerto al usuario, establece la conexión con el servidor y muestra el tablero inicial."""
        print("\n=== CLIENTE PATEADOR — FSM Penales ===")
        host: str = input(
            f"Host del servidor (Enter = {Protocolo.HOST_DEFAULT}): "
        ).strip() or Protocolo.HOST_DEFAULT
        puerto_str: str = input(
            f"Puerto del servidor (Enter = {Protocolo.PUERTO_DEFAULT}): "
        ).strip()
        puerto: int = int(puerto_str) if puerto_str.isdigit() else Protocolo.PUERTO_DEFAULT

        print(f"Conectando a {host}:{puerto}...")
        self.__conexion_cliente.iniciar(host, puerto)
        print("Conexión establecida. ¡Comienza el shootout!\n")
        self._tablero.imprimir(self._goles, self._tapadas, self._tiros)

    def procesar_tiro(self) -> tuple[bool, bool]:
        """
        Pide una coordenada al usuario, la envía al servidor, procesa la respuesta
        y actualiza el tablero. Retorna (continuar_juego, tiro_fue_valido).
        Un 404 o 409 no consume el contador de tiros y permite al jugador reintentar.
        """
        simbolo: str = self.__pedir_coordenada()
        self.__conexion_cliente.enviar_simbolo(simbolo)
        mensaje: MensajeProtocolo = self.__conexion_cliente.recibir_respuesta()

        if mensaje.codigo == CodigoRespuesta.GOL:
            self._goles += 1
            self._tablero.marcar_gol(simbolo)
            print("  GOL!")
        elif mensaje.codigo == CodigoRespuesta.TAPO:
            self._tapadas += 1
            self._tablero.marcar_tapo(simbolo)
            print("  TAPO — el portero la atajó.")
        elif mensaje.codigo == CodigoRespuesta.INVALIDO:
            print("  404: Coordenada inválida — no cuenta como tiro.")
        elif mensaje.codigo == CodigoRespuesta.REPETIDO:
            print("  409: Coordenada repetida — no cuenta como tiro.")

        tiro_valido: bool = mensaje.codigo in (CodigoRespuesta.GOL, CodigoRespuesta.TAPO)

        if tiro_valido and self._goles >= Protocolo.GOLES_PARA_GANAR:
            return False, True

        return True, tiro_valido

    def __pedir_coordenada(self) -> str:
        """Solicita una coordenada en un bucle hasta obtener un símbolo que pertenezca al alfabeto Σ."""
        tiro_num: int = self._tiros + 1
        while True:
            coord: str = input(
                f"Tiro {tiro_num}/{Protocolo.NUM_TIROS} — Coordenada (ej: B7): "
            ).strip().upper()
            if Protocolo.validar_simbolo(coord):
                return coord
            print("  Coordenada fuera de rango. Use filas A-D y columnas 1-8.")

    def mostrar_resultado_final(self) -> None:
        """Imprime el resultado del shootout desde la perspectiva del pateador."""
        print("\n" + "=" * 40)
        print("FIN DEL SHOOTOUT — Pateador")
        if self._goles >= Protocolo.GOLES_PARA_GANAR:
            print(f"VICTORIA: {self._goles} goles en {self._tiros} tiros.")
        else:
            print(f"DERROTA: solo {self._goles} goles en {self._tiros} tiros.")
        print("=" * 40)


def main() -> None:
    """Punto de entrada del cliente: construye el grafo de objetos e inicia el juego del pateador."""
    tablero: Tablero = Tablero(mostrar_portero=False)
    conexion: ClienteTCP = ClienteTCP()
    pateador: Pateador = Pateador(
        conexion=conexion, 
        tablero=tablero
    )
    pateador.ejecutar_juego()


if __name__ == "__main__":
    main()
