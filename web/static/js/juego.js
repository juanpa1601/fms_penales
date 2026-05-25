/**
 * Cliente web FSM Penales — UI en el navegador, juego por TCP (host/puerto).
 * Mismo protocolo que fsm_* / tui_* para interoperar entre equipos.
 */

const FILAS = ["A", "B", "C", "D"];
const COLS = ["1", "2", "3", "4", "5", "6", "7", "8"];
const NUM_DEFENSA = 12;
const PUERTO_DEFAULT = 5000;

let ws = null;
let rol = null;
let fase = null;
let defensaSeleccion = new Set();
let ultimoTiroAnim = null;
let conexionTexto = "";
let servidorIniciado = false;

const $ = (id) => document.getElementById(id);
const msgConexion = $("msg-conexion");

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
    ws.onerror = () => reject(new Error("No se pudo conectar a la interfaz web."));
    ws.onmessage = (ev) => manejarMensaje(JSON.parse(ev.data));
    ws.onclose = () => {
      if (rol) $("mensaje-estado").textContent = "Conexión cerrada.";
    };
  });
}

function enviar(payload) {
  if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(payload));
}

function irAJuego(rolElegido) {
  rol = rolElegido;
  $("rol-texto").textContent = rol === "portero" ? "Portero (servidor TCP)" : "Pateador (cliente TCP)";
  $("panel-dfa").classList.toggle("oculto", rol !== "portero");
  $("acciones-portero").classList.toggle("oculto", rol !== "portero");
  $("pantalla-inicio").classList.add("oculto");
  $("pantalla-juego").classList.remove("oculto");
  construirCuadricula();
  if (rol === "portero") {
    fase = "configurando";
    $("mensaje-estado").textContent = "Elige 12 casillas y el puerto TCP.";
    $("leyenda-celdas").textContent = "Clic para marcar defensa.";
    habilitarSeleccionDefensa(true);
  } else {
    fase = "conectando";
    $("mensaje-estado").textContent = "Conectando al portero por TCP…";
  }
}

function construirCuadricula() {
  const cuadricula = $("cuadricula");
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
  if (rol === "portero" && fase === "configurando" && !servidorIniciado) {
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
    if (btn.classList.contains("gol") || btn.classList.contains("tapo")) return;
    enviar({ tipo: "disparar", coord });
    deshabilitarDisparo(true);
  }
}

function habilitarSeleccionDefensa(on) {
  $("cuadricula").querySelectorAll(".celda").forEach((c) => {
    c.classList.toggle("interactiva", on);
    c.disabled = !on;
  });
}

function actualizarContadorDefensa() {
  const n = defensaSeleccion.size;
  $("contador-defensa").textContent = `${n} / ${NUM_DEFENSA}`;
  $("btn-iniciar-tcp").disabled = n !== NUM_DEFENSA || servidorIniciado;
}

function deshabilitarDisparo(val) {
  $("cuadricula").querySelectorAll(".celda.interactiva").forEach((c) => {
    c.disabled = val;
  });
}

function actualizarPanelConexion(data) {
  const texto = $("texto-conexion");
  const lista = $("lista-ips");
  const btnCopiar = $("btn-copiar");

  if (rol === "portero" && data.puerto) {
    const ips = data.ips || [];
    conexionTexto = ips.length
      ? ips.map((ip) => `${ip}:${data.puerto}`).join("  ·  ")
      : `0.0.0.0:${data.puerto}`;
    texto.textContent = `Escuchando en puerto ${data.puerto}`;
    lista.innerHTML = "";
    if (ips.length) {
      lista.classList.remove("oculto");
      ips.forEach((ip) => {
        const li = document.createElement("li");
        li.textContent = `Pateador conecta a: ${ip}:${data.puerto}`;
        lista.appendChild(li);
      });
    } else {
      lista.classList.add("oculto");
    }
    btnCopiar.classList.remove("oculto");
  } else if (rol === "pateador" && data.host) {
    conexionTexto = `${data.host}:${data.puerto || PUERTO_DEFAULT}`;
    texto.textContent = conexionTexto;
    lista.classList.add("oculto");
    btnCopiar.classList.remove("oculto");
  }
}

