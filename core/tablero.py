from __future__ import annotations

from enum import Enum

from core.protocolo import Protocolo

class CeldaEstado(Enum):
    """Estados visuales posibles de cada celda en la cuadrícula 4×8."""

    LIBRE = "~"
    PORTERO = "P"
    GOL = "G"
    TAPO = "T"

class Tablero:
    """
    Gestiona y visualiza la cuadrícula 4×8 del juego.
    Responsabilidad única: estado de celdas y renderizado. No conoce lógica de DFA ni de red.
    """

    def __init__(
        self, 
        mostrar_portero: bool = False
    ) -> None:
        """
        Inicializa todas las celdas como LIBRE.
        mostrar_portero=True revela las posiciones P en pantalla (usado por el servidor).
        """
        self.__celdas: dict[str, CeldaEstado] = {
            coord: CeldaEstado.LIBRE
            for coord in Protocolo.construir_alfabeto()
        }
        self.__mostrar_portero: bool = mostrar_portero

    def marcar_portero(
        self, 
        posiciones: frozenset[str]
    ) -> None:
        """Marca las posiciones dadas como PORTERO en la cuadrícula."""
        for pos in posiciones:
            self.__celdas[pos.upper()] = CeldaEstado.PORTERO

    def marcar_gol(
        self, 
        coord: str
    ) -> None:
        """Marca la coordenada dada como GOL (tiro que entró)."""
        self.__celdas[coord.upper()] = CeldaEstado.GOL

    def marcar_tapo(
        self, 
        coord: str
    ) -> None:
        """Marca la coordenada dada como TAPO (tiro atajado por el portero)."""
        self.__celdas[coord.upper()] = CeldaEstado.TAPO

    def obtener_estado(
        self, 
        coord: str
    ) -> CeldaEstado:
        """Retorna el estado actual de la celda indicada por la coordenada."""
        return self.__celdas[coord.upper()]

    def renderizar(
        self,
        goles: int,
        tapadas: int,
        tiros: int,
        estado_dfa: str = ""
    ) -> str:
        """
        Construye y retorna la representación visual completa del tablero como string.
        Si mostrar_portero es False, las celdas PORTERO se muestran como LIBRE (oculta al pateador).
        El parámetro estado_dfa, si se provee, se añade al resumen inferior.
        """
        lineas: list[str] = []
        lineas.append("\n    1 2 3 4 5 6 7 8")
        lineas.append("  +-----------------+")
        for fila in Protocolo.FILAS:
            celdas_fila: list[str] = []
            for col in Protocolo.COLUMNAS:
                estado = self.__celdas[f"{fila}{col}"]
                if estado == CeldaEstado.PORTERO and not self.__mostrar_portero:
                    celdas_fila.append(CeldaEstado.LIBRE.value)
                else:
                    celdas_fila.append(estado.value)
            lineas.append(f"  {fila}| {' '.join(celdas_fila)} |")
        lineas.append("  +-----------------+")
        lineas.append("  P=Portero  T=Tapada  G=Gol  ~=Libre")
        resumen = (
            f"  Goles: {goles}  Tapadas: {tapadas}  "
            f"Tiros: {tiros}/{Protocolo.NUM_TIROS}"
        )
        if estado_dfa:
            resumen += f"  Estado DFA: {estado_dfa}"
        lineas.append(resumen)
        return "\n".join(lineas)

    def imprimir(
        self,
        goles: int,
        tapadas: int,
        tiros: int,
        estado_dfa: str = ""
    ) -> None:
        """Imprime el tablero en consola. Delega la construcción del string a renderizar()."""
        print(self.renderizar(goles, tapadas, tiros, estado_dfa))

    def estado_celdas(
        self,
        *,
        mostrar_portero: bool | None = None,
    ) -> dict[str, str]:
        """
        Exporta el estado de cada celda para APIs web (JSON).
        Claves: coordenadas A1–D8; valores: libre | portero | gol | tapo.
        """
        revelar = (
            self.__mostrar_portero
            if mostrar_portero is None
            else mostrar_portero
        )
        resultado: dict[str, str] = {}
        for coord, estado in self.__celdas.items():
            if estado == CeldaEstado.PORTERO and not revelar:
                resultado[coord] = "libre"
            else:
                resultado[coord] = estado.name.lower()
        return resultado

    def renderizar_markup(self) -> str:
        """
        Construye la cuadrícula con etiquetas Rich (para TUI Textual).
        Las celdas se colorean: P=amarillo, G=verde, T=rojo, ~=gris.
        Si mostrar_portero es False, las celdas PORTERO se muestran como LIBRE.
        """
        _markup: dict[CeldaEstado, str] = {
            CeldaEstado.LIBRE: "[dim]~[/dim]",
            CeldaEstado.PORTERO: "[bold yellow]P[/bold yellow]",
            CeldaEstado.GOL: "[bold green]G[/bold green]",
            CeldaEstado.TAPO: "[bold red]T[/bold red]",
        }
        lineas: list[str] = ["[bold]    1 2 3 4 5 6 7 8[/bold]", "  +-----------------+"]
        for fila in Protocolo.FILAS:
            celdas: list[str] = []
            for col in Protocolo.COLUMNAS:
                estado = self.__celdas[f"{fila}{col}"]
                if estado == CeldaEstado.PORTERO and not self.__mostrar_portero:
                    celdas.append(_markup[CeldaEstado.LIBRE])
                else:
                    celdas.append(_markup[estado])
            lineas.append(f"  {fila}| {' '.join(celdas)} |")
        lineas.append("  +-----------------+")
        return "\n".join(lineas)
