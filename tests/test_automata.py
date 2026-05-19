"""Tests para core/automata.py: transiciones del DFA, contadores y casos límite."""
from __future__ import annotations

import pytest

from core.automata import PorteroDFA
from core.protocolo import CodigoRespuesta, Protocolo

# Posiciones del portero usadas en todos los tests: filas A y B1–B4 (12 celdas).
_POS_PORTERO: frozenset[str] = frozenset(
    ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8",
     "B1", "B2", "B3", "B4"]
)
# Posiciones libres (garantizadas fuera de _POS_PORTERO):
_LIBRE_1, _LIBRE_2, _LIBRE_3 = "C1", "C2", "C3"


@pytest.fixture
def dfa() -> PorteroDFA:
    return PorteroDFA(posiciones_portero=_POS_PORTERO)


# ── Construcción ──────────────────────────────────────────────────────────────

class TestConstructor:
    def test_estado_inicial_es_q0(self, dfa):
        assert dfa.estado_actual == "q0"

    def test_estado_inicial_propiedad(self, dfa):
        assert dfa.estado_inicial == "q0"

    def test_estados_finales_es_q4(self, dfa):
        assert dfa.estados_finales == frozenset({"q4"})

    def test_goles_concedidos_inicial(self, dfa):
        assert dfa.goles_concedidos == 0

    def test_no_en_estado_final_al_inicio(self, dfa):
        assert dfa.en_estado_final() is False

    def test_posiciones_portero_normalizadas(self):
        dfa = PorteroDFA(posiciones_portero=frozenset(p.lower() for p in _POS_PORTERO))
        assert dfa.posiciones_portero == _POS_PORTERO

    def test_constructor_rechaza_menos_de_doce(self):
        with pytest.raises(ValueError):
            PorteroDFA(posiciones_portero=frozenset(list(_POS_PORTERO)[:11]))

    def test_constructor_rechaza_coordenada_invalida(self):
        invalidas = frozenset(list(_POS_PORTERO)[:11]) | {"Z9"}
        with pytest.raises(ValueError):
            PorteroDFA(posiciones_portero=invalidas)


# ── Primer tiro: δ(q0, x) → q1 para todo x ∈ Σ ──────────────────────────────

class TestPrimerTiro:
    """El primer tiro SIEMPRE avanza a q1, sea gol o tapada (invariante de la spec)."""

    def test_primer_tiro_gol_va_a_q1(self, dfa):
        dfa.delta(_LIBRE_1)  # gol
        assert dfa.estado_actual == "q1"

    def test_primer_tiro_tapo_va_a_q1(self, dfa):
        dfa.delta("A1")  # tapo
        assert dfa.estado_actual == "q1"

    def test_primer_tiro_gol_no_va_directo_a_q2(self, dfa):
        dfa.delta(_LIBRE_1)
        assert dfa.estado_actual != "q2"


# ── Transiciones de GOL ───────────────────────────────────────────────────────

class TestTransicionesGol:
    def test_tres_goles_alcanzan_q4(self, dfa):
        dfa.delta(_LIBRE_1)  # q0→q1
        dfa.delta(_LIBRE_2)  # q1→q2
        dfa.delta(_LIBRE_3)  # q2→q3 (2 goles; 3er tiro sale en q3 porque q0→q1 no es gol)
        # Necesitamos un cuarto tiro para llegar a q4 desde q3
        dfa.delta("D1")      # q3→q4
        assert dfa.en_estado_final() is True

    def test_goles_concedidos_se_incrementa(self, dfa):
        dfa.delta(_LIBRE_1)
        dfa.delta(_LIBRE_2)
        assert dfa.goles_concedidos == 2

    def test_goles_concedidos_no_cuenta_tapo(self, dfa):
        dfa.delta("A1")   # tapo
        dfa.delta(_LIBRE_1)  # gol
        assert dfa.goles_concedidos == 1

    def test_retorna_codigo_gol(self, dfa):
        msg = dfa.delta(_LIBRE_1)
        assert msg.codigo == CodigoRespuesta.GOL


# ── Transiciones de TAPO ──────────────────────────────────────────────────────

