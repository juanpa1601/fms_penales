# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Ejecutar el proyecto

El sistema requiere dos terminales simultáneas. El servidor debe iniciarse primero.

```bash
# Terminal 1 — servidor (pide 12 posiciones del portero, luego espera conexión)
python fsm_server_portero.py

# Terminal 2 — cliente (pide host/puerto, luego pide coordenadas interactivamente)
python fsm_client_pateador.py
```

No hay dependencias externas; solo la biblioteca estándar de Python 3.10+.

## Arquitectura

El proyecto simula un shootout de penales cliente-servidor donde la defensa del portero es un **DFA formal** (M = Q, Σ, δ, q₀, F). Todo el código usa type hints nativos y `from __future__ import annotations`.

### Flujo de comunicación

```
Cliente (Pateador)          Servidor (Portero)
       |                           |
       |--- "B7\n" (TCP) --------->|  recibir_simbolo()
       |                           |  dfa.delta("B7") → MensajeProtocolo
       |<-- "202:GOL\n" (TCP) -----|  enviar_respuesta()
```

Una sola conexión TCP persistente dura toda la partida (5 tiros). Los códigos `404:INVALIDO` y `409:REPETIDO` **no consumen** el contador de tiros en ninguno de los dos lados.

### Jerarquía de clases y dónde buscar cada responsabilidad

```
core/protocolo.py   → CodigoRespuesta (IntEnum), MensajeProtocolo (dataclass frozen),
                       Protocolo (constantes + validadores estáticos)

core/automata.py    → DFABase (ABC, contrato formal M=(Q,Σ,δ,q₀,F))
                       └── PorteroDFA (implementación concreta, estado privado con __)

core/tablero.py     → CeldaEstado (Enum), Tablero (cuadrícula 4×8, renderizado)

core/red.py         → ConexionBase (ABC, ISP: solo iniciar/cerrar)
                       ├── ServidorTCP  (bind/accept/recibir_simbolo/enviar_respuesta)
                       ├── ClienteTCP   (connect/enviar_simbolo/recibir_respuesta)
                       └── JugadorBase  (ABC, bucle ejecutar_juego() compartido)

fsm_server_portero.py → Portero(JugadorBase) + main()
fsm_client_pateador.py → Pateador(JugadorBase) + main()
```

### DFA del portero

- **Estados Q**: `q0` (inicio) → `q1` (0 goles) → `q2` (1 gol) → `q3` (2 goles) → `q4` (3 goles, derrota, absorbente)
- **Importante**: `δ(q0, x) → q1` para **todo** x ∈ Σ — el primer tiro siempre avanza a `q1` sin importar si fue gol o tapo. Por esto, `Portero.procesar_tiro()` combina `dfa.en_estado_final()` **y** `self._goles >= GOLES_PARA_GANAR` para detectar derrota; no basta solo con el estado del DFA.
- El estado interno (`__estado_actual`, `__posiciones_portero`, `__ataques_recibidos`) es privado con name-mangling `__`.

### Polimorfismo clave

`JugadorBase.procesar_tiro() -> tuple[bool, bool]` es el método polimórfico central:
- `Portero`: recibe símbolo del socket → aplica `dfa.delta()` → envía respuesta
- `Pateador`: pide coordenada por `input()` → envía al socket → recibe y muestra respuesta
- Retorna `(continuar_juego, tiro_fue_valido)`. Si `tiro_fue_valido=False` (404/409), `ejecutar_juego()` no incrementa `_tiros`.

### Inyección de dependencias (Composition Root)

Cada `main()` construye todos los objetos concretos y los inyecta. Ni `Portero` ni `Pateador` instancian sus dependencias internamente. Para extender el portero (ej. estrategia adaptativa), crear una nueva subclase de `DFABase` e inyectarla en `main()` sin tocar `Portero`.