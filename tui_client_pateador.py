from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, Static
from textual import on, work

from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo
from core.red import ClienteTCP
from core.tablero import Tablero


class PateadorApp(App[None]):
    """TUI del cliente Pateador: envía coordenadas al servidor y visualiza el resultado de cada tiro."""

    TITLE = "FSM Penales — Pateador (Cliente)"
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
    #disparo   { height: auto; margin-bottom: 1; display: none; }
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
                    yield Label("Host del servidor:")
                    yield Input(
                        id="inp_host",
                        placeholder=Protocolo.HOST_DEFAULT,
                        value=Protocolo.HOST_DEFAULT,
                    )
                    yield Label("Puerto:")
                    yield Input(
                        id="inp_puerto",
                        placeholder=str(Protocolo.PUERTO_DEFAULT),
                        value=str(Protocolo.PUERTO_DEFAULT),
                    )
                    yield Button("Conectar", id="btn_conectar", variant="primary")
                with Vertical(id="disparo"):
                    yield Label("Coordenada (ej: B7):")
                    yield Input(id="inp_coord", placeholder="B7")
                    yield Button("Disparar", id="btn_disparar", variant="success")
                yield Static("", id="estado")
                yield DataTable(id="log", zebra_stripes=True)
        yield Footer()

    def on_mount(self) -> None:
        self._tablero_obj: Tablero = Tablero(mostrar_portero=False)
        self._conexion: ClienteTCP | None = None
        self._goles = self._tapadas = self._tiros = 0
        self._esperando = False
        self._juego_terminado = False
        self._actualizar_tablero()
        self._actualizar_stats()
        log = self.query_one("#log", DataTable)
        log.add_columns("N°", "Coord", "Resultado")

    # ── Conexión ─────────────────────────────────────────────────────────────

    @on(Button.Pressed, "#btn_conectar")
    @on(Input.Submitted, "#inp_puerto")
    def _conectar(self) -> None:
        host = self.query_one("#inp_host", Input).value.strip() or Protocolo.HOST_DEFAULT
        puerto_str = self.query_one("#inp_puerto", Input).value.strip()
        puerto = int(puerto_str) if puerto_str.isdigit() else Protocolo.PUERTO_DEFAULT
        self.query_one("#btn_conectar", Button).disabled = True
        self._set_estado(f"[yellow]Conectando a {host}:{puerto}...[/yellow]")
        self._conectar_worker(host, puerto)

    @work(thread=True)
    def _conectar_worker(self, host: str, puerto: int) -> None:
        self._conexion = ClienteTCP()
        try:
            self._conexion.iniciar(host, puerto)
            self.call_from_thread(self._on_conectado)
        except Exception as exc:
            self.call_from_thread(
                self._set_estado, f"[red]Error de conexión: {exc}[/red]"
            )
            self.call_from_thread(
                setattr, self.query_one("#btn_conectar", Button), "disabled", False
            )

    def _on_conectado(self) -> None:
        self.query_one("#setup").display = False
        self.query_one("#disparo").display = True
        self._set_estado("[green]Conectado — ¡Listo para disparar![/green]")
        self.query_one("#inp_coord", Input).focus()

    # ── Tiros ────────────────────────────────────────────────────────────────

    @on(Button.Pressed, "#btn_disparar")
    @on(Input.Submitted, "#inp_coord")
    def _disparar(self) -> None:
        if self._esperando or self._juego_terminado:
            return
        coord = self.query_one("#inp_coord", Input).value.strip().upper()
        if not Protocolo.validar_simbolo(coord):
            self.notify("Coordenada fuera de rango. Use filas A-D y columnas 1-8.", severity="warning")
            return
        self._esperando = True
        self.query_one("#btn_disparar", Button).disabled = True
        self.query_one("#inp_coord", Input).disabled = True
        self._enviar_tiro(coord)

    @work(thread=True)
    def _enviar_tiro(self, coord: str) -> None:
        assert self._conexion
        self._conexion.enviar_simbolo(coord)
        mensaje = self._conexion.recibir_respuesta()
        self.call_from_thread(self._procesar_respuesta, coord, mensaje)

    def _procesar_respuesta(self, coord: str, mensaje: MensajeProtocolo) -> None:
        self._esperando = False
        tiro_valido = mensaje.codigo in (CodigoRespuesta.GOL, CodigoRespuesta.TAPO)

        if mensaje.codigo == CodigoRespuesta.GOL:
            self._goles += 1
            self._tablero_obj.marcar_gol(coord)
            self.notify("¡GOL!", severity="information")
        elif mensaje.codigo == CodigoRespuesta.TAPO:
            self._tapadas += 1
            self._tablero_obj.marcar_tapo(coord)
            self.notify("TAPO — el portero la atajó.", severity="warning")
        elif mensaje.codigo == CodigoRespuesta.INVALIDO:
            self.notify("404: Coordenada inválida.", severity="error")
        elif mensaje.codigo == CodigoRespuesta.REPETIDO:
            self.notify("409: Coordenada repetida.", severity="error")

        if tiro_valido:
            self._tiros += 1

        color = {"GOL": "green", "TAPO": "red", "INVALIDO": "yellow", "REPETIDO": "dim"}.get(
            mensaje.etiqueta, "white"
        )
        self.query_one("#log", DataTable).add_row(
            str(self._tiros), coord, f"[{color}]{mensaje.etiqueta}[/{color}]"
        )
        self._actualizar_tablero()
        self._actualizar_stats()

        if tiro_valido and self._goles >= Protocolo.GOLES_PARA_GANAR:
            self._juego_terminado = True
            self._finalizar(victoria=True)
        elif self._tiros >= Protocolo.NUM_TIROS:
            self._juego_terminado = True
            self._finalizar(victoria=False)
        else:
            inp = self.query_one("#inp_coord", Input)
            inp.value = ""
            inp.disabled = False
            inp.focus()
            self.query_one("#btn_disparar", Button).disabled = False

    # ── Fin del juego ────────────────────────────────────────────────────────

    def _finalizar(self, *, victoria: bool) -> None:
        self.query_one("#btn_disparar", Button).disabled = True
        self.query_one("#inp_coord", Input).disabled = True
        if victoria:
            self._set_estado(
                f"[bold green]VICTORIA: {self._goles} goles en {self._tiros} tiros.[/bold green]"
            )
            self.notify("¡Ganaste el shootout!", severity="information")
        else:
            self._set_estado(
                f"[bold red]DERROTA: solo {self._goles} goles en {self._tiros} tiros.[/bold red]"
            )
            self.notify("El portero ganó el shootout.", severity="error")
        if self._conexion:
            self._conexion.cerrar()

    # ── Helpers de renderizado ────────────────────────────────────────────────

    def _actualizar_tablero(self) -> None:
        self.query_one("#tablero", Static).update(self._tablero_obj.renderizar_markup())

    def _actualizar_stats(self) -> None:
        self.query_one("#stats", Static).update(
            f" Goles: [bold green]{self._goles}[/bold green]   "
            f"Tapadas: [bold red]{self._tapadas}[/bold red]   "
            f"Tiros: [bold]{self._tiros}/{Protocolo.NUM_TIROS}[/bold]"
        )

    def _set_estado(self, texto: str) -> None:
        self.query_one("#estado", Static).update(texto)


def main() -> None:
    """Punto de entrada TUI del cliente pateador."""
    PateadorApp().run()


if __name__ == "__main__":
    main()