class TestTransicionesTapo:
    def test_tapo_en_q1_mantiene_q1(self, dfa):
        dfa.delta(_LIBRE_1)  # q0→q1 (gol)
        dfa.delta("A2")      # tapo: q1→q1
        assert dfa.estado_actual == "q1"

    def test_tapo_en_q2_mantiene_q2(self, dfa):
        dfa.delta(_LIBRE_1)  # →q1
        dfa.delta(_LIBRE_2)  # →q2
        dfa.delta("A3")      # tapo: q2→q2
        assert dfa.estado_actual == "q2"

    def test_tapo_no_incrementa_goles(self, dfa):
        dfa.delta("A1")
        assert dfa.goles_concedidos == 0

    def test_retorna_codigo_tapo(self, dfa):
        msg = dfa.delta("A1")
        assert msg.codigo == CodigoRespuesta.TAPO


# ── Estado absorbente q4 ──────────────────────────────────────────────────────

class TestEstadoAbsorbente:
    @pytest.fixture
    def dfa_en_q4(self) -> PorteroDFA:
        dfa = PorteroDFA(posiciones_portero=_POS_PORTERO)
        for coord in [_LIBRE_1, _LIBRE_2, _LIBRE_3, "D1"]:
            dfa.delta(coord)
        return dfa

    def test_q4_es_estado_final(self, dfa_en_q4):
        assert dfa_en_q4.en_estado_final() is True

    def test_gol_en_q4_mantiene_q4(self, dfa_en_q4):
        dfa_en_q4.delta("D2")
        assert dfa_en_q4.estado_actual == "q4"

    def test_tapo_en_q4_mantiene_q4(self, dfa_en_q4):
        dfa_en_q4.delta("A5")
        assert dfa_en_q4.estado_actual == "q4"


# ── Código 404: símbolo fuera del alfabeto ────────────────────────────────────

class TestInvalido:
    def test_simbolo_fuera_de_rango_retorna_404(self, dfa):
        msg = dfa.delta("Z9")
        assert msg.codigo == CodigoRespuesta.INVALIDO

    def test_invalido_no_cambia_estado(self, dfa):
        dfa.delta("Z9")
        assert dfa.estado_actual == "q0"

    def test_invalido_no_incrementa_goles(self, dfa):
        dfa.delta("Z9")
        assert dfa.goles_concedidos == 0

    def test_invalido_no_consume_el_historial(self, dfa):
        """Un 404 no registra la coord: el mismo simbolo invalido puede llegar de nuevo."""
        dfa.delta("Z9")
        msg2 = dfa.delta("Z9")
        assert msg2.codigo == CodigoRespuesta.INVALIDO


# ── Código 409: símbolo repetido ──────────────────────────────────────────────

class TestRepetido:
    def test_tiro_repetido_retorna_409(self, dfa):
        dfa.delta(_LIBRE_1)
        msg = dfa.delta(_LIBRE_1)
        assert msg.codigo == CodigoRespuesta.REPETIDO

    def test_repetido_no_cambia_estado(self, dfa):
        dfa.delta(_LIBRE_1)       # q0→q1
        estado_antes = dfa.estado_actual
        dfa.delta(_LIBRE_1)       # 409
        assert dfa.estado_actual == estado_antes

    def test_repetido_no_incrementa_goles(self, dfa):
        dfa.delta(_LIBRE_1)
        dfa.delta(_LIBRE_1)
        assert dfa.goles_concedidos == 1  # solo el primer tiro contó

    def test_tapo_repetido_retorna_409(self, dfa):
        dfa.delta("A1")
        msg = dfa.delta("A1")
        assert msg.codigo == CodigoRespuesta.REPETIDO


# ── resetear ──────────────────────────────────────────────────────────────────

class TestResetear:
    def test_vuelve_a_q0(self, dfa):
        dfa.delta(_LIBRE_1)
        dfa.resetear()
        assert dfa.estado_actual == "q0"

    def test_reinicia_goles_concedidos(self, dfa):
        dfa.delta(_LIBRE_1)
        dfa.resetear()
        assert dfa.goles_concedidos == 0

    def test_borra_historial_de_ataques(self, dfa):
        """Tras resetear, un símbolo ya enviado no debe retornar 409."""
        dfa.delta(_LIBRE_1)
        dfa.resetear()
        msg = dfa.delta(_LIBRE_1)
        assert msg.codigo != CodigoRespuesta.REPETIDO
