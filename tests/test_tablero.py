"""Tests para core/tablero.py: estado de celdas, renderizado ASCII y markup Rich."""
from __future__ import annotations

import pytest

from core.protocolo import Protocolo
from core.tablero import CeldaEstado, Tablero

_POS_PORTERO: frozenset[str] = frozenset(
    ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
     "B1", "B2", "B3", "B4"]
)


@pytest.fixture
def tablero_servidor() -> Tablero:
    t = Tablero(mostrar_portero=True)
    t.marcar_portero(_POS_PORTERO)
    return t


@pytest.fixture
def tablero_cliente() -> Tablero:
    t = Tablero(mostrar_portero=False)
    t.marcar_portero(_POS_PORTERO)
    return t


# ── Estado inicial ────────────────────────────────────────────────────────────

class TestEstadoInicial:
    def test_todas_las_celdas_libres(self):
        t = Tablero()
        for fila in Protocolo.FILAS:
            for col in Protocolo.COLUMNAS:
                assert t.obtener_estado(f"{fila}{col}") == CeldaEstado.LIBRE

    def test_total_de_celdas(self):
        """Verificación indirecta: 4 filas × 8 columnas = 32 celdas."""
        t = Tablero()
        estados = [
            t.obtener_estado(f"{f}{c}")
            for f in Protocolo.FILAS
            for c in Protocolo.COLUMNAS
        ]
        assert len(estados) == 32


# ── Marcado de celdas ─────────────────────────────────────────────────────────

class TestMarcado:
    def test_marcar_portero(self):
        t = Tablero(mostrar_portero=True)
        t.marcar_portero(frozenset({"B5"}))
        assert t.obtener_estado("B5") == CeldaEstado.PORTERO

    def test_marcar_gol(self):
        t = Tablero()
        t.marcar_gol("C3")
        assert t.obtener_estado("C3") == CeldaEstado.GOL

    def test_marcar_tapo(self):
        t = Tablero()
        t.marcar_tapo("D7")
        assert t.obtener_estado("D7") == CeldaEstado.TAPO

    def test_marcar_gol_acepta_minusculas(self):
        t = Tablero()
        t.marcar_gol("c3")
        assert t.obtener_estado("C3") == CeldaEstado.GOL

    def test_obtener_estado_acepta_minusculas(self):
        t = Tablero()
        t.marcar_tapo("D7")
        assert t.obtener_estado("d7") == CeldaEstado.TAPO

    def test_gol_sobreescribe_libre(self):
        t = Tablero()
        assert t.obtener_estado("A1") == CeldaEstado.LIBRE
        t.marcar_gol("A1")
        assert t.obtener_estado("A1") == CeldaEstado.GOL

    def test_portero_sobreescribe_libre(self):
        t = Tablero(mostrar_portero=True)
        t.marcar_portero(frozenset({"D8"}))
        assert t.obtener_estado("D8") == CeldaEstado.PORTERO


# ── renderizar: contenido ASCII ───────────────────────────────────────────────

class TestRenderizar:
    def test_contiene_encabezado_columnas(self):
        t = Tablero()
        salida = t.renderizar(0, 0, 0)
        assert "1 2 3 4 5 6 7 8" in salida

    def test_contiene_etiquetas_de_fila(self):
        t = Tablero()
        salida = t.renderizar(0, 0, 0)
        for fila in Protocolo.FILAS:
            assert fila in salida

    def test_contiene_estadisticas(self):
        t = Tablero()
        salida = t.renderizar(2, 1, 3)
        assert "2" in salida   # goles
        assert "1" in salida   # tapadas
        assert "3" in salida   # tiros

    def test_contiene_estado_dfa_cuando_se_provee(self):
        t = Tablero()
        salida = t.renderizar(0, 0, 0, estado_dfa="q2")
        assert "q2" in salida

    def test_no_contiene_estado_dfa_cuando_esta_vacio(self):
        t = Tablero()
        salida = t.renderizar(0, 0, 0)
        assert "Estado DFA" not in salida

    def test_servidor_muestra_portero(self, tablero_servidor):
        salida = tablero_servidor.renderizar(0, 0, 0)
        assert CeldaEstado.PORTERO.value in salida  # "P"

    def test_cliente_oculta_portero(self, tablero_cliente):
        salida = tablero_cliente.renderizar(0, 0, 0)
        # La leyenda siempre muestra "P=Portero"; sólo verificamos las filas de celdas.
        lineas_celdas = [l for l in salida.splitlines() if "|" in l and "P=" not in l]
        for linea in lineas_celdas:
            assert CeldaEstado.PORTERO.value not in linea

    def test_gol_aparece_en_renderizado(self):
        t = Tablero()
        t.marcar_gol("B5")
        salida = t.renderizar(1, 0, 1)
        assert CeldaEstado.GOL.value in salida  # "G"

    def test_tapo_aparece_en_renderizado(self):
        t = Tablero()
        t.marcar_tapo("C6")
        salida = t.renderizar(0, 1, 1)
        assert CeldaEstado.TAPO.value in salida  # "T"

    def test_retorna_string(self):
        t = Tablero()
        assert isinstance(t.renderizar(0, 0, 0), str)


# ── renderizar_markup: etiquetas Rich ────────────────────────────────────────

class TestRenderizarMarkup:
    def test_celdas_libres_tienen_dim(self):
        t = Tablero()
        markup = t.renderizar_markup()
        assert "[dim]~[/dim]" in markup

    def test_gol_tiene_markup_verde(self):
        t = Tablero()
        t.marcar_gol("C5")
        markup = t.renderizar_markup()
        assert "[bold green]G[/bold green]" in markup

    def test_tapo_tiene_markup_rojo(self):
        t = Tablero()
        t.marcar_tapo("D2")
        markup = t.renderizar_markup()
        assert "[bold red]T[/bold red]" in markup

    def test_portero_visible_tiene_markup_amarillo(self, tablero_servidor):
        markup = tablero_servidor.renderizar_markup()
        assert "[bold yellow]P[/bold yellow]" in markup

    def test_portero_oculto_no_tiene_markup_amarillo(self, tablero_cliente):
        markup = tablero_cliente.renderizar_markup()
        assert "[bold yellow]P[/bold yellow]" not in markup

    def test_contiene_encabezado_bold(self):
        t = Tablero()
        markup = t.renderizar_markup()
        assert "[bold]" in markup

    def test_retorna_string(self):
        t = Tablero()
        assert isinstance(t.renderizar_markup(), str)


class TestEstadoCeldasWeb:
    def test_portero_visible_en_exportacion(self, tablero_servidor):
        celdas = tablero_servidor.estado_celdas()
        assert celdas["A1"] == "portero"
        assert celdas["C3"] == "libre"

    def test_portero_oculto_para_pateador(self, tablero_cliente):
        celdas = tablero_cliente.estado_celdas()
        assert celdas["A1"] == "libre"

    def test_gol_y_tapo_en_exportacion(self):
        t = Tablero()
        t.marcar_gol("B3")
        t.marcar_tapo("C5")
        celdas = t.estado_celdas()
        assert celdas["B3"] == "gol"
        assert celdas["C5"] == "tapo"