function aplicarEstado(data) {
  if (data.fase) fase = data.fase;
  $("stat-goles").textContent = String(data.goles ?? 0);
  $("stat-tapadas").textContent = String(data.tapadas ?? 0);
  $("stat-tiros").textContent = `${data.tiros ?? 0}/${data.max_tiros ?? 5}`;
  if (data.estado_dfa) $("estado-dfa").textContent = data.estado_dfa;
  if (data.host || data.puerto || data.ips) actualizarPanelConexion(data);
  actualizarMensajeEstado(data);
  pintarCeldas(data.celdas || {});
  actualizarModoInteraccion(data);
  if (data.tipo === "tiro") {
    animarUltimoTiro(data.coord, data.etiqueta);
    if (rol === "pateador" && fase === "en_juego") deshabilitarDisparo(false);
  }
  if (data.tipo === "fin" || data.ganador) mostrarFin(data);
}

function actualizarMensajeEstado(data) {
  const msg = $("mensaje-estado");
  if (data.mensaje) {
    msg.textContent = data.mensaje;
    return;
  }
  switch (fase) {
    case "configurando":
      msg.textContent = "Elige 12 casillas y pulsa «Iniciar servidor TCP».";
      break;
    case "esperando_pateador":
      msg.textContent = "Servidor TCP activo. Esperando al pateador…";
      break;
    case "en_juego":
      msg.textContent =
        rol === "pateador"
          ? "Clic en una casilla para disparar (protocolo TCP)."
          : "Defendiendo — el pateador dispara por TCP.";
      break;
    case "fin":
      msg.textContent = "Partida terminada.";
      break;
    default:
      break;
  }
}

function pintarCeldas(celdas) {
  $("cuadricula").querySelectorAll(".celda").forEach((btn) => {
    const coord = btn.dataset.coord;
    const estado = celdas[coord] || "libre";
    btn.classList.remove("libre", "portero", "gol", "tapo", "seleccion-defensa", "interactiva");
    if (estado !== "libre") btn.classList.add(estado);
    if (
      rol === "portero" &&
      fase === "configurando" &&
      !servidorIniciado &&
      defensaSeleccion.has(coord)
    ) {
      btn.classList.add("seleccion-defensa");
    }
  });
}

function actualizarModoInteraccion(data) {
  if (rol === "portero") {
    const config = fase === "configurando" && !servidorIniciado;
    habilitarSeleccionDefensa(config);
    if (!config) {
      $("leyenda-celdas").textContent = "P = defensa · T = tapada · G = gol";
    }
  } else if (rol === "pateador") {
    const puede =
      fase === "en_juego" &&
      (data.tiros ?? 0) < (data.max_tiros ?? 5) &&
      (data.goles ?? 0) < (data.goles_para_ganar ?? 3);
    $("cuadricula").querySelectorAll(".celda").forEach((c) => {
      const ya = c.classList.contains("gol") || c.classList.contains("tapo");
      c.classList.toggle("interactiva", puede && !ya);
      c.disabled = !puede || ya;
    });
    $("leyenda-celdas").textContent = puede
      ? "Clic para disparar (se envía por TCP al portero)."
      : "Esperando…";
  }
}

function animarUltimoTiro(coord, etiqueta) {
  if (ultimoTiroAnim === coord) return;
  ultimoTiroAnim = coord;
  if (etiqueta === "GOL") flashToast("¡GOL!", "ok");
  else if (etiqueta === "TAPO") flashToast("Tapada", "error");
  else if (etiqueta === "INVALIDO") {
    flashToast("404 — inválido (no cuenta)", "error");
    if (rol === "pateador") deshabilitarDisparo(false);
  } else if (etiqueta === "REPETIDO") {
    flashToast("409 — repetido (no cuenta)", "error");
    if (rol === "pateador") deshabilitarDisparo(false);
  }
}

