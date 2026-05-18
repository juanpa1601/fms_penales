from __future__ import annotations

import socket
from abc import (
    ABC, 
    abstractmethod
)

from core.protocolo import (
    MensajeProtocolo, 
    Protocolo
)
from core.tablero import Tablero

# ── Abstracción de conexión TCP (ISP: solo los métodos compartidos) ──────────

class ConexionBase(ABC):
    """
    Abstracción de un extremo de comunicación TCP.
    Define únicamente los métodos comunes a servidor y cliente (principio ISP).
    Los métodos de lectura/escritura específicos de cada rol están en las subclases concretas.
    """

    @abstractmethod
    def iniciar(
        self, 
        host: str, 
        puerto: int
    ) -> None:
        """Establece la conexión TCP (bind+accept en servidor, connect en cliente)."""
        ...

    @abstractmethod
    def cerrar(self) -> None:
        """Cierra todos los sockets abiertos por esta conexión."""
        ...

# ── Implementaciones concretas ────────────────────────────────────────────────

class ServidorTCP(ConexionBase):
    """Gestiona el socket del servidor: acepta una conexión persistente y lee/escribe mensajes."""

    def __init__(self) -> None:
        """Inicializa los atributos de socket a None; la conexión se establece en iniciar()."""
        self.__socket_servidor: socket.socket | None = None
        self.__socket_cliente: socket.socket | None = None

    def iniciar(
        self, 
        host: str, 
        puerto: int
    ) -> None:
        """Abre el socket de escucha, hace bind y bloquea hasta aceptar una conexión del pateador."""
        self.__socket_servidor = socket.socket(
            socket.AF_INET, 
            socket.SOCK_STREAM
        )
        self.__socket_servidor.setsockopt(
            socket.SOL_SOCKET, 
            socket.SO_REUSEADDR, 
            1
        )
        self.__socket_servidor.bind(
            (
                host, 
                puerto
            )
        )
        self.__socket_servidor.listen(1)
        print(f"Esperando conexión en {host}:{puerto}...")
        self.__socket_cliente, direccion = self.__socket_servidor.accept()
        print(f"Pateador conectado desde {direccion}.")

    def recibir_simbolo(self) -> str:
        """Lee bytes del socket hasta encontrar '\\n' y retorna el símbolo como string limpio."""
        if self.__socket_cliente is None:
            raise RuntimeError("Conexión no establecida.")
        datos: bytes = b""
        while not datos.endswith(b"\n"):
            chunk = self.__socket_cliente.recv(Protocolo.BUFFER_SIZE)
            if not chunk:
                raise ConnectionError("El cliente se desconectó inesperadamente.")
            datos += chunk
        return datos.decode().strip()

    def enviar_respuesta(
        self, 
        mensaje: MensajeProtocolo
    ) -> None:
        """Serializa el mensaje del protocolo y lo envía al cliente por el socket."""
        if self.__socket_cliente is None:
            raise RuntimeError("Conexión no establecida.")
        self.__socket_cliente.sendall(mensaje.serializar().encode())

    def cerrar(self) -> None:
        """Cierra el socket del cliente y el socket de escucha del servidor."""
        if self.__socket_cliente:
            self.__socket_cliente.close()
        if self.__socket_servidor:
            self.__socket_servidor.close()

class ClienteTCP(ConexionBase):
    """Gestiona el socket del cliente: se conecta al servidor y envía/recibe mensajes."""

    def __init__(self) -> None:
        """Inicializa el atributo de socket a None; la conexión se establece en iniciar()."""
        self.__socket: socket.socket | None = None

    def iniciar(
        self, 
        host: str, 
        puerto: int
    ) -> None:
        """Crea el socket y establece la conexión TCP con el servidor en host:puerto."""
        self.__socket = socket.socket(
            socket.AF_INET, 
            socket.SOCK_STREAM
        )
        self.__socket.connect(
            (
                host, 
                puerto
            )
        )

    def enviar_simbolo(
        self, 
        simbolo: str
    ) -> None:
        """Envía la coordenada del tiro al servidor con el delimitador '\\n'."""
        if self.__socket is None:
            raise RuntimeError("Conexión no establecida.")
        self.__socket.sendall(f"{simbolo}\n".encode())

    def recibir_respuesta(self) -> MensajeProtocolo:
        """Lee la respuesta del servidor y la deserializa en un MensajeProtocolo."""
        if self.__socket is None:
            raise RuntimeError("Conexión no establecida.")
        datos: bytes = b""
        while not datos.endswith(b"\n"):
            chunk = self.__socket.recv(Protocolo.BUFFER_SIZE)
            if not chunk:
                raise ConnectionError("El servidor se desconectó inesperadamente.")
            datos += chunk
        return MensajeProtocolo.deserializar(datos.decode())

    def cerrar(self) -> None:
        """Cierra el socket TCP del cliente."""
        if self.__socket:
            self.__socket.close()

# ── Clase base de jugador (herencia compartida, polimorfismo en procesar_tiro) ─

class JugadorBase(ABC):
    """
    Clase base abstracta para Portero y Pateador.
    Orquesta el ciclo de vida de la partida a través del método ejecutar_juego().
    Cumple LSP: cualquier subclase es intercambiable donde se espere un JugadorBase.
    Depende de ConexionBase y Tablero (abstracciones), no de implementaciones concretas (DIP).
    """

    def __init__(
        self, 
        conexion: ConexionBase, 
        tablero: Tablero
    ) -> None:
        """Inyecta la conexión y el tablero; inicializa los contadores compartidos del juego."""
        self._conexion: ConexionBase = conexion
        self._tablero: Tablero = tablero
        self._goles: int = 0
        self._tapadas: int = 0
        self._tiros: int = 0  # solo tiros válidos (200 o 202)

    @abstractmethod
    def preparar(self) -> None:
        """Configura todo lo necesario antes de que comiencen los tiros (conexión, posiciones, etc.)."""
        ...

    @abstractmethod
    def procesar_tiro(self) -> tuple[bool, bool]:
        """
        Ejecuta la lógica de un único tiro y retorna (continuar_juego, tiro_fue_valido).

        - 404/409 → (True, False): el tiro no cuenta, no se decrementa el contador.
        - TAPO/GOL sin condición de fin → (True, True): tiro válido, juego continúa.
        - Condición de fin alcanzada → (False, True): tiro válido, juego termina.
        """
        ...

    @abstractmethod
    def mostrar_resultado_final(self) -> None:
        """Muestra el resultado del shootout desde la perspectiva del jugador concreto."""
        ...

    def estado_dfa_display(self) -> str:
        """Retorna el estado DFA como string para mostrarlo en el tablero. Las subclases pueden sobreescribir."""
        return ""

    def ejecutar_juego(self) -> None:
        """Bucle principal compartido: llama a preparar(), itera tiros hasta NUM_TIROS válidos o fin anticipado, y cierra la conexión."""
        self.preparar()
        while self._tiros < Protocolo.NUM_TIROS:
            continuar, valido = self.procesar_tiro()
            if valido:
                self._tiros += 1
            self._tablero.imprimir(
                self._goles, 
                self._tapadas, 
                self._tiros, 
                self.estado_dfa_display()
            )
            if not continuar:
                break
        self.mostrar_resultado_final()
        self._conexion.cerrar()