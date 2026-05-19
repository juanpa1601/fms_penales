from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static
from textual import on, work

from core.automata import PorteroDFA
from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo
from core.red import ServidorTCP
from core.tablero import Tablero


class PorteroApp(App[None]):
    """TUI del servidor Portero: recibe tiros, aplica el DFA y visualiza el tablero en tiempo real."""

    TITLE = "FSM Penales — Portero (Servidor)"
    CSS = """
    Screen { layout: horizontal; }

    #panel_izq {
        width: 32;
        padding: 1 2;
    }
    #panel_der {
        width: 1fr;
        padding: 1 2;
        border-left: solid $accent;
    }
    #tablero   { height: auto; margin-bottom: 1; }
    #stats     { height: auto; border: solid $primary-darken-2; padding: 0 1; margin-bottom: 1; }
    #estado    { height: auto; margin-bottom: 1; }
    #setup     { height: auto; margin-bottom: 1; }
    #log       { height: 1fr; }
    Label      { margin-bottom: 0; }
    Input      { margin-bottom: 1; }
    """

    # ── Ciclo de vida ────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal():
            with Vertical(id="panel_izq"):
                yield Static("", id="tablero")
                yield Static("", id="stats")
            with Vertical(id="panel_der"):
                with Vertical(id="setup"):
                    yield Label(
                        f"Ingrese {Protocolo.NUM_POSICIONES_PORTERO} posiciones "
                        f"(ej: A1 A2 A3 A4 B1 B2 B3 B4 C1 C2 C3 C4):"
                    )
                    yield Input(
                        id="inp_posiciones",
                        placeholder="A1 A2 A3 A4 B1 B2 B3 B4 C1 C2 C3 C4",
                    )
                    yield Button("Iniciar servidor", id="btn_iniciar", variant="primary")
                yield Static("", id="estado")
                yield DataTable(id="log", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        self._tablero_obj: Tablero = Tablero(mostrar_portero=True)
        self._dfa: PorteroDFA | None = None
        self._conexion: ServidorTCP | None = None
        self._goles = self._tapadas = self._tiros = 0
        self._actualizar_tablero()
        self._actualizar_stats()
        log = self.query_one("#log", DataTable)
        log.add_columns("N°", "Coord", "Resultado", "Estado DFA")

    # ── Arranque ─────────────────────────────────────────────────────────────

    @on(Button.Pressed, "#btn_iniciar")
    @on(Input.Submitted, "#inp_posiciones")
    def _iniciar(self) -> None:
        entrada = self.query_one("#inp_posiciones", Input).value.strip().upper()
        posiciones = entrada.split()
        if not Protocolo.validar_posiciones_portero(posiciones):
            self.notify(
                f"Necesita {Protocolo.NUM_POSICIONES_PORTERO} posiciones únicas y válidas (A-D, 1-8).",
                severity="error",
            )
            return

        pos = frozenset(posiciones)
        self._dfa = PorteroDFA(posiciones_portero=pos)
        self._tablero_obj = Tablero(mostrar_portero=True)
        self._tablero_obj.marcar_portero(pos)
        self._conexion = ServidorTCP()

        self.query_one("#btn_iniciar", Button).disabled = True
        self.query_one("#inp_posiciones", Input).disabled = True
        self._actualizar_tablero()
        self._actualizar_stats()
        self._set_estado(
            f"[yellow]Escuchando en 0.0.0.0:{Protocolo.PUERTO_DEFAULT} — "
            f"esperando que el pateador se conecte...[/yellow]"
        )
        self._bucle_juego()

    # ── Worker del juego (hilo bloqueante de socket) ─────────────────────────

    @work(thread=True)
    def _bucle_juego(self) -> None:
        assert self._conexion and self._dfa

        self._conexion.iniciar(Protocolo.HOST_SERVIDOR, Protocolo.PUERTO_DEFAULT)
        self.call_from_thread(
            self._set_estado, "[green]Pateador conectado — esperando tiros...[/green]"
        )

        goles = tapadas = tiros = 0

        while tiros < Protocolo.NUM_TIROS:
            simbolo = self._conexion.recibir_simbolo()
            mensaje = self._dfa.delta(simbolo)
            self._conexion.enviar_respuesta(mensaje)

            tiro_valido = mensaje.codigo in (CodigoRespuesta.GOL, CodigoRespuesta.TAPO)
            if mensaje.codigo == CodigoRespuesta.GOL:
                goles += 1
            elif mensaje.codigo == CodigoRespuesta.TAPO:
                tapadas += 1
            if tiro_valido:
                tiros += 1

            estado_dfa = self._dfa.estado_actual
            self.call_from_thread(
                self._on_tiro, simbolo, mensaje, estado_dfa, goles, tapadas, tiros
            )

            if self._dfa.en_estado_final() or goles >= Protocolo.GOLES_PARA_GANAR:
                break

        self.call_from_thread(self._finalizar, goles, tapadas, tiros)
        self._conexion.cerrar()

    # ── Callbacks del hilo principal ─────────────────────────────────────────

    def _on_tiro(
        self,
        simbolo: str,
        mensaje: MensajeProtocolo,
        estado_dfa: str,
        goles: int,
        tapadas: int,
        tiros: int,
    ) -> None:
        self._goles, self._tapadas, self._tiros = goles, tapadas, tiros
        if mensaje.codigo == CodigoRespuesta.GOL:
            self._tablero_obj.marcar_gol(simbolo)
        elif mensaje.codigo == CodigoRespuesta.TAPO:
            self._tablero_obj.marcar_tapo(simbolo)

        color = {"GOL": "green", "TAPO": "red", "INVALIDO": "yellow", "REPETIDO": "dim"}.get(
            mensaje.etiqueta, "white"
        )
        self.query_one("#log", DataTable).add_row(
            str(tiros), simbolo, f"[{color}]{mensaje.etiqueta}[/{color}]", estado_dfa
        )
        self._actualizar_tablero()
        self._actualizar_stats(estado_dfa)

    def _finalizar(self, goles: int, tapadas: int, tiros: int) -> None:
        if goles >= Protocolo.GOLES_PARA_GANAR:
            self._set_estado(
                f"[bold red]DERROTA: {goles} goles concedidos en {tiros} tiros.[/bold red]"
            )
            self.notify("El pateador ganó el shootout.", severity="error")
        else:
            self._set_estado(
                f"[bold green]VICTORIA: solo {goles} goles concedidos en {tiros} tiros.[/bold green]"
            )
            self.notify("¡El portero ganó el shootout!", severity="information")

    # ── Helpers de renderizado ────────────────────────────────────────────────

    def _actualizar_tablero(self) -> None:
        self.query_one("#tablero", Static).update(self._tablero_obj.renderizar_markup())

    def _actualizar_stats(self, estado_dfa: str = "q0") -> None:
        self.query_one("#stats", Static).update(
            f" Goles: [bold red]{self._goles}[/bold red]   "
            f"Tapadas: [bold green]{self._tapadas}[/bold green]   "
            f"Tiros: [bold]{self._tiros}/{Protocolo.NUM_TIROS}[/bold]   "
            f"DFA: [bold cyan]{estado_dfa}[/bold cyan]"
        )

    def _set_estado(self, texto: str) -> None:
        self.query_one("#estado", Static).update(texto)


def main() -> None:
    """Punto de entrada TUI del servidor portero."""
    PorteroApp().run()


if __name__ == "__main__":
    main()