function flashToast(texto, tipo) {
  document.querySelector(".toast-flash")?.remove();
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
      ? `${data.goles} goles en ${data.tiros} tiros.`
      : `Solo ${data.goles} goles — ganó el portero.`;
  } else {
    titulo = ganoPateador ? "Derrota" : "¡Victoria!";
    texto = ganoPateador
      ? `${data.goles} goles concedidos en ${data.tiros} tiros.`
      : `Solo ${data.goles} goles concedidos.`;
  }
  $("titulo-fin").textContent = titulo;
  $("texto-fin").textContent = texto;
  $("overlay-fin").classList.remove("oculto");
}

function manejarMensaje(data) {
  switch (data.tipo) {
    case "rol_asignado":
      break;
    case "tcp_escuchando":
      servidorIniciado = true;
      $("btn-iniciar-tcp").disabled = true;
      $("inp-puerto-portero").disabled = true;
      habilitarSeleccionDefensa(false);
      aplicarEstado(data);
      break;
    case "tcp_conectado":
      fase = "en_juego";
      aplicarEstado(data);
      break;
    case "estado":
    case "tiro":
    case "fin":
      aplicarEstado(data);
      break;
    case "error":
      if (!rol) mostrarMsg(data.mensaje, "error");
      else {
        flashToast(data.mensaje, "error");
        if (rol === "pateador" && fase === "en_juego") deshabilitarDisparo(false);
      }
      break;
    default:
      break;
  }
}

async function entrarComoPortero() {
  mostrarMsg("Cargando interfaz…", "ok");
  try {
    await conectar();
    irAJuego("portero");
  } catch (e) {
    mostrarMsg(e.message, "error");
  }
}

async function conectarComoPateador() {
  const host = $("inp-host").value.trim() || "localhost";
  const puerto = parseInt($("inp-puerto-pateador").value, 10) || PUERTO_DEFAULT;
  mostrarMsg("Conectando…", "ok");
  try {
    await conectar();
    irAJuego("pateador");
    enviar({ tipo: "conectar_portero", host, puerto });
  } catch (e) {
    mostrarMsg(e.message, "error");
  }
}

function iniciarServidorTCP() {
  const puerto = parseInt($("inp-puerto-portero").value, 10) || PUERTO_DEFAULT;
  enviar({
    tipo: "iniciar_portero",
    posiciones: [...defensaSeleccion],
    puerto,
  });
}

function resetApp() {
  ws?.close();
  ws = null;
  rol = null;
  fase = null;
  defensaSeleccion = new Set();
  servidorIniciado = false;
  conexionTexto = "";
  $("overlay-fin").classList.add("oculto");
  $("pantalla-juego").classList.add("oculto");
  $("pantalla-inicio").classList.remove("oculto");
  $("form-pateador").classList.add("oculto");
  $("msg-conexion").classList.add("estado-oculto");
}

$("btn-portero").addEventListener("click", () => {
  $("form-pateador").classList.add("oculto");
  entrarComoPortero();
});

$("btn-pateador").addEventListener("click", () => {
  $("form-pateador").classList.remove("oculto");
  $("inp-host").focus();
});

$("btn-conectar-tcp").addEventListener("click", () => conectarComoPateador());
$("inp-host").addEventListener("keydown", (e) => {
  if (e.key === "Enter") conectarComoPateador();
});

$("btn-iniciar-tcp").addEventListener("click", () => iniciarServidorTCP());

$("btn-copiar").addEventListener("click", async () => {
  if (!conexionTexto) return;
  try {
    await navigator.clipboard.writeText(conexionTexto);
    flashToast("Copiado", "ok");
  } catch {
    flashToast(conexionTexto, "ok");
  }
});

$("btn-nueva-partida").addEventListener("click", resetApp);

const params = new URLSearchParams(location.search);
const hostUrl = params.get("host");
if (hostUrl) {
  $("form-pateador").classList.remove("oculto");
  $("inp-host").value = hostUrl;
  if (params.get("puerto")) $("inp-puerto-pateador").value = params.get("puerto");
  if (params.get("rol") === "pateador") conectarComoPateador();
}
