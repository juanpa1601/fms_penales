/**
 * Cliente web FSM Penales — WebSocket con el servidor FastAPI.
 */

const FILAS = ["A", "B", "C", "D"];
const COLS = ["1", "2", "3", "4", "5", "6", "7", "8"];
const NUM_DEFENSA = 12;

let ws = null;
let rol = null;
let codigoSala = null;
let fase = null;
let defensaSeleccion = new Set();
let ultimoTiroAnim = null;

const $ = (id) => document.getElementById(id);

const pantallaInicio = $("pantalla-inicio");
const pantallaJuego = $("pantalla-juego");
const formUnirse = $("form-unirse");
const msgConexion = $("msg-conexion");
const cuadricula = $("cuadricula");
const overlayFin = $("overlay-fin");

function wsUrl() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${location.host}/ws`;
}

function mostrarMsg(texto, tipo = "error") {
  msgConexion.textContent = texto;
  msgConexion.className = `msg ${tipo}`;
  msgConexion.classList.remove("estado-oculto");
}

function conectar() {
  return new Promise((resolve, reject) => {
    ws = new WebSocket(wsUrl());
    ws.onopen = () => resolve();
    ws.onerror = () => reject(new Error("No se pudo conectar al servidor."));
    ws.onmessage = (ev) => manejarMensaje(JSON.parse(ev.data));
    ws.onclose = () => {
      if (rol) {
        $("mensaje-estado").textContent = "Conexión cerrada.";
      }
    };
  });
}

function enviar(payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
  }
}

function irAJuego() {
  pantallaInicio.classList.add("oculto");
  pantallaJuego.classList.remove("oculto");
  construirCuadricula();
}

function construirCuadricula() {
  cuadricula.innerHTML = "";
  cuadricula.appendChild(document.createElement("div"));

  for (const c of COLS) {
    const el = document.createElement("div");
    el.className = "celda-etiq-col";
    el.textContent = c;
    cuadricula.appendChild(el);
  }

  for (const fila of FILAS) {
    const etiqueta = document.createElement("div");
    etiqueta.className = "celda-etiq-fila";
    etiqueta.textContent = fila;
    cuadricula.appendChild(etiqueta);

    for (const col of COLS) {
      const coord = `${fila}${col}`;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "celda";
      btn.dataset.coord = coord;
      btn.setAttribute("aria-label", coord);
      btn.addEventListener("click", () => onCeldaClick(coord, btn));
      cuadricula.appendChild(btn);
    }
  }
}

function onCeldaClick(coord, btn) {
  if (rol === "portero" && (fase === "configurando" || fase === "esperando_pateador")) {
    if (defensaSeleccion.has(coord)) {
      defensaSeleccion.delete(coord);
      btn.classList.remove("seleccion-defensa");
    } else if (defensaSeleccion.size < NUM_DEFENSA) {
      defensaSeleccion.add(coord);
      btn.classList.add("seleccion-defensa");
    }
    actualizarContadorDefensa();
    return;
  }

  if (rol === "pateador" && fase === "en_juego") {
    if (btn.classList.contains("gol") || btn.classList.contains("tapo")) {
      return;
    }
    enviar({ tipo: "disparar", coord });
    deshabilitarDisparo(true);
  }
}

function actualizarContadorDefensa() {
  const n = defensaSeleccion.size;
  $("contador-defensa").textContent = `${n} / ${NUM_DEFENSA}`;
  $("btn-confirmar-defensa").disabled = n !== NUM_DEFENSA;
}

function deshabilitarDisparo(val) {
  cuadricula.querySelectorAll(".celda.interactiva").forEach((c) => {
    c.disabled = val;
  });
}

function aplicarEstado(data) {
  if (data.codigo) {
    codigoSala = data.codigo;
    $("codigo-sala").textContent = codigoSala;
  }
  fase = data.fase;
  $("stat-goles").textContent = String(data.goles ?? 0);
  $("stat-tapadas").textContent = String(data.tapadas ?? 0);
  $("stat-tiros").textContent = `${data.tiros ?? 0}/${data.max_tiros ?? 5}`;

  if (data.estado_dfa) {
    $("panel-dfa").classList.remove("oculto");
    $("estado-dfa").textContent = data.estado_dfa;
  }

  actualizarMensajeEstado(data);
  pintarCeldas(data.celdas || {});
  actualizarModoInteraccion(data);

  if (data.tipo === "tiro") {
    animarUltimoTiro(data.coord, data.etiqueta);
    if (rol === "pateador" && fase === "en_juego") {
      deshabilitarDisparo(false);
    }
  }

  if (data.tipo === "fin" || data.ganador) {
    mostrarFin(data);
  }
}

function actualizarMensajeEstado(data) {
  const msg = $("mensaje-estado");
  switch (data.fase) {
    case "configurando":
      msg.textContent =
        rol === "portero"
          ? "Elige 12 casillas y confirma la defensa."
          : "Esperando al portero…";
      break;
    case "esperando_pateador":
      msg.textContent =
        rol === "portero"
          ? "Comparte el código. Esperando pateador…"
          : "Conectado. Esperando inicio…";
      break;
    case "en_juego":
      msg.textContent =
        rol === "pateador"
          ? "Haz clic en una casilla para disparar."
          : "Defendiendo. El pateador dispara…";
      break;
    case "fin":
      msg.textContent = "Partida terminada.";
      break;
    default:
      msg.textContent = "";
  }
}

function pintarCeldas(celdas) {
  cuadricula.querySelectorAll(".celda").forEach((btn) => {
    const coord = btn.dataset.coord;
    const estado = celdas[coord] || "libre";
    btn.classList.remove(
      "libre",
      "portero",
      "gol",
      "tapo",
      "seleccion-defensa",
      "interactiva"
    );
    if (estado !== "libre") {
      btn.classList.add(estado);
    }
    if (
      rol === "portero" &&
      (fase === "configurando" || fase === "esperando_pateador") &&
      defensaSeleccion.has(coord) &&
      estado === "libre"
    ) {
      btn.classList.add("seleccion-defensa");
    }
  });
}

function actualizarModoInteraccion(data) {
  const accPortero = $("acciones-portero");
  const leyenda = $("leyenda-celdas");

  if (rol === "portero") {
    const config =
      data.fase === "configurando" || data.fase === "esperando_pateador";
    accPortero.classList.toggle("oculto", !config);
    if (config) {
      if (data.posiciones_portero?.length === NUM_DEFENSA) {
        defensaSeleccion = new Set(data.posiciones_portero);
        actualizarContadorDefensa();
        $("btn-confirmar-defensa").disabled = true;
      }
      cuadricula.querySelectorAll(".celda").forEach((c) => {
        c.classList.add("interactiva");
        c.disabled = false;
      });
      leyenda.textContent = "Clic para marcar o quitar posiciones de defensa.";
    } else {
      cuadricula.querySelectorAll(".celda").forEach((c) => {
        c.classList.remove("interactiva");
        c.disabled = true;
      });
      leyenda.textContent = "P = defensa · T = tapada · G = gol";
    }
  } else if (rol === "pateador") {
    accPortero.classList.add("oculto");
    const puede =
      data.fase === "en_juego" &&
      (data.tiros ?? 0) < (data.max_tiros ?? 5) &&
      (data.goles ?? 0) < (data.goles_para_ganar ?? 3);
    cuadricula.querySelectorAll(".celda").forEach((c) => {
      const ya =
        c.classList.contains("gol") || c.classList.contains("tapo");
      c.classList.toggle("interactiva", puede && !ya);
      c.disabled = !puede || ya;
    });
    leyenda.textContent = puede
      ? "Clic en una casilla libre para disparar."
      : "Esperando…";
  }
}

function animarUltimoTiro(coord, etiqueta) {
  if (ultimoTiroAnim === coord) return;
  ultimoTiroAnim = coord;
  const btn = cuadricula.querySelector(`[data-coord="${coord}"]`);
  if (!btn) return;
  if (etiqueta === "GOL") {
    flashToast("¡GOL!", "ok");
  } else if (etiqueta === "TAPO") {
    flashToast("Tapada", "error");
  } else if (etiqueta === "INVALIDO") {
    flashToast("Coordenada inválida (no cuenta)", "error");
    if (rol === "pateador") deshabilitarDisparo(false);
  } else if (etiqueta === "REPETIDO") {
    flashToast("Coordenada repetida (no cuenta)", "error");
    if (rol === "pateador") deshabilitarDisparo(false);
  }
}

function flashToast(texto, tipo) {
  const prev = document.querySelector(".toast-flash");
  if (prev) prev.remove();
  const t = document.createElement("div");
  t.className = `msg toast-flash ${tipo}`;
  t.textContent = texto;
  t.style.cssText =
    "position:fixed;top:1rem;left:50%;transform:translateX(-50%);z-index:200;padding:0.75rem 1.5rem;";
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 1800);
}

function mostrarFin(data) {
  const ganoPateador = data.ganador === "pateador";
  let titulo, texto;
  if (rol === "pateador") {
    titulo = ganoPateador ? "¡Victoria!" : "Derrota";
    texto = ganoPateador
      ? `Anotaste ${data.goles} goles en ${data.tiros} tiros.`
      : `Solo ${data.goles} goles en ${data.tiros} tiros. El portero ganó.`;
  } else {
    titulo = ganoPateador ? "Derrota" : "¡Victoria!";
    texto = ganoPateador
      ? `Concediste ${data.goles} goles en ${data.tiros} tiros.`
      : `Solo ${data.goles} goles concedidos en ${data.tiros} tiros.`;
  }
  $("titulo-fin").textContent = titulo;
  $("texto-fin").textContent = texto;
  overlayFin.classList.remove("oculto");
}

function manejarMensaje(data) {
  switch (data.tipo) {
    case "sala_creada":
      codigoSala = data.codigo;
      rol = data.rol;
      $("rol-texto").textContent = "Portero";
      $("panel-dfa").classList.remove("oculto");
      irAJuego();
      break;

    case "unido":
      codigoSala = data.codigo;
      rol = data.rol;
      $("rol-texto").textContent = "Pateador";
      $("panel-dfa").classList.add("oculto");
      irAJuego();
      break;

    case "estado":
    case "tiro":
    case "fin":
      aplicarEstado(data);
      break;

    case "pateador_conectado":
      $("mensaje-estado").textContent = "¡Pateador conectado!";
      break;

    case "partida_iniciada":
      $("mensaje-estado").textContent = "¡Comienza el shootout!";
      fase = "en_juego";
      break;

    case "defensa_configurada":
      $("btn-confirmar-defensa").disabled = true;
      cuadricula.querySelectorAll(".celda").forEach((c) => {
        c.classList.remove("interactiva", "seleccion-defensa");
        c.disabled = true;
      });
      break;

    case "error":
      if (!rol) {
        mostrarMsg(data.mensaje, "error");
      } else {
        flashToast(data.mensaje, "error");
        if (rol === "pateador" && fase === "en_juego") {
          deshabilitarDisparo(false);
        }
      }
      break;

    default:
      break;
  }
}

async function iniciarPortero() {
  mostrarMsg("Conectando…", "ok");
  try {
    await conectar();
    enviar({ tipo: "crear_sala" });
  } catch (e) {
    mostrarMsg(e.message, "error");
  }
}

async function iniciarPateador(codigo) {
  const c = (codigo || $("inp-codigo").value).trim().toUpperCase();
  if (c.length < 4) {
    mostrarMsg("Ingresa el código de sala.", "error");
    return;
  }
  mostrarMsg("Conectando…", "ok");
  try {
    await conectar();
    enviar({ tipo: "unirse", codigo: c });
  } catch (e) {
    mostrarMsg(e.message, "error");
  }
}

function resetApp() {
  ws?.close();
  ws = null;
  rol = null;
  codigoSala = null;
  fase = null;
  defensaSeleccion = new Set();
  overlayFin.classList.add("oculto");
  pantallaJuego.classList.add("oculto");
  pantallaInicio.classList.remove("oculto");
  formUnirse.classList.add("oculto");
  msgConexion.classList.add("estado-oculto");
  location.hash = "";
}

$("btn-portero").addEventListener("click", () => {
  formUnirse.classList.add("oculto");
  iniciarPortero();
});

$("btn-pateador").addEventListener("click", () => {
  formUnirse.classList.remove("oculto");
  $("inp-codigo").focus();
});

$("btn-unirse").addEventListener("click", () => iniciarPateador());

$("inp-codigo").addEventListener("keydown", (e) => {
  if (e.key === "Enter") iniciarPateador();
});

$("btn-confirmar-defensa").addEventListener("click", () => {
  enviar({
    tipo: "configurar_defensa",
    posiciones: [...defensaSeleccion],
  });
});

$("btn-copiar").addEventListener("click", async () => {
  if (!codigoSala) return;
  try {
    await navigator.clipboard.writeText(codigoSala);
    flashToast("Código copiado", "ok");
  } catch {
    flashToast(codigoSala, "ok");
  }
});

$("btn-nueva-partida").addEventListener("click", resetApp);

const params = new URLSearchParams(location.search);
const codigoUrl = params.get("codigo");
if (codigoUrl) {
  formUnirse.classList.remove("oculto");
  $("inp-codigo").value = codigoUrl.toUpperCase();
  if (params.get("rol") === "pateador") {
    iniciarPateador(codigoUrl);
  }
}
