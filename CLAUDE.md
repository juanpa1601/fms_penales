# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Ejecutar el proyecto

### Modo Web (recomendado)

```bash
pip install -r requirements.txt
python web_main.py
```

Abrir `http://127.0.0.1:8000` en el navegador (no `0.0.0.0`). Portero: UI web + servidor TCP en puerto 5000 (configurable). Pateador: UI web + conexión TCP al host/puerto del portero (igual que `fsm_client`). Cada equipo corre su propio `web_main.py`; el juego entre equipos es por TCP, no por códigos de sala.

### Modo TUI (Textual — dos terminales)

```bash
# Requiere: pip install textual

# Terminal 1 — servidor con interfaz gráfica en terminal
python tui_server_portero.py

# Terminal 2 — cliente con interfaz gráfica en terminal
python tui_client_pateador.py
```

### Modo CLI (solo biblioteca estándar)

```bash
# Terminal 1 — servidor
python fsm_server_portero.py

# Terminal 2 — cliente
python fsm_client_pateador.py
```

**Dependencias**: CLI usa solo stdlib de Python 3.10+. TUI requiere `textual` (`pip install textual`).

### Juego entre equipos distintos (red local o internet)

El servidor siempre escucha en `0.0.0.0` (todas las interfaces). El cliente necesita la IP del servidor:
- **Red local**: usar la IP local del servidor (ej. `192.168.1.x`)
- **Internet**: el servidor necesita port forwarding en el puerto 5000, o usar una VPN como Tailscale/ZeroTier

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

fsm_server_portero.py  → Portero(JugadorBase) + main()     (CLI)
fsm_client_pateador.py → Pateador(JugadorBase) + main()     (CLI)
tui_server_portero.py  → PorteroApp(App) + main()           (TUI Textual)
tui_client_pateador.py → PateadorApp(App) + main()          (TUI Textual)

web/estado.py          → EstadoJuego (contadores + tablero)
web/tcp_sesion.py      → SesionPorteroTCP / SesionPateadorTCP (puente UI↔TCP)
web/servidor.py        → FastAPI + /ws + /api/info-red
web_main.py            → uvicorn puerto 8000 (solo interfaz; juego TCP en 5000)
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