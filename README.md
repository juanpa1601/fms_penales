# FSM Penales

Simulación de un shootout de penales jugado entre **dos computadoras** a través de una conexión TCP. Un jugador hace de **portero** (servidor) y el otro de **pateador** (cliente). La defensa del portero está modelada como un **Autómata Finito Determinista (DFA)** formal.

Disponible en **modo web** (recomendado), interfaz de texto interactiva (TUI con Textual) y modo consola clásico (CLI).

**Tecnologías:** Python 3.10+, sockets TCP (biblioteca estándar), FastAPI + WebSocket, Uvicorn, Textual, pytest.

**Contexto:** proyecto académico en equipo para demostrar de forma teórico-práctica el uso de autómatas finitos deterministas.

---

## Índice

1. [Requisitos](#requisitos)
2. [Instalación](#instalación)
3. [Cómo jugar](#cómo-jugar)
4. [Reglas del juego](#reglas-del-juego)
5. [Cómo funciona el DFA](#cómo-funciona-el-dfa)
6. [Arquitectura del código](#arquitectura-del-código)
7. [Tests](#tests)

---

## Requisitos

- Python 3.10 o superior
- Modo web: `fastapi` y `uvicorn` (incluidos en `requirements.txt`)
- Modo TUI: además `textual`
- Modo CLI: solo biblioteca estándar de Python (sin `pip install` de extras)

---

## Instalación

```bash
# 1. Clonar o descargar el proyecto
cd fms_penales

# 2. Crear el entorno virtual
python -m venv venv

# 3. Activar el entorno virtual
#    Windows:
.\venv\Scripts\Activate.ps1
#    Linux / macOS:
source venv/bin/activate

# 4. Instalar dependencias
pip install -r requirements.txt
```

---

## Cómo jugar

### Modo Web — navegador (recomendado)

Cada equipo ejecuta **su propio** `python web_main.py` (interfaz en el puerto 8000).
El **juego entre equipos** usa el mismo **TCP** que el modo CLI (`fsm_*`): puerto **5000** por defecto.

```bash
python web_main.py
# Abrir http://127.0.0.1:8000  (no usar 0.0.0.0 en el navegador)
```

| Rol | Pasos |
|-----|--------|
| **Portero (equipo A)** | «Portero» → 12 casillas → puerto TCP (ej. 5000) → «Iniciar servidor TCP» → compartir **IP:puerto** con el rival |
| **Pateador (equipo B)** | «Pateador» → host = IP del PC del portero, puerto = 5000 → «Conectar por TCP» → disparar en la cuadrícula |

**Interoperabilidad:** el pateador web de un equipo puede jugar contra el portero CLI/TUI/web de otro, si respetan el protocolo (`B7\n` → `202:GOL\n`).

Enlace rápido pateador: `http://localhost:8000/?rol=pateador&host=192.168.1.10&puerto=5000`

### Modo TUI — dos terminales

```bash
# Terminal 1: jugador que hace de portero
python tui_server_portero.py

# Terminal 2: jugador que hace de pateador
python tui_client_pateador.py
```

### Modo CLI — consola clásica

```bash
# Terminal 1
python fsm_server_portero.py

# Terminal 2
python fsm_client_pateador.py
```

### Jugar entre distintos equipos

El servidor escucha en `0.0.0.0` (todas las interfaces de red), por lo que acepta conexiones tanto locales como remotas.

| Escenario | Qué pone el pateador como host |
|---|---|
| Misma máquina | `localhost` |
| Misma red local (Wi-Fi / LAN) | IP local del servidor (ej. `192.168.1.10`) |
| Redes distintas (internet) | IP pública del servidor + port forwarding en el puerto 5000, o una VPN como [Tailscale](https://tailscale.com) |

Para conocer la IP local del servidor:

```bash
# Windows
ipconfig

# Linux / macOS
ip a
```

---

## Reglas del juego

- La portería es una cuadrícula de **4 filas × 8 columnas** (coordenadas `A1`–`D8`, 32 posiciones en total).
- El **portero** elige **12 posiciones** que cubre antes de que empiece el partido. El pateador no las ve.
- El **pateador** dispara hasta **5 veces** ingresando una coordenada (ej. `B7`).
- **Gana el pateador** si convierte **3 o más goles** antes de agotar los 5 tiros.
- **Gana el portero** si el pateador termina los 5 tiros con **2 goles o menos**.

### Códigos de respuesta del servidor

| Código | Significado | ¿Cuenta como tiro? |
|---|---|---|
| `200 TAPO` | La coordenada estaba cubierta por el portero | Sí |
| `202 GOL` | La coordenada estaba libre — entró | Sí |
| `404 INVALIDO` | Coordenada fuera del rango A1–D8 | No — se puede reintentar |
| `409 REPETIDO` | Esa coordenada ya fue disparada antes | No — se puede reintentar |

---

## Cómo funciona el DFA

La lógica de defensa del portero está implementada como un **Autómata Finito Determinista** M = (Q, Σ, δ, q₀, F):

| Componente | Valor |
|---|---|
| **Q** — estados | `{q0, q1, q2, q3, q4}` |
| **Σ** — alfabeto | Las 32 coordenadas válidas (`A1`–`D8`) |
| **q₀** — estado inicial | `q0` |
| **F** — estados de aceptación | `{q4}` (derrota del portero) |

### Función de transición δ

Los estados representan la cantidad de goles concedidos. `q4` es un estado **absorbente**: una vez alcanzado, ningún tiro lo cambia.

```
Estado   Tiro a posición LIBRE (gol)   Tiro a posición cubierta (tapo)
──────   ────────────────────────────   ───────────────────────────────
  q0     → q1                          → q1   ← primer tiro siempre avanza
  q1     → q2                          → q1
  q2     → q3                          → q2
  q3     → q4  ✗ derrota               → q3
  q4     → q4  (absorbente)            → q4  (absorbente)
```

> **Peculiaridad importante**: `δ(q0, x) → q1` para **todo** x ∈ Σ. El primer tiro siempre avanza el DFA a `q1` sin importar si fue gol o tapada. Por eso el portero combina el estado del DFA **y** un contador independiente de goles para detectar la derrota.

Los códigos `404` y `409` **no modifican el estado** ni el historial del autómata.

---

## Arquitectura del código

```
fms_penales/
│
├── core/                        # Módulos reutilizables (sin I/O de red)
│   ├── protocolo.py             # Constantes, CodigoRespuesta, MensajeProtocolo
│   ├── automata.py              # DFABase (ABC) + PorteroDFA
│   ├── tablero.py               # CeldaEstado, Tablero (cuadrícula 4×8)
│   └── red.py                   # ConexionBase, ServidorTCP, ClienteTCP, JugadorBase
│
├── web/
│   ├── estado.py                # Contadores y snapshot JSON del tablero
│   ├── tcp_sesion.py            # Puente UI web ↔ protocolo TCP
│   ├── servidor.py              # FastAPI + /ws + /api/info-red
│   └── static/                  # HTML, CSS, JS (portería clickeable)
├── web_main.py                  # Entrada modo web (puerto 8000)
├── tui_server_portero.py        # Servidor con TUI Textual (PorteroApp)
├── tui_client_pateador.py       # Cliente con TUI Textual (PateadorApp)
├── fsm_server_portero.py        # Servidor CLI (Portero)
├── fsm_client_pateador.py       # Cliente CLI (Pateador)
│
├── tests/
│   ├── test_protocolo.py        # 34 tests: alfabeto, validadores, mensajes
│   ├── test_automata.py         # 33 tests: DFA, transiciones, límites
│   └── test_tablero.py          # 29 tests: marcado, renderizado, markup
│
└── requirements.txt
```

### Jerarquía de clases

```
abc.ABC
├── DFABase              (core/automata.py)   — contrato formal del autómata
│   └── PorteroDFA                            — implementación con name-mangling __
│
├── ConexionBase         (core/red.py)        — ISP: solo iniciar() / cerrar()
│   ├── ServidorTCP                           — bind / accept / recibir / enviar
│   └── ClienteTCP                           — connect / enviar / recibir
│
└── JugadorBase          (core/red.py)        — bucle ejecutar_juego() compartido
    ├── Portero          (fsm_server_portero.py)
    └── Pateador         (fsm_client_pateador.py)
```

### Flujo de comunicación

**Web:** el navegador habla con tu `web_main.py` por WebSocket (solo UI). El backend del portero **escucha TCP** y el del pateador **conecta por TCP** al rival — mismo formato que abajo.

**CLI / TUI / web (entre equipos):** texto plano `B7\n` → `202:GOL\n` en el puerto acordado (por defecto **5000**). El portero hace bind en `0.0.0.0`.

Los tiros `404` y `409` no cuentan hacia el límite de 5 tiros.

### Principios de diseño aplicados

| Principio | Cómo se aplica |
|---|---|
| **Encapsulamiento** | Estado del DFA y celdas del tablero son privados con `__` (name-mangling) |
| **Abstracción** | `DFABase`, `ConexionBase` y `JugadorBase` son clases abstractas (ABC) |
| **Herencia** | `ejecutar_juego()` está en `JugadorBase` y es compartido por Portero y Pateador |
| **Polimorfismo** | `procesar_tiro()` tiene la misma firma pero lógica opuesta en cada subclase |
| **SRP** | Cada clase tiene una sola responsabilidad (DFA, red, tablero, protocolo) |
| **OCP** | Para cambiar la estrategia del portero basta crear una nueva subclase de `DFABase` |
| **DIP** | `JugadorBase` depende de `ConexionBase` (abstracción), no de `ServidorTCP` directamente |

---

## Tests

```bash
# Ejecutar todos los tests
pytest tests/ -v

# Solo una categoría
pytest tests/test_automata.py -v
```

Los tests cubren únicamente lógica pura, sin sockets. Son 96 en total y pasan localmente con Python 3.14:

| Archivo | Qué verifica |
|---|---|
| `test_protocolo.py` | Alfabeto de 32 coords, validadores, serialización/deserialización de mensajes |
| `test_automata.py` | Todas las transiciones del DFA, estado absorbente q4, 404/409 sin cambio de estado, `resetear()` |
| `test_tablero.py` | Marcado de celdas, visibilidad del portero (servidor vs. cliente), renderizado ASCII y Rich markup |
