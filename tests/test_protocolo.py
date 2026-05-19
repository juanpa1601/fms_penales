"""Tests para core/protocolo.py: alfabeto, validadores y serialización de mensajes."""
from __future__ import annotations

import pytest

from core.protocolo import CodigoRespuesta, MensajeProtocolo, Protocolo


# ── construir_alfabeto ────────────────────────────────────────────────────────

class TestConstruirAlfabeto:
    def test_tamanio(self):
        assert len(Protocolo.construir_alfabeto()) == 32

    def test_esquinas_incluidas(self):
        alfabeto = Protocolo.construir_alfabeto()
        assert "A1" in alfabeto
        assert "D8" in alfabeto

    def test_fuera_de_rango_excluidos(self):
        alfabeto = Protocolo.construir_alfabeto()
        assert "E1" not in alfabeto
        assert "A9" not in alfabeto
        assert "Z1" not in alfabeto

    def test_retorna_frozenset(self):
        assert isinstance(Protocolo.construir_alfabeto(), frozenset)


# ── validar_simbolo ───────────────────────────────────────────────────────────

class TestValidarSimbolo:
    @pytest.mark.parametrize("coord", ["A1", "D8", "B4", "C7"])
    def test_coordenadas_validas(self, coord):
        assert Protocolo.validar_simbolo(coord) is True

    def test_acepta_minusculas(self):
        assert Protocolo.validar_simbolo("b3") is True

    def test_acepta_espacios_alrededor(self):
        assert Protocolo.validar_simbolo("  A1  ") is True

    @pytest.mark.parametrize("coord", ["Z9", "A0", "E1", "A9", "", "B", "11"])
    def test_coordenadas_invalidas(self, coord):
        assert Protocolo.validar_simbolo(coord) is False


# ── validar_posiciones_portero ────────────────────────────────────────────────

class TestValidarPosicionesPortero:
    _VALIDAS = ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
                "B1", "B2", "B3", "B4"]

    def test_doce_posiciones_validas(self):
        assert Protocolo.validar_posiciones_portero(self._VALIDAS) is True

    def test_acepta_minusculas(self):
        minusculas = [p.lower() for p in self._VALIDAS]
        assert Protocolo.validar_posiciones_portero(minusculas) is True

    def test_menos_de_doce_falla(self):
        assert Protocolo.validar_posiciones_portero(self._VALIDAS[:11]) is False

    def test_mas_de_doce_falla(self):
        assert Protocolo.validar_posiciones_portero(self._VALIDAS + ["B5"]) is False

    def test_duplicados_fallan(self):
        con_duplicado = self._VALIDAS[:11] + ["A1"]  # A1 repetido
        assert Protocolo.validar_posiciones_portero(con_duplicado) is False

    def test_fuera_de_rango_falla(self):
        invalidas = self._VALIDAS[:11] + ["Z9"]
        assert Protocolo.validar_posiciones_portero(invalidas) is False


# ── MensajeProtocolo ──────────────────────────────────────────────────────────

class TestMensajeProtocolo:
    def test_serializar_gol(self):
        msg = MensajeProtocolo(CodigoRespuesta.GOL, "GOL")
        assert msg.serializar() == "202:GOL\n"

    def test_serializar_tapo(self):
        msg = MensajeProtocolo(CodigoRespuesta.TAPO, "TAPO")
        assert msg.serializar() == "200:TAPO\n"

    def test_serializar_invalido(self):
        msg = MensajeProtocolo(CodigoRespuesta.INVALIDO, "INVALIDO")
        assert msg.serializar() == "404:INVALIDO\n"

    def test_serializar_repetido(self):
        msg = MensajeProtocolo(CodigoRespuesta.REPETIDO, "REPETIDO")
        assert msg.serializar() == "409:REPETIDO\n"

    def test_deserializar_gol(self):
        msg = MensajeProtocolo.deserializar("202:GOL\n")
        assert msg.codigo == CodigoRespuesta.GOL
        assert msg.etiqueta == "GOL"

    def test_deserializar_sin_salto_de_linea(self):
        msg = MensajeProtocolo.deserializar("200:TAPO")
        assert msg.codigo == CodigoRespuesta.TAPO

    def test_deserializar_etiqueta_con_dos_puntos(self):
        """Etiquetas que contengan ':' no deben partirse más allá del primer separador."""
        msg = MensajeProtocolo.deserializar("404:INVALID:EXTRA\n")
        assert msg.codigo == CodigoRespuesta.INVALIDO
        assert msg.etiqueta == "INVALID:EXTRA"

    def test_deserializar_formato_invalido_lanza_error(self):
        with pytest.raises((ValueError, Exception)):
            MensajeProtocolo.deserializar("sin_separador\n")

    def test_deserializar_codigo_desconocido_lanza_error(self):
        with pytest.raises((ValueError, Exception)):
            MensajeProtocolo.deserializar("999:RARO\n")

    def test_es_inmutable(self):
        msg = MensajeProtocolo(CodigoRespuesta.GOL, "GOL")
        with pytest.raises(Exception):
            msg.codigo = CodigoRespuesta.TAPO  # type: ignore[misc]

    def test_roundtrip(self):
        original = MensajeProtocolo(CodigoRespuesta.TAPO, "TAPO")
        assert MensajeProtocolo.deserializar(original.serializar()) == original
