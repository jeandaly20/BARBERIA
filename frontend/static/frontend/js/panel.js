// Panel del dueño y de los barberos. Todo lo que se muestra viene de /api/panel/... y de
// /api/citas/...; la API es la que decide qué puede ver y hacer cada uno. Todo texto que viene
// de usuarios se escapa con escapeHtml() antes de mostrarse.
const P = `${API_BASE}/panel`;
const DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];
const DIAS_CORTOS = ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"];
const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const ESTADOS = {
  pendiente_pago: ["Sin pagar", "bg-secondary/20 text-secondary"],
  confirmada: ["Confirmada", "bg-primary/20 text-primary"],
  completada: ["Atendida", "bg-tertiary/20 text-tertiary"],
  no_show: ["No vino", "bg-error-container/50 text-error"],
  cancelada: ["Cancelada", "bg-error-container/50 text-error"],
  expirada: ["Expirada", "bg-error-container/50 text-error"],
};

const METODOS = { efectivo: ["Efectivo", "payments"], transferencia: ["Transferencia", "account_balance"], tarjeta: ["Tarjeta", "credit_card"], otro: ["Otro", "more_horiz"], app: ["App (reserva)", "smartphone"] };
const METODOS_CAJA = ["efectivo", "transferencia", "tarjeta", "otro"];
const LOGO_POR_DEFECTO = "/static/frontend/img/logo.svg";

const estado = {
  resumen: null,
  dia: hoyISO(),
  filtroBarbero: "",
  barberos: [],
  servicios: [],
  productos: [],
  seccionGestion: null,
  periodo: "hoy",
  carrito: [],
  metodo: "efectivo",
  pestanaCaja: "productos",
  diaCaja: hoyISO(),
};

const $ = (id) => document.getElementById(id);
const esDueno = () => estado.resumen && estado.resumen.yo.rol === "propietario";
const money = (n) => `$${parseFloat(n || 0).toFixed(2)}`;

function hoyISO() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function sumarDias(iso, n) {
  const [y, m, d] = iso.split("-").map(Number);
  const f = new Date(y, m - 1, d + n);
  return `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, "0")}-${String(f.getDate()).padStart(2, "0")}`;
}

function fechaLarga(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  const f = new Date(y, m - 1, d);
  const etiqueta = iso === hoyISO() ? "Hoy · " : iso === sumarDias(hoyISO(), 1) ? "Mañana · " : "";
  return `${etiqueta}${DIAS_CORTOS[f.getDay()]} ${d} ${MESES[m - 1]}`;
}

function hora12(hhmm) {
  const [h, m] = hhmm.split(":").map(Number);
  return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h >= 12 ? "PM" : "AM"}`;
}

function aviso(texto, esError = false, id = "panel-aviso") {
  const el = $(id);
  el.textContent = texto;
  el.className = `rounded-lg px-4 py-3 font-body-sm text-body-sm ${
    esError ? "bg-error-container/50 text-on-error-container" : "bg-primary/15 text-primary"
  }`;
  el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  clearTimeout(aviso._t);
  aviso._t = setTimeout(() => el.classList.add("hidden"), 6000);
}

async function api(url, opciones = {}) {
  const r = await apiFetch(url, opciones);
  if (r.status === 401) {
    mostrarLogin();
    throw new Error("Tu sesión terminó. Vuelve a entrar.");
  }
  const data = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw new Error(mensajeDeError(data));
  return data;
}

// ======================================================================= login

function mostrarLogin() {
  ["panel-header", "panel-nav", "vista-panel"].forEach((id) => $(id).classList.add("hidden"));
  $("vista-login").classList.remove("hidden");
  $("vista-login").classList.add("flex");
}

$("form-login").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch(`${API_BASE}/auth/login/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email: $("login-email").value.trim(), password: $("login-pass").value }),
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    aviso(r.status === 429 ? "Demasiados intentos. Espera un minuto." : "Correo o contraseña incorrectos.", true, "login-aviso");
    return;
  }
  setTokens(data);
  $("login-pass").value = "";
  iniciar();
});

$("btn-ir-activar").addEventListener("click", () => {
  $("form-login").classList.add("hidden");
  $("form-activar").classList.remove("hidden");
  $("act-email").value = $("login-email").value;
});
$("btn-volver-login").addEventListener("click", () => {
  $("form-activar").classList.add("hidden");
  $("form-login").classList.remove("hidden");
});
$("btn-pedir-codigo").addEventListener("click", async () => {
  const email = $("act-email").value.trim();
  if (!email) return aviso("Escribe tu correo.", true, "login-aviso");
  const r = await fetch(`${API_BASE}/auth/recuperar/solicitar/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  aviso(r.ok ? "Si el correo está registrado, te llegó un código. Revisa también spam." : "Espera un momento e intenta de nuevo.", !r.ok, "login-aviso");
});
$("form-activar").addEventListener("submit", async (e) => {
  e.preventDefault();
  const r = await fetch(`${API_BASE}/auth/recuperar/confirmar/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email: $("act-email").value.trim(),
      codigo: $("act-codigo").value.trim(),
      nueva_password: $("act-pass").value,
    }),
  });
  const data = await r.json().catch(() => null);
  if (!r.ok) return aviso(mensajeDeError(data), true, "login-aviso");
  aviso("¡Listo! Ya puedes entrar con tu nueva contraseña.", false, "login-aviso");
  $("login-email").value = $("act-email").value;
  $("btn-volver-login").click();
});

$("btn-salir").addEventListener("click", async () => {
  await cerrarSesion();
  mostrarLogin();
});

// ======================================================================= navegación

document.querySelectorAll(".tab-btn").forEach((b) =>
  b.addEventListener("click", () => irATab(b.dataset.tab))
);

const TABS = ["inicio", "agenda", "caja", "clientes", "gestion"];

function irATab(tab, seccion) {
  TABS.forEach((t) => $(`tab-${t}`).classList.toggle("hidden", t !== tab));
  document.querySelectorAll(".tab-btn").forEach((b) => {
    const activa = b.dataset.tab === tab;
    b.classList.toggle("text-primary", activa);
    b.classList.toggle("text-on-surface-variant", !activa);
    if (activa) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  if (seccion !== undefined) estado.seccionGestion = seccion;
  const render = { inicio: renderInicio, agenda: renderAgenda, caja: renderCaja, clientes: renderClientes, gestion: renderGestion }[tab];
  Promise.resolve(render()).catch((err) => aviso(err.message, true));
  window.scrollTo({ top: 0 });
}

// Aplica el color de la marca a todo el panel (botones, brillos, pestañas).
function aplicarColores(colores) {
  if (!colores) return;
  Object.entries(colores).forEach(([k, v]) => document.documentElement.style.setProperty(`--c-${k}`, v));
}

function pintarCabecera() {
  const { yo, barberia } = estado.resumen;
  $("panel-barberia").textContent = barberia.nombre;
  $("panel-yo").textContent = `${yo.nombre} · ${yo.rol === "propietario" ? "Dueño" : "Barbero"}`;
  $("panel-logo").src = barberia.logo_url || LOGO_POR_DEFECTO;
  $("btn-ver-pagina").href = barberia.link_reservas;
  aplicarColores(barberia.colores);
}

// ======================================================================= inicio

async function iniciar() {
  if (!getAccessToken()) return mostrarLogin();
  try {
    estado.resumen = await api(`${P}/resumen/`);
  } catch (err) {
    // 403: la cuenta existe pero no es de ningún equipo.
    clearTokens();
    mostrarLogin();
    aviso(err.message, true, "login-aviso");
    return;
  }
  pintarCabecera();
  ["panel-header", "panel-nav", "vista-panel"].forEach((id) => $(id).classList.remove("hidden"));
  $("vista-login").classList.add("hidden");
  $("vista-login").classList.remove("flex");
  estado.barberos = await api(`${P}/barberos/`);
  irATab("inicio");
}

// ======================================================================= agenda

async function renderAgenda() {
  const cont = $("tab-agenda");
  const n = estado.resumen.numeros;
  const opcionesBarbero = esDueno()
    ? `<select class="panel-input mt-2" id="filtro-barbero" aria-label="Filtrar por barbero">
        <option value="">Todos los barberos</option>
        ${estado.barberos.filter((b) => b.activo).map((b) => `<option value="${b.id}" ${String(b.id) === estado.filtroBarbero ? "selected" : ""}>${escapeHtml(b.nombre)}</option>`).join("")}
      </select>`
    : "";

  cont.innerHTML = `
    <div class="flex items-end justify-between">
      <div>
        <h1 class="font-headline-lg text-headline-lg text-on-surface">Agenda</h1>
        <p class="text-sm text-on-surface-variant">${n.citas_hoy} cita(s) hoy · ${n.citas_semana} esta semana</p>
      </div>
    </div>
    <div class="panel-card">
      <div class="flex items-center justify-between gap-2">
        <button class="btn btn-secundario" id="dia-anterior" aria-label="Día anterior"><span class="material-symbols-outlined">chevron_left</span></button>
        <div class="text-center">
          <p class="font-headline-sm text-headline-sm text-on-surface">${fechaLarga(estado.dia)}</p>
          ${estado.dia !== hoyISO() ? '<button class="text-primary text-[12px] underline" id="ir-hoy">Volver a hoy</button>' : ""}
        </div>
        <button class="btn btn-secundario" id="dia-siguiente" aria-label="Día siguiente"><span class="material-symbols-outlined">chevron_right</span></button>
      </div>
      ${opcionesBarbero}
    </div>
    <div class="space-y-2" id="lista-citas"><p class="text-on-surface-variant text-sm">Cargando…</p></div>`;

  $("dia-anterior").onclick = () => { estado.dia = sumarDias(estado.dia, -1); renderAgenda(); };
  $("dia-siguiente").onclick = () => { estado.dia = sumarDias(estado.dia, 1); renderAgenda(); };
  if ($("ir-hoy")) $("ir-hoy").onclick = () => { estado.dia = hoyISO(); renderAgenda(); };
  if ($("filtro-barbero")) $("filtro-barbero").onchange = (e) => { estado.filtroBarbero = e.target.value; cargarCitasDelDia(); };
  cargarCitasDelDia();
}

function tarjetaNumero(titulo, valor, icono, nota = "") {
  return `<div class="panel-card !p-3">
    <div class="flex items-center gap-1.5 text-on-surface-variant text-[11px] uppercase tracking-wide">
      <span class="w-6 h-6 rounded-lg bg-primary-container/15 flex items-center justify-center"><span class="material-symbols-outlined text-[16px] text-primary">${icono}</span></span>${titulo}
    </div>
    <p class="font-headline-md text-headline-md text-on-surface mt-1.5">${escapeHtml(valor)}</p>
    ${nota ? `<p class="text-[11px] text-on-surface-variant">${nota}</p>` : ""}
  </div>`;
}

async function cargarCitasDelDia() {
  const params = new URLSearchParams({ desde: estado.dia, hasta: estado.dia });
  if (estado.filtroBarbero) params.set("barbero", estado.filtroBarbero);
  const lista = $("lista-citas");
  try {
    const citas = await api(`${API_BASE}/citas/semana/?${params}`);
    if (!citas.length) {
      lista.innerHTML = `<div class="panel-card text-center text-on-surface-variant text-sm">No hay citas este día.</div>`;
      return;
    }
    lista.innerHTML = citas.map(tarjetaCita).join("");
    lista.querySelectorAll("[data-accion]").forEach((b) => b.addEventListener("click", () => accionCita(b)));
  } catch (err) {
    lista.innerHTML = `<div class="panel-card text-error text-sm">${escapeHtml(err.message)}</div>`;
  }
}

function telefonoWhatsapp(tel) {
  let num = String(tel || "").replace(/\D/g, "");
  if (num.startsWith("0")) num = "593" + num.slice(1); // Ecuador
  return num;
}

function tarjetaCita(c) {
  const [texto, clases] = ESTADOS[c.estado] || [c.estado, ""];
  const tel = c.cliente_telefono;
  const botones = [];
  if (c.estado === "confirmada") {
    botones.push(`<button class="btn btn-primario flex-1" data-accion="marcar-completada" data-id="${c.id}"><span class="material-symbols-outlined text-[18px]">check</span>Atendido</button>`);
    botones.push(`<button class="btn btn-secundario flex-1" data-accion="marcar-no-show" data-id="${c.id}">No vino</button>`);
  }
  if ((c.estado === "confirmada" || c.estado === "completada") && !c.saldo_pagado_en_persona && parseFloat(c.precio_total) > parseFloat(c.monto_a_pagar_online)) {
    botones.push(`<button class="btn btn-secundario flex-1" data-accion="confirmar-saldo" data-id="${c.id}">Cobró saldo</button>`);
  }
  if (c.estado === "confirmada" || c.estado === "pendiente_pago") {
    botones.push(`<button class="btn btn-peligro" data-accion="cancelar" data-id="${c.id}" aria-label="Cancelar cita"><span class="material-symbols-outlined text-[18px]">close</span></button>`);
  }
  const saldo = parseFloat(c.precio_total) - parseFloat(c.monto_a_pagar_online);
  return `<div class="panel-card space-y-2">
    <div class="flex items-start justify-between gap-2">
      <div>
        <p class="font-headline-sm text-headline-sm text-on-surface leading-tight">${hora12(c.hora_inicio.slice(0, 5))} <span class="text-on-surface-variant text-sm font-normal">– ${hora12(c.hora_fin.slice(0, 5))}</span></p>
        <p class="text-on-surface font-semibold">${escapeHtml(c.cliente_nombre)}</p>
      </div>
      <span class="chip ${clases}">${texto}</span>
    </div>
    <p class="text-sm text-on-surface-variant">${escapeHtml(c.servicio_nombre)}${esDueno() && c.barbero_nombre ? ` · con ${escapeHtml(c.barbero_nombre)}` : ""}</p>
    ${(c.productos_detalle || []).length ? `<p class="text-sm text-secondary flex items-center gap-1"><span class="material-symbols-outlined text-[16px]">shopping_bag</span>Tener listo: ${c.productos_detalle.map((p) => `${p.cantidad} × ${escapeHtml(p.nombre)}`).join(", ")}</p>` : ""}
    <p class="text-sm text-on-surface-variant">Total ${money(c.precio_total)} · pagó online ${money(c.monto_a_pagar_online)}${saldo > 0 ? ` · ${c.saldo_pagado_en_persona ? "saldo cobrado" : `<strong class="text-secondary">falta ${money(saldo)}</strong>`}` : ""}</p>
    ${tel ? `<div class="flex gap-3 text-sm"><a class="text-primary underline" href="tel:${escapeHtml(tel)}">Llamar</a><a class="text-primary underline" href="https://wa.me/${telefonoWhatsapp(tel)}" target="_blank" rel="noopener">WhatsApp</a></div>` : ""}
    ${botones.length ? `<div class="flex gap-2 pt-1">${botones.join("")}</div>` : ""}
  </div>`;
}

async function accionCita(boton) {
  const { accion, id } = boton.dataset;
  const preguntas = {
    cancelar: "¿Cancelar esta cita? Se le avisará al cliente por correo.",
    "marcar-no-show": "¿Marcar que el cliente no vino? Pierde el depósito.",
  };
  if (preguntas[accion] && !confirm(preguntas[accion])) return;
  boton.disabled = true;
  try {
    await api(`${API_BASE}/citas/${id}/${accion}/`, { method: "POST" });
    estado.resumen = await api(`${P}/resumen/`);
    renderAgenda();
    if (accion === "marcar-completada") aviso("¡Listo! Cita atendida. Si vendiste algún producto, regístralo en Caja.");
  } catch (err) {
    aviso(err.message, true);
    boton.disabled = false;
  }
}

// ======================================================================= clientes

async function renderClientes() {
  $("tab-clientes").innerHTML = `
    <div class="panel-card">
      <label class="panel-label" for="buscar-cliente">Buscar cliente</label>
      <input class="panel-input" id="buscar-cliente" placeholder="Nombre, correo o teléfono" type="search"/>
    </div>
    <div class="space-y-2 mt-space-md" id="lista-clientes"></div>`;
  let t;
  $("buscar-cliente").addEventListener("input", (e) => {
    clearTimeout(t);
    t = setTimeout(() => cargarClientes(e.target.value), 300);
  });
  cargarClientes("");
}

async function cargarClientes(q) {
  const lista = $("lista-clientes");
  try {
    const clientes = await api(`${P}/clientes/?q=${encodeURIComponent(q)}`);
    lista.innerHTML = clientes.length
      ? clientes.map((c) => `
        <div class="panel-card space-y-1">
          <div class="flex justify-between gap-2">
            <p class="text-on-surface font-semibold">${escapeHtml(c.nombre)}</p>
            <span class="text-[12px] text-on-surface-variant">Última: ${escapeHtml(c.ultima || "—")}</span>
          </div>
          <p class="text-sm text-on-surface-variant break-all">${escapeHtml(c.email)}${c.telefono ? ` · ${escapeHtml(c.telefono)}` : ""}</p>
          <p class="text-sm text-on-surface-variant">${c.total} cita(s) · ${c.completadas} atendida(s)${c.no_shows ? ` · <span class="text-error">${c.no_shows} no vino</span>` : ""}</p>
          ${c.telefono ? `<a class="text-primary underline text-sm" href="https://wa.me/${telefonoWhatsapp(c.telefono)}" target="_blank" rel="noopener">Escribir por WhatsApp</a>` : ""}
        </div>`).join("")
      : `<div class="panel-card text-center text-on-surface-variant text-sm">Todavía no hay clientes${q ? " con esa búsqueda" : ""}.</div>`;
  } catch (err) {
    lista.innerHTML = `<div class="panel-card text-error text-sm">${escapeHtml(err.message)}</div>`;
  }
}

// ======================================================================= gestión

function seccionesGestion() {
  // [id, icono, título, descripción]
  const s = [];
  if (esDueno()) {
    s.push(["personalizar", "palette", "Personalizar mi barbería", "Logo, foto de portada, nombre y color"]);
    s.push(["productos", "inventory_2", "Productos e inventario", "Lo que vendes en el local y su stock"]);
    s.push(["servicios", "content_cut", "Servicios y precios", "Cortes, barba, combos"]);
    s.push(["extras", "add_circle", "Extras", "Complementos que suma el cliente"]);
    s.push(["equipo", "groups", "Equipo de barberos", "Agregar, editar o dar de baja"]);
  }
  s.push(["trabajos", "photo_library", esDueno() ? "Fotos de trabajos" : "Mis trabajos", "Sube tus cortes: los clientes los ven al reservar"]);
  s.push(["horario", "schedule", esDueno() ? "Horarios" : "Mi horario", "Días y horas de atención"]);
  s.push(["bloqueos", "event_busy", esDueno() ? "Días libres y bloqueos" : "Mis días libres", "Vacaciones, feriados, permisos"]);
  s.push(["cuenta", "person", "Mi perfil", "Tu foto, especialidad y redes sociales"]);
  if (esDueno()) {
    s.push(["barberia", "storefront", "Datos y reglas", "Teléfono, dirección, cancelaciones"]);
    s.push(["bitacora", "history", "Bitácora de cambios", "Quién hizo qué y cuándo"]);
  }
  return s;
}

function renderGestion() {
  const cont = $("tab-gestion");
  const secciones = seccionesGestion();
  if (!estado.seccionGestion) {
    cont.innerHTML = `
      <h1 class="font-headline-lg text-headline-lg text-on-surface">Más opciones</h1>
      <div class="grid sm:grid-cols-2 gap-2">${secciones.map(([id, icono, titulo, desc]) => `
      <button class="panel-card w-full flex items-center gap-3 text-left active:scale-[.98] transition-transform" data-seccion="${id}">
        <span class="w-11 h-11 rounded-xl bg-primary-container/15 flex items-center justify-center shrink-0"><span class="material-symbols-outlined text-primary">${icono}</span></span>
        <span class="min-w-0 flex-1"><span class="block text-on-surface font-semibold">${titulo}</span><span class="block text-[12px] text-on-surface-variant truncate">${desc}</span></span>
        <span class="material-symbols-outlined text-on-surface-variant">chevron_right</span>
      </button>`).join("")}</div>`;
    cont.querySelectorAll("[data-seccion]").forEach((b) => b.addEventListener("click", () => {
      estado.seccionGestion = b.dataset.seccion;
      renderGestion();
    }));
    return;
  }
  const titulo = (secciones.find((s) => s[0] === estado.seccionGestion) || [])[2] || "";
  cont.innerHTML = `
    <button class="flex items-center gap-1 text-primary font-semibold mb-space-sm" id="volver-gestion"><span class="material-symbols-outlined">arrow_back</span>Más opciones</button>
    <h2 class="font-headline-md text-headline-md text-on-surface mb-space-sm">${titulo}</h2>
    <div class="space-y-space-md" id="contenido-gestion"><p class="text-on-surface-variant text-sm">Cargando…</p></div>`;
  $("volver-gestion").onclick = () => { estado.seccionGestion = null; renderGestion(); };
  const render = {
    horario: renderHorario, bloqueos: renderBloqueos, servicios: () => renderCatalogo("servicios"),
    extras: () => renderCatalogo("extras"), equipo: renderEquipo, barberia: renderAjustes, bitacora: renderBitacora,
    personalizar: renderPersonalizar, productos: () => renderProductos(), cuenta: renderMiCuenta, trabajos: renderTrabajos,
  }[estado.seccionGestion];
  if (!render) { estado.seccionGestion = null; return renderGestion(); }
  render().catch((err) => aviso(err.message, true));
}

// ----------------------------------------------------------------------- horario

async function renderHorario(objetivo) {
  const datos = await api(`${P}/horario/`);
  const miId = estado.resumen.yo.barbero_id;
  const opciones = esDueno()
    ? [["", "Horario del local"]].concat(estado.barberos.filter((b) => b.activo).map((b) => [String(b.id), b.nombre]))
    : miId ? [[String(miId), "Mi horario"]] : [];
  if (!opciones.length) {
    $("contenido-gestion").innerHTML = `<div class="panel-card text-sm text-on-surface-variant">Tu cuenta no tiene perfil de barbero.</div>`;
    return;
  }
  const actual = objetivo !== undefined ? objetivo : opciones[0][0];
  const propio = actual ? datos.barberos[actual] : null;
  const dias = actual ? propio || datos.local : datos.local;
  const heredado = actual && !propio;

  $("contenido-gestion").innerHTML = `
    ${opciones.length > 1 ? `<select class="panel-input" id="horario-de">${opciones.map(([v, t]) => `<option value="${v}" ${v === actual ? "selected" : ""}>${escapeHtml(t)}</option>`).join("")}</select>` : ""}
    ${heredado ? `<p class="text-sm text-on-surface-variant">Usa el horario del local. Si lo cambias aquí, tendrá su propio horario.</p>` : ""}
    <form class="space-y-2" id="form-horario">
      ${[0, 1, 2, 3, 4, 5, 6].map((d) => filaDia(d, dias.find((x) => x.dia_semana === d))).join("")}
      <button class="btn btn-primario w-full" type="submit">Guardar horario</button>
      ${actual && propio ? '<button class="btn btn-secundario w-full" id="usar-local" type="button">Volver a usar el horario del local</button>' : ""}
    </form>`;

  if ($("horario-de")) $("horario-de").onchange = (e) => renderHorario(e.target.value);
  document.querySelectorAll(".dia-abierto").forEach((c) => c.addEventListener("change", () => {
    c.closest(".fila-dia").querySelector(".dia-horas").classList.toggle("hidden", !c.checked);
  }));
  $("form-horario").addEventListener("submit", async (e) => {
    e.preventDefault();
    const dias = [...document.querySelectorAll(".fila-dia")].map((f) => {
      const v = (cls) => f.querySelector(cls).value || null;
      const conAlmuerzo = f.querySelector(".dia-almuerzo").checked;
      return {
        dia_semana: parseInt(f.dataset.dia, 10),
        abierto: f.querySelector(".dia-abierto").checked,
        apertura: v(".dia-apertura") || "09:00",
        cierre: v(".dia-cierre") || "18:00",
        almuerzo_inicio: conAlmuerzo ? v(".dia-alm-ini") : null,
        almuerzo_fin: conAlmuerzo ? v(".dia-alm-fin") : null,
      };
    });
    try {
      await api(`${P}/horario/`, { method: "PUT", body: JSON.stringify({ barbero: actual || null, dias }) });
      aviso("Horario guardado. Los clientes ya ven los turnos nuevos.");
      renderHorario(actual);
    } catch (err) { aviso(err.message, true); }
  });
  if ($("usar-local")) $("usar-local").onclick = async () => {
    await api(`${P}/horario/?barbero=${actual}`, { method: "DELETE" });
    aviso("Ahora usa el horario del local.");
    renderHorario(actual);
  };
}

function filaDia(d, h) {
  h = h || { abierto: false, apertura: "09:00", cierre: "18:00", almuerzo_inicio: null, almuerzo_fin: null };
  const conAlmuerzo = Boolean(h.almuerzo_inicio);
  return `<div class="panel-card !p-3 fila-dia" data-dia="${d}">
    <label class="flex items-center justify-between">
      <span class="text-on-surface font-semibold">${DIAS[d]}</span>
      <span class="flex items-center gap-2 text-sm text-on-surface-variant">Abre <input class="dia-abierto w-5 h-5 accent-primary-container" type="checkbox" ${h.abierto ? "checked" : ""}/></span>
    </label>
    <div class="dia-horas grid grid-cols-2 gap-2 mt-2 ${h.abierto ? "" : "hidden"}">
      <div><span class="panel-label">Desde</span><input class="panel-input dia-apertura" type="time" value="${h.apertura || "09:00"}"/></div>
      <div><span class="panel-label">Hasta</span><input class="panel-input dia-cierre" type="time" value="${h.cierre || "18:00"}"/></div>
      <label class="col-span-2 flex items-center gap-2 text-sm text-on-surface-variant"><input class="dia-almuerzo accent-primary-container" type="checkbox" ${conAlmuerzo ? "checked" : ""}/> Almuerzo</label>
      <div><span class="panel-label">Almuerzo desde</span><input class="panel-input dia-alm-ini" type="time" value="${h.almuerzo_inicio || "13:00"}"/></div>
      <div><span class="panel-label">Almuerzo hasta</span><input class="panel-input dia-alm-fin" type="time" value="${h.almuerzo_fin || "14:00"}"/></div>
    </div>
  </div>`;
}

// ----------------------------------------------------------------------- bloqueos

async function renderBloqueos() {
  const bloqueos = await api(`${P}/bloqueos/`);
  const selectorBarbero = esDueno()
    ? `<div><label class="panel-label" for="bl-barbero">¿Quién?</label><select class="panel-input" id="bl-barbero">
        <option value="">Todo el local (feriado, cierre)</option>
        ${estado.barberos.filter((b) => b.activo).map((b) => `<option value="${b.id}">${escapeHtml(b.nombre)}</option>`).join("")}
      </select></div>`
    : "";
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-bloqueo">
      <p class="text-sm text-on-surface-variant">Bloquea un día completo o unas horas (vacaciones, cita médica, feriado). Los clientes no podrán reservar en ese tiempo.</p>
      ${selectorBarbero}
      <div><label class="panel-label" for="bl-fecha">Fecha</label><input class="panel-input" id="bl-fecha" min="${hoyISO()}" required type="date" value="${hoyISO()}"/></div>
      <label class="flex items-center gap-2 text-sm text-on-surface"><input checked class="accent-primary-container" id="bl-todo" type="checkbox"/> Todo el día</label>
      <div class="grid grid-cols-2 gap-2 hidden" id="bl-horas">
        <div><span class="panel-label">Desde</span><input class="panel-input" id="bl-ini" type="time" value="12:00"/></div>
        <div><span class="panel-label">Hasta</span><input class="panel-input" id="bl-fin" type="time" value="14:00"/></div>
      </div>
      <div><label class="panel-label" for="bl-motivo">Motivo (opcional)</label><input class="panel-input" id="bl-motivo" maxlength="120"/></div>
      <button class="btn btn-primario w-full" type="submit">Bloquear</button>
    </form>
    <div class="space-y-2">
      <p class="panel-label">Próximos bloqueos</p>
      ${bloqueos.length ? bloqueos.map((b) => `
        <div class="panel-card !p-3 flex items-center justify-between gap-2">
          <div class="text-sm">
            <p class="text-on-surface font-semibold">${fechaLarga(b.fecha)} · ${b.hora_inicio ? `${hora12(b.hora_inicio)} – ${hora12(b.hora_fin)}` : "Todo el día"}</p>
            <p class="text-on-surface-variant">${escapeHtml(b.barbero_nombre || "Todo el local")}${b.motivo ? ` · ${escapeHtml(b.motivo)}` : ""}</p>
          </div>
          <button class="btn btn-peligro" data-borrar="${b.id}" aria-label="Quitar bloqueo"><span class="material-symbols-outlined text-[18px]">delete</span></button>
        </div>`).join("") : '<p class="text-sm text-on-surface-variant">No hay bloqueos.</p>'}
    </div>`;

  $("bl-todo").onchange = (e) => $("bl-horas").classList.toggle("hidden", e.target.checked);
  $("form-bloqueo").addEventListener("submit", async (e) => {
    e.preventDefault();
    const todo = $("bl-todo").checked;
    const cuerpo = {
      fecha: $("bl-fecha").value,
      hora_inicio: todo ? null : $("bl-ini").value,
      hora_fin: todo ? null : $("bl-fin").value,
      motivo: $("bl-motivo").value,
    };
    if ($("bl-barbero")) cuerpo.barbero = $("bl-barbero").value || null;
    try {
      const r = await api(`${P}/bloqueos/`, { method: "POST", body: JSON.stringify(cuerpo) });
      aviso(r.citas_en_conflicto
        ? `Bloqueado. Ojo: hay ${r.citas_en_conflicto} cita(s) en ese horario; cancélalas o avisa al cliente desde la Agenda.`
        : "Bloqueado.", Boolean(r.citas_en_conflicto));
      renderBloqueos();
    } catch (err) { aviso(err.message, true); }
  });
  document.querySelectorAll("[data-borrar]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Quitar este bloqueo?")) return;
    try {
      await api(`${P}/bloqueos/${b.dataset.borrar}/`, { method: "DELETE" });
      renderBloqueos();
    } catch (err) { aviso(err.message, true); }
  }));
}

// ----------------------------------------------------------------------- servicios / extras

async function renderCatalogo(tipo, editando = null) {
  const items = await api(`${P}/${tipo}/`);
  if (tipo === "servicios") estado.servicios = items;
  const e = editando ? items.find((x) => x.id === editando) : null;
  const esServicio = tipo === "servicios";
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-catalogo">
      <p class="panel-label">${e ? "Editar" : "Agregar nuevo"}</p>
      ${esServicio && e ? `<div class="flex items-center gap-3">
        <div class="w-16 h-16 rounded-xl overflow-hidden bg-surface-container-high flex items-center justify-center shrink-0">
          ${e.imagen_url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(e.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary">add_photo_alternate</span>'}
        </div>
        <label class="btn btn-secundario cursor-pointer"><span class="material-symbols-outlined text-[18px]">photo_camera</span>${e.imagen_url ? "Cambiar foto" : "Foto del corte"}<input accept="image/*" class="hidden" id="cat-foto" type="file"/></label>
      </div>` : ""}
      <div><label class="panel-label" for="cat-nombre">Nombre</label><input class="panel-input" id="cat-nombre" maxlength="100" required value="${escapeHtml(e ? e.nombre : "")}"/></div>
      ${esServicio ? `<div><label class="panel-label" for="cat-desc">Descripción corta (opcional)</label><input class="panel-input" id="cat-desc" maxlength="120" placeholder="Ej. Degradado moderno y limpio" value="${escapeHtml(e ? e.descripcion || "" : "")}"/></div>` : ""}
      <div class="grid grid-cols-2 gap-2">
        <div><label class="panel-label" for="cat-precio">Precio ($)</label><input class="panel-input" id="cat-precio" inputmode="decimal" min="0" max="1000" required step="0.01" type="number" value="${e ? e.precio : ""}"/></div>
        <div><label class="panel-label" for="cat-duracion">Duración (min)</label><input class="panel-input" id="cat-duracion" min="5" max="480" required type="number" value="${e ? e.duracion_minutos : 30}"/></div>
      </div>
      ${esServicio ? `<label class="flex items-center gap-2 text-sm text-on-surface"><input class="accent-primary-container" id="cat-desde" type="checkbox" ${e && e.precio_desde ? "checked" : ""}/> Mostrar como "desde $X"</label>` : ""}
      <div class="flex gap-2">
        <button class="btn btn-primario flex-1" type="submit">${e ? "Guardar cambios" : "Agregar"}</button>
        ${e ? '<button class="btn btn-secundario" id="cat-cancelar" type="button">Cancelar</button>' : ""}
      </div>
    </form>
    <div class="space-y-2">
      ${items.map((x) => `
        <div class="panel-card !p-3 flex items-center justify-between gap-2 ${x.activo ? "" : "opacity-50"}">
          <div class="min-w-0">
            <p class="text-on-surface font-semibold truncate">${escapeHtml(x.nombre)} ${x.activo ? "" : '<span class="chip bg-surface-variant text-on-surface-variant">Oculto</span>'}</p>
            <p class="text-sm text-on-surface-variant">${x.precio_desde ? "desde " : ""}${money(x.precio)} · ${x.duracion_minutos} min</p>
          </div>
          <div class="flex gap-1 shrink-0">
            <button class="btn btn-secundario" data-editar="${x.id}" aria-label="Editar"><span class="material-symbols-outlined text-[18px]">edit</span></button>
            ${x.activo
              ? `<button class="btn btn-peligro" data-ocultar="${x.id}" aria-label="Ocultar"><span class="material-symbols-outlined text-[18px]">visibility_off</span></button>`
              : `<button class="btn btn-secundario" data-mostrar="${x.id}" aria-label="Mostrar"><span class="material-symbols-outlined text-[18px]">visibility</span></button>`}
          </div>
        </div>`).join("")}
    </div>`;

  $("form-catalogo").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const cuerpo = {
      nombre: $("cat-nombre").value,
      precio: $("cat-precio").value,
      duracion_minutos: parseInt($("cat-duracion").value, 10),
    };
    if (esServicio) {
      cuerpo.precio_desde = $("cat-desde").checked;
      cuerpo.descripcion = $("cat-desc").value;
    }
    try {
      await api(e ? `${P}/${tipo}/${e.id}/` : `${P}/${tipo}/`, { method: e ? "PATCH" : "POST", body: JSON.stringify(cuerpo) });
      aviso(e ? "Cambios guardados." : "Agregado. Tus clientes ya lo ven.");
      renderCatalogo(tipo);
    } catch (err) { aviso(err.message, true); }
  });
  if ($("cat-cancelar")) $("cat-cancelar").onclick = () => renderCatalogo(tipo);
  if ($("cat-foto")) $("cat-foto").onchange = async (ev) => {
    const archivo = ev.target.files[0];
    if (!archivo) return;
    try {
      await subirFoto(`${P}/servicios/${e.id}/imagen/`, archivo, 600);
      aviso("Foto del servicio guardada. Tus clientes ya la ven.");
      renderCatalogo(tipo, e.id);
    } catch (err) { aviso(err.message, true); }
  };
  document.querySelectorAll("[data-editar]").forEach((b) => b.addEventListener("click", () => {
    renderCatalogo(tipo, parseInt(b.dataset.editar, 10));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }));
  document.querySelectorAll("[data-ocultar]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Ocultarlo? Los clientes ya no podrán elegirlo (las citas pasadas se conservan).")) return;
    await api(`${P}/${tipo}/${b.dataset.ocultar}/`, { method: "DELETE" });
    renderCatalogo(tipo);
  }));
  document.querySelectorAll("[data-mostrar]").forEach((b) => b.addEventListener("click", async () => {
    await api(`${P}/${tipo}/${b.dataset.mostrar}/`, { method: "PATCH", body: JSON.stringify({ activo: true }) });
    renderCatalogo(tipo);
  }));
}

// ----------------------------------------------------------------------- equipo

async function renderEquipo(editando = null) {
  const [barberos, servicios] = await Promise.all([api(`${P}/barberos/`), api(`${P}/servicios/`)]);
  estado.barberos = barberos;
  const e = editando ? barberos.find((b) => b.id === editando) : null;
  const activos = servicios.filter((s) => s.activo);
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-barbero">
      <p class="panel-label">${e ? `Editar a ${escapeHtml(e.nombre)}` : "Agregar barbero"}</p>
      ${e ? `<div class="flex items-center gap-3">
        <img alt="" class="w-16 h-16 rounded-full object-cover bg-surface-container-high" src="${escapeHtml(e.foto_url || LOGO_POR_DEFECTO)}"/>
        <label class="btn btn-secundario cursor-pointer"><span class="material-symbols-outlined text-[18px]">photo_camera</span>Foto de perfil<input accept="image/*" class="hidden" id="bar-foto" type="file"/></label>
      </div>` : ""}
      <div><label class="panel-label" for="bar-nombre">Nombre (lo ven los clientes)</label><input class="panel-input" id="bar-nombre" maxlength="80" required value="${escapeHtml(e ? e.nombre : "")}"/></div>
      <div><label class="panel-label" for="bar-especialidad">Especialidad (opcional)</label><input class="panel-input" id="bar-especialidad" maxlength="80" placeholder="Ej. Fades y diseños" value="${escapeHtml(e ? e.especialidad : "")}"/></div>
      ${camposRedes("bar", e)}
      <div>
        <label class="panel-label" for="bar-email">Correo para su panel (opcional)</label>
        <input class="panel-input" id="bar-email" type="email" placeholder="${e && e.cuenta_email ? escapeHtml(e.cuenta_email) : "barbero@correo.com"}"/>
        <p class="text-[12px] text-on-surface-variant mt-1">Le llega un código para crear su propia contraseña. Tú nunca la ves.</p>
      </div>
      <div>
        <span class="panel-label">Servicios que hace (ninguno marcado = todos)</span>
        <div class="grid grid-cols-2 gap-1">
          ${activos.map((s) => `<label class="flex items-center gap-2 text-sm text-on-surface"><input class="bar-servicio accent-primary-container" type="checkbox" value="${s.id}" ${e && e.servicios.includes(s.id) ? "checked" : ""}/>${escapeHtml(s.nombre)}</label>`).join("")}
        </div>
      </div>
      <div class="flex gap-2">
        <button class="btn btn-primario flex-1" type="submit">${e ? "Guardar" : "Agregar al equipo"}</button>
        ${e ? '<button class="btn btn-secundario" id="bar-cancelar" type="button">Cancelar</button>' : ""}
      </div>
    </form>
    <div class="space-y-2">
      ${barberos.map((b) => `
        <div class="panel-card !p-3 flex items-center justify-between gap-2 ${b.activo ? "" : "opacity-50"}">
          <img alt="" class="w-11 h-11 rounded-full object-cover bg-surface-container-high shrink-0" src="${escapeHtml(b.foto_url || LOGO_POR_DEFECTO)}"/>
          <div class="min-w-0 flex-1">
            <p class="text-on-surface font-semibold truncate">${escapeHtml(b.nombre)} ${b.activo ? "" : '<span class="chip bg-surface-variant text-on-surface-variant">De baja</span>'}</p>
            <p class="text-sm text-on-surface-variant truncate">${b.cuenta_email ? escapeHtml(b.cuenta_email) : "Sin cuenta de panel"}${b.tiene_horario_propio ? " · horario propio" : ""}</p>
          </div>
          <div class="flex gap-1 shrink-0">
            <button class="btn btn-secundario" data-editar="${b.id}" aria-label="Editar"><span class="material-symbols-outlined text-[18px]">edit</span></button>
            ${b.activo
              ? `<button class="btn btn-peligro" data-baja="${b.id}" aria-label="Dar de baja"><span class="material-symbols-outlined text-[18px]">person_remove</span></button>`
              : `<button class="btn btn-secundario" data-alta="${b.id}" aria-label="Reactivar"><span class="material-symbols-outlined text-[18px]">person_add</span></button>`}
          </div>
        </div>`).join("")}
    </div>`;

  $("form-barbero").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const cuerpo = {
      nombre: $("bar-nombre").value,
      especialidad: $("bar-especialidad").value,
      ...leerRedes("bar"),
      servicios: [...document.querySelectorAll(".bar-servicio:checked")].map((c) => parseInt(c.value, 10)),
    };
    const email = $("bar-email").value.trim();
    if (email) cuerpo.email = email;
    try {
      await api(e ? `${P}/barberos/${e.id}/` : `${P}/barberos/`, { method: e ? "PATCH" : "POST", body: JSON.stringify(cuerpo) });
      aviso(email ? "Guardado. Le enviamos un correo para que active su panel." : "Guardado.");
      renderEquipo();
    } catch (err) { aviso(err.message, true); }
  });
  if ($("bar-cancelar")) $("bar-cancelar").onclick = () => renderEquipo();
  if ($("bar-foto")) $("bar-foto").onchange = async (ev) => {
    const archivo = ev.target.files[0];
    if (!archivo) return;
    try {
      await subirFoto(`${P}/barberos/${e.id}/foto/`, archivo, 600);
      aviso("Foto de perfil guardada.");
      renderEquipo(e.id);
    } catch (err) { aviso(err.message, true); }
  };
  document.querySelectorAll("[data-editar]").forEach((b) => b.addEventListener("click", () => {
    renderEquipo(parseInt(b.dataset.editar, 10));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }));
  document.querySelectorAll("[data-baja]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Dar de baja? Ya no aparecerá para reservar y perderá el acceso al panel.")) return;
    try {
      await api(`${P}/barberos/${b.dataset.baja}/`, { method: "DELETE" });
      renderEquipo();
    } catch (err) { aviso(err.message, true); }
  }));
  document.querySelectorAll("[data-alta]").forEach((b) => b.addEventListener("click", async () => {
    await api(`${P}/barberos/${b.dataset.alta}/reactivar/`, { method: "POST" });
    aviso("Reactivado. Si necesita entrar al panel, vuelve a poner su correo.");
    renderEquipo();
  }));
}

// ----------------------------------------------------------------------- ajustes

async function renderAjustes() {
  const a = await api(`${P}/ajustes/`);
  const campo = (id, etiqueta, valor, extra = "") =>
    `<div><label class="panel-label" for="aj-${id}">${etiqueta}</label><input class="panel-input" id="aj-${id}" value="${escapeHtml(valor ?? "")}" ${extra}/></div>`;
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-ajustes">
      ${campo("telefono", "Teléfono", a.telefono, 'maxlength="20" type="tel"')}
      ${campo("direccion", "Dirección", a.direccion, 'maxlength="200"')}
      ${campo("email", "Correo para avisos de citas", a.email_notificaciones, 'required type="email"')}
      <div class="grid grid-cols-2 gap-2">
        ${campo("tarifa", "Tarifa por reservar ($)", a.tarifa_reserva, 'min="0" max="50" step="0.01" type="number"')}
        ${campo("cancelacion", "Cancelar hasta (horas antes)", a.horas_minimas_cancelacion, 'min="0" max="72" type="number"')}
      </div>
      <p class="text-[12px] text-on-surface-variant">Tu link de reservas: <strong>/b/${escapeHtml(a.slug)}/</strong> (para cambiarlo, escríbenos).</p>
      <button class="btn btn-primario w-full" type="submit">Guardar</button>
    </form>`;
  $("form-ajustes").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api(`${P}/ajustes/`, {
        method: "PATCH",
        body: JSON.stringify({
          telefono: $("aj-telefono").value, direccion: $("aj-direccion").value,
          email_notificaciones: $("aj-email").value, tarifa_reserva: $("aj-tarifa").value,
          horas_minimas_cancelacion: parseInt($("aj-cancelacion").value, 10),
        }),
      });
      estado.resumen = await api(`${P}/resumen/`);
      pintarCabecera();
      aviso("Datos guardados.");
    } catch (err) { aviso(err.message, true); }
  });
}

// ----------------------------------------------------------------------- bitácora

const ACCIONES = {
  "cita.cancelada": "Canceló una cita", "cita.completada": "Marcó cita atendida", "cita.no_show": "Marcó que no vino",
  "cita.saldo_pagado": "Registró saldo cobrado", "servicio.creado": "Creó un servicio", "servicio.editado": "Editó un servicio",
  "servicio.desactivado": "Ocultó un servicio", "extra.creado": "Creó un extra", "extra.editado": "Editó un extra",
  "extra.desactivado": "Ocultó un extra", "barbero.creado": "Agregó un barbero", "barbero.editado": "Editó un barbero",
  "barbero.dado_de_baja": "Dio de baja a un barbero", "barbero.reactivado": "Reactivó a un barbero",
  "horario.actualizado": "Cambió un horario", "horario.usa_el_del_local": "Volvió al horario del local",
  "bloqueo.creado": "Bloqueó horas/días", "bloqueo.eliminado": "Quitó un bloqueo", "barberia.ajustes": "Cambió datos de la barbería",
  "barberia.logo_cambiado": "Cambió el logo", "barberia.logo_quitado": "Quitó el logo",
  "barberia.portada_cambiado": "Cambió la portada", "barberia.portada_quitado": "Quitó la portada",
  "barberia.fondo_login_cambiado": "Cambió el fondo del login", "barberia.fondo_login_quitado": "Quitó el fondo del login",
  "producto.creado": "Agregó un producto", "producto.editado": "Editó un producto", "producto.desactivado": "Ocultó un producto",
  "venta.registrada": "Registró una venta", "venta.anulada": "Anuló una venta", "usuario.datos_editados": "Editó sus datos",
  "pedido.creado": "Nuevo pedido de la tienda", "pedido.entregado": "Entregó un pedido de la tienda", "pedido.cancelado": "Canceló un pedido de la tienda",
  "trabajo.subido": "Subió una foto de trabajo", "trabajo.borrado": "Borró una foto de trabajo", "barbero.foto_cambiada": "Cambió foto de perfil",
};

async function renderBitacora() {
  const registros = await api(`${P}/auditoria/`);
  $("contenido-gestion").innerHTML = `
    <p class="text-sm text-on-surface-variant">Quién cambió qué y cuándo (últimos 200 movimientos). No se puede editar ni borrar.</p>
    <div class="space-y-2">
      ${registros.length ? registros.map((r) => {
        const f = new Date(r.fecha);
        const nombre = r.detalle && (r.detalle.nombre || r.detalle.de || (r.detalle.total ? `$${r.detalle.total}` : ""));
        return `<div class="panel-card !p-3 text-sm">
          <p class="text-on-surface font-semibold">${escapeHtml(ACCIONES[r.accion] || r.accion)}${nombre ? `: ${escapeHtml(nombre)}` : ""}</p>
          <p class="text-on-surface-variant">${escapeHtml(r.usuario || "sistema")} · ${f.toLocaleDateString("es-EC")} ${f.toLocaleTimeString("es-EC", { hour: "2-digit", minute: "2-digit" })}</p>
        </div>`;
      }).join("") : '<p class="text-sm text-on-surface-variant">Todavía no hay movimientos.</p>'}
    </div>`;
}

// ======================================================================= utilidades de negocio

function rangoPeriodo(periodo) {
  const hoy = hoyISO();
  if (periodo === "semana") return { desde: sumarDias(hoy, -6), hasta: hoy };
  if (periodo === "mes") return { desde: `${hoy.slice(0, 8)}01`, hasta: hoy };
  return { desde: hoy, hasta: hoy };
}

function saludo() {
  const h = new Date().getHours();
  return h < 12 ? "Buenos días" : h < 19 ? "Buenas tardes" : "Buenas noches";
}

function vacio(icono, texto) {
  return `<div class="panel-card text-center py-6"><span class="material-symbols-outlined text-[36px] text-on-surface-variant/60">${icono}</span><p class="text-sm text-on-surface-variant mt-1">${texto}</p></div>`;
}

// Achica la foto en el teléfono antes de subirla (más rápido con datos móviles y nunca pasa
// del tope del servidor). También le quita los metadatos (ubicación GPS de la cámara, etc.).
async function achicarImagen(archivo, maxLado, calidad = 0.85) {
  if (!archivo.type.startsWith("image/")) throw new Error("Elige una foto (JPG, PNG o WEBP).");
  const url = URL.createObjectURL(archivo);
  try {
    const img = await new Promise((ok, mal) => {
      const i = new Image();
      i.onload = () => ok(i);
      i.onerror = () => mal(new Error("No se pudo leer esa foto."));
      i.src = url;
    });
    const escala = Math.min(1, maxLado / Math.max(img.naturalWidth, img.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * escala);
    canvas.height = Math.round(img.naturalHeight * escala);
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    const aBlob = (tipo) => new Promise((ok) => canvas.toBlob(ok, tipo, calidad));
    let blob = await aBlob("image/webp");
    if (!blob || blob.type !== "image/webp") blob = await aBlob("image/jpeg");
    return blob;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function subirFoto(url, archivo, maxLado) {
  const blob = await achicarImagen(archivo, maxLado);
  const datos = new FormData();
  datos.append("imagen", blob, blob.type === "image/webp" ? "foto.webp" : "foto.jpg");
  return api(url, { method: "POST", body: datos });
}

// Gráfico de barras apiladas (citas + ventas por día), dibujado a mano en SVG: sin librerías.
function graficoBarras(serie) {
  const max = Math.max(1, ...serie.map((d) => parseFloat(d.citas) + parseFloat(d.ventas)));
  const ancho = 100 / serie.length;
  const barras = serie.map((d, i) => {
    const c = (parseFloat(d.citas) / max) * 100;
    const v = (parseFloat(d.ventas) / max) * 100;
    const x = i * ancho + ancho * 0.18;
    const w = ancho * 0.64;
    const total = parseFloat(d.citas) + parseFloat(d.ventas);
    return `<g><title>${d.fecha}: ${money(total)}</title>
      <rect x="${x}" y="${100 - c}" width="${w}" height="${c}" rx="1" fill="rgb(var(--c-primary-container))"/>
      <rect x="${x}" y="${100 - c - v}" width="${w}" height="${v}" rx="1" fill="rgb(var(--c-primary) / .55)"/>
    </g>`;
  }).join("");
  const etiquetas = serie.map((d, i) => {
    const mostrar = serie.length <= 8 || i % Math.ceil(serie.length / 7) === 0 || i === serie.length - 1;
    const [, , dia] = d.fecha.split("-").map(Number);
    return `<span class="text-center ${mostrar ? "" : "invisible"}" style="width:${ancho}%">${dia}</span>`;
  }).join("");
  return `<svg class="w-full h-32" preserveAspectRatio="none" viewBox="0 0 100 100" role="img" aria-label="Ingresos por día">
      <line x1="0" x2="100" y1="100" y2="100" stroke="rgba(218,226,253,.15)" stroke-width=".5"/>${barras}
    </svg>
    <div class="flex text-[10px] text-on-surface-variant mt-1">${etiquetas}</div>`;
}

// ======================================================================= inicio

async function renderInicio() {
  const cont = $("tab-inicio");
  const { yo, barberia, numeros } = estado.resumen;
  const { desde, hasta } = rangoPeriodo(estado.periodo);
  const etiquetaPeriodo = { hoy: "Hoy", semana: "Últimos 7 días", mes: "Este mes" }[estado.periodo];
  cont.innerHTML = `<div class="panel-card text-sm text-on-surface-variant">Cargando…</div>`;

  const [rep, grafico] = await Promise.all([
    api(`${P}/reportes/?desde=${desde}&hasta=${hasta}`),
    api(`${P}/reportes/?desde=${sumarDias(hoyISO(), -13)}&hasta=${hoyISO()}`),
  ]);
  const t = rep.totales;
  const nombreCorto = (yo.nombre || "").split(" ")[0];
  const link = location.origin + barberia.link_reservas;

  cont.innerHTML = `
    <section class="relative rounded-2xl overflow-hidden shadow-2xl ${barberia.portada_url ? "" : "brillo-marca"}">
      ${barberia.portada_url ? `<img alt="" class="absolute inset-0 w-full h-full object-cover" src="${escapeHtml(barberia.portada_url)}"/>` : ""}
      <div class="absolute inset-0 ${barberia.portada_url ? "bg-gradient-to-br from-black/75 via-black/45 to-black/20" : "bg-gradient-to-br from-black/35 via-black/10 to-transparent"}"></div>
      <div class="relative p-5 space-y-3">
        <div>
          <p class="text-white/80 text-sm">${saludo()}, ${escapeHtml(nombreCorto)} 👋</p>
          <h1 class="font-headline-lg text-headline-lg text-white leading-tight">${escapeHtml(barberia.nombre)}</h1>
          ${barberia.eslogan ? `<p class="text-white/70 text-sm">${escapeHtml(barberia.eslogan)}</p>` : ""}
        </div>
        <div class="flex items-end justify-between gap-3">
          <div>
            <p class="text-white/70 text-[11px] uppercase tracking-wider">${etiquetaPeriodo} ${esDueno() ? "entró" : "llevas"}</p>
            <p class="font-display-lg text-display-lg text-white leading-none">${money(t.total)}</p>
          </div>
          <div class="text-right text-white/80 text-[12px]">
            <p><strong class="text-white">${numeros.citas_hoy}</strong> cita(s) hoy</p>
            <p><strong class="text-white">${numeros.pendientes_hoy}</strong> por atender</p>
          </div>
        </div>
      </div>
    </section>

    <div class="flex gap-2" role="group" aria-label="Periodo">
      ${["hoy", "semana", "mes"].map((p) => `<button class="chip-opcion" data-periodo="${p}" aria-pressed="${p === estado.periodo}">${{ hoy: "Hoy", semana: "7 días", mes: "Mes" }[p]}</button>`).join("")}
    </div>

    <div class="grid grid-cols-2 gap-2">
      ${tarjetaNumero("Citas atendidas", t.citas_atendidas, "check_circle", money(t.ingresos_citas))}
      ${tarjetaNumero("Productos", money(t.ventas_productos), "inventory_2", esDueno() ? `Ganancia ${money(t.ganancia_productos)}` : "")}
      ${tarjetaNumero("Cobros en caja", money(t.ventas_servicios), "point_of_sale", `${t.num_ventas} venta(s)`)}
      ${tarjetaNumero("Esta semana", numeros.citas_semana, "date_range", "citas agendadas")}
    </div>

    <div class="grid grid-cols-4 gap-2">
      ${accionRapida("caja", "add_shopping_cart", "Vender")}
      ${accionRapida("agenda", "event_available", "Agenda")}
      ${accionRapida("gestion:bloqueos", "event_busy", "Bloquear")}
      ${esDueno() ? accionRapida("gestion:productos", "inventory_2", "Productos") : accionRapida("gestion:cuenta", "person", "Mi cuenta")}
    </div>

    <div class="panel-card">
      <div class="flex items-center justify-between mb-2">
        <p class="panel-label !mb-0">Ingresos · últimos 14 días</p>
        <div class="flex gap-3 text-[11px] text-on-surface-variant">
          <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-primary-container"></span>Citas</span>
          <span class="flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm bg-primary/60"></span>Caja</span>
        </div>
      </div>
      ${graficoBarras(grafico.serie)}
    </div>

    ${rep.stock_bajo && rep.stock_bajo.length ? `
    <div class="panel-card border !border-secondary/40">
      <p class="flex items-center gap-2 text-secondary font-semibold"><span class="material-symbols-outlined">warning</span>Se te están acabando</p>
      <div class="flex flex-wrap gap-2 mt-2">${rep.stock_bajo.map((p) => `<span class="chip bg-secondary/15 text-secondary">${escapeHtml(p.nombre)}: ${p.stock}</span>`).join("")}</div>
    </div>` : ""}

    ${esDueno() && rep.por_barbero.length ? `
    <div class="panel-card">
      <p class="panel-label">${etiquetaPeriodo} por barbero</p>
      ${rep.por_barbero.map((b) => {
        const max = parseFloat(rep.por_barbero[0].total) || 1;
        return `<div class="py-2">
          <div class="flex justify-between text-sm"><span class="text-on-surface font-semibold">${escapeHtml(b.nombre)}</span><span class="text-on-surface">${money(b.total)}</span></div>
          <div class="h-1.5 rounded-full bg-surface-variant/60 mt-1.5 overflow-hidden"><div class="h-full rounded-full brillo-marca" style="width:${Math.max(3, (parseFloat(b.total) / max) * 100)}%"></div></div>
          <p class="text-[11px] text-on-surface-variant mt-1">${b.citas} cita(s) · ${money(b.ingresos_citas)} en citas · ${money(b.ventas)} en caja</p>
        </div>`;
      }).join("")}
    </div>` : ""}

    ${rep.top_productos.length ? `
    <div class="panel-card">
      <p class="panel-label">Lo más vendido</p>
      ${rep.top_productos.map((p, i) => `
        <div class="flex items-center justify-between py-1.5 text-sm">
          <span class="flex items-center gap-2 text-on-surface"><span class="w-6 h-6 rounded-full bg-primary-container/15 text-primary text-[12px] font-bold flex items-center justify-center">${i + 1}</span>${escapeHtml(p.nombre)}</span>
          <span class="text-on-surface-variant">${p.cantidad} u · <strong class="text-on-surface">${money(p.total)}</strong></span>
        </div>`).join("")}
    </div>` : ""}

    ${rep.por_metodo.length ? `
    <div class="panel-card">
      <p class="panel-label">Caja por forma de pago</p>
      <div class="grid grid-cols-2 gap-2">${rep.por_metodo.map((m) => `
        <div class="rounded-xl bg-surface-container-high/70 p-3">
          <p class="flex items-center gap-1 text-[12px] text-on-surface-variant"><span class="material-symbols-outlined text-[16px] text-primary">${(METODOS[m.metodo] || ["", "payments"])[1]}</span>${(METODOS[m.metodo] || [m.metodo])[0]}</p>
          <p class="text-on-surface font-semibold">${money(m.total)}</p>
        </div>`).join("")}</div>
    </div>` : ""}

    <div class="panel-card space-y-3">
      <p class="panel-label !mb-0">Tu link de reservas y código QR</p>
      <div class="flex gap-4 items-center">
        <a class="shrink-0 rounded-xl bg-white p-2 shadow-lg" href="${barberia.link_reservas}cartel/" rel="noopener" target="_blank" aria-label="Ver cartel con el QR">
          <img alt="Código QR para reservar" class="w-28 h-28 sm:w-32 sm:h-32 block" src="${barberia.link_reservas}qr/?formato=svg"/>
        </a>
        <div class="min-w-0 space-y-1">
          <p class="text-on-surface text-sm font-semibold">Tus clientes lo escanean con la cámara y les abre tu app de reservas.</p>
          <p class="text-primary text-[13px] break-all">${escapeHtml(link)}</p>
        </div>
      </div>
      <div class="grid grid-cols-2 gap-2">
        <button class="btn btn-secundario" id="copiar-link" type="button"><span class="material-symbols-outlined text-[18px]">content_copy</span>Copiar link</button>
        <a class="btn btn-primario" href="https://wa.me/?text=${encodeURIComponent(`Reserva tu turno en ${barberia.nombre}: ${link}`)}" rel="noopener" target="_blank"><span class="material-symbols-outlined text-[18px]">share</span>Compartir</a>
        <a class="btn btn-secundario" download href="${barberia.link_reservas}qr/?descargar=1"><span class="material-symbols-outlined text-[18px]">qr_code_2</span>Descargar QR</a>
        <a class="btn btn-secundario" href="${barberia.link_reservas}cartel/" rel="noopener" target="_blank"><span class="material-symbols-outlined text-[18px]">print</span>Imprimir cartel</a>
      </div>
    </div>`;

  api(`${P}/pedidos/?estado=pendiente`).then((pedidos) => {
    if (!pedidos.length || !document.getElementById("tab-inicio").contains(cont.firstElementChild)) return;
    const aviso = document.createElement("button");
    aviso.type = "button";
    aviso.className = "panel-card w-full flex items-center gap-3 text-left border !border-primary-container/50";
    aviso.innerHTML = `<span class="w-10 h-10 rounded-xl brillo-marca flex items-center justify-center shrink-0"><span class="material-symbols-outlined">shopping_bag</span></span>
      <span class="flex-1"><span class="block text-on-surface font-semibold">${pedidos.length} pedido${pedidos.length > 1 ? "s" : ""} de la tienda por retirar</span><span class="block text-[12px] text-on-surface-variant">Tócalo para verlos en Caja</span></span>
      <span class="material-symbols-outlined text-on-surface-variant">chevron_right</span>`;
    aviso.onclick = () => irATab("caja");
    cont.firstElementChild.after(aviso);
  }).catch(() => {});
  cont.querySelectorAll("[data-periodo]").forEach((b) => b.addEventListener("click", () => {
    estado.periodo = b.dataset.periodo;
    renderInicio().catch((err) => aviso(err.message, true));
  }));
  cont.querySelectorAll("[data-ir]").forEach((b) => b.addEventListener("click", () => {
    const [tab, seccion] = b.dataset.ir.split(":");
    irATab(tab, seccion);
  }));
  $("copiar-link").onclick = async () => {
    try { await navigator.clipboard.writeText(link); aviso("Link copiado. Pégalo en tu Instagram o WhatsApp."); }
    catch (e) { aviso("No se pudo copiar; mantén presionado el link para copiarlo.", true); }
  };
}

function accionRapida(destino, icono, texto) {
  return `<button class="panel-card !p-2.5 flex flex-col items-center gap-1 active:scale-95 transition-transform" data-ir="${destino}" type="button">
    <span class="w-10 h-10 rounded-xl brillo-marca flex items-center justify-center"><span class="material-symbols-outlined">${icono}</span></span>
    <span class="text-[12px] text-on-surface font-semibold">${texto}</span>
  </button>`;
}

// ======================================================================= caja

async function renderCaja() {
  const [productos, servicios] = await Promise.all([api(`${P}/productos/`), api(`${P}/servicios/`)]);
  estado.productos = productos.filter((p) => p.activo);
  estado.servicios = servicios;
  const cont = $("tab-caja");
  cont.innerHTML = `
    <div>
      <h1 class="font-headline-lg text-headline-lg text-on-surface">Caja</h1>
      <p class="text-sm text-on-surface-variant">Registra lo que cobras en el local: productos y servicios sin cita.</p>
    </div>
    <div class="flex gap-2" role="tablist">
      ${[["productos", "Productos"], ["servicios", "Servicios"], ["otro", "Otro cobro"]].map(([id, t]) => `<button class="chip-opcion" data-pestana="${id}" aria-pressed="${estado.pestanaCaja === id}" role="tab">${t}</button>`).join("")}
    </div>
    <div class="space-y-2" id="caja-pedidos"></div>
    <div id="caja-catalogo"></div>
    <div class="panel-card space-y-3" id="caja-carrito"></div>
    <div class="space-y-2" id="caja-ventas"></div>
    <div class="fixed inset-x-0 bottom-[84px] z-40 px-margin pointer-events-none">
      <button class="hidden pointer-events-auto max-w-2xl mx-auto w-full btn btn-primario !h-12 shadow-2xl" id="barra-carrito" type="button"></button>
    </div>`;
  // La barra flotante se esconde cuando el carrito ya está a la vista.
  const observador = new IntersectionObserver(([e]) => { estado.carritoVisible = e.isIntersecting; pintarBarraCarrito(); });
  observador.observe($("caja-carrito"));
  $("barra-carrito").onclick = () => $("caja-carrito").scrollIntoView({ behavior: "smooth", block: "center" });

  cont.querySelectorAll("[data-pestana]").forEach((b) => b.addEventListener("click", () => {
    estado.pestanaCaja = b.dataset.pestana;
    cont.querySelectorAll("[data-pestana]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    pintarCatalogoCaja();
  }));
  pintarCatalogoCaja();
  pintarCarrito();
  cargarVentasDelDia();
  cargarPedidosTienda();
}

function pintarCatalogoCaja() {
  const cont = $("caja-catalogo");
  if (estado.pestanaCaja === "productos") {
    if (!estado.productos.length) {
      cont.innerHTML = vacio("inventory_2", esDueno() ? "Aún no tienes productos. Agrégalos en Más → Productos e inventario." : "Aún no hay productos cargados.");
      return;
    }
    cont.innerHTML = `<div class="grid grid-cols-2 sm:grid-cols-3 gap-2">${estado.productos.map((p) => {
      const agotado = p.stock <= 0;
      return `<button class="producto-tile panel-card !p-0 overflow-hidden text-left transition-transform ${agotado ? "opacity-40" : ""}" data-producto="${p.id}" ${agotado ? "disabled" : ""} type="button">
        <div class="h-24 bg-surface-container-high flex items-center justify-center relative">
          ${p.imagen_url ? `<img alt="" class="w-full h-full object-cover" loading="lazy" src="${escapeHtml(p.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary text-[34px]">inventory_2</span>'}
          <span class="absolute top-1.5 right-1.5 chip ${p.stock_bajo ? "bg-secondary text-on-secondary" : "bg-black/60 text-white"}">${agotado ? "Agotado" : `${p.stock} u`}</span>
        </div>
        <div class="p-2.5"><p class="text-[13px] text-on-surface font-semibold leading-tight truncate">${escapeHtml(p.nombre)}</p><p class="text-primary font-bold">${money(p.precio)}</p></div>
      </button>`;
    }).join("")}</div>`;
    cont.querySelectorAll("[data-producto]").forEach((b) => b.addEventListener("click", () => {
      const p = estado.productos.find((x) => x.id === parseInt(b.dataset.producto, 10));
      agregarAlCarrito({ tipo: "producto", producto: p.id, descripcion: p.nombre, precio: parseFloat(p.precio), max: p.stock });
    }));
  } else if (estado.pestanaCaja === "servicios") {
    const activos = estado.servicios.filter((s) => s.activo);
    cont.innerHTML = activos.length ? `<div class="grid grid-cols-2 gap-2">${activos.map((s) => `
      <button class="panel-card !p-3 text-left active:scale-[.97] transition-transform" data-servicio="${s.id}" type="button">
        <span class="material-symbols-outlined text-primary">content_cut</span>
        <p class="text-on-surface font-semibold text-sm leading-tight mt-1">${escapeHtml(s.nombre)}</p>
        <p class="text-primary font-bold">${s.precio_desde ? "desde " : ""}${money(s.precio)}</p>
      </button>`).join("")}</div>` : vacio("content_cut", "No hay servicios activos.");
    cont.querySelectorAll("[data-servicio]").forEach((b) => b.addEventListener("click", () => {
      const s = estado.servicios.find((x) => x.id === parseInt(b.dataset.servicio, 10));
      agregarAlCarrito({ tipo: "servicio", servicio: s.id, descripcion: s.nombre, precio: parseFloat(s.precio), editable: true });
    }));
  } else {
    cont.innerHTML = `<form class="panel-card space-y-3" id="form-otro">
      <div><label class="panel-label" for="otro-desc">¿Qué cobraste?</label><input class="panel-input" id="otro-desc" maxlength="100" placeholder="Ej. Diseño especial, propina…" required/></div>
      <div><label class="panel-label" for="otro-precio">Precio ($)</label><input class="panel-input" id="otro-precio" inputmode="decimal" min="0" max="10000" required step="0.01" type="number"/></div>
      <button class="btn btn-secundario w-full" type="submit"><span class="material-symbols-outlined text-[18px]">add</span>Agregar a la venta</button>
    </form>`;
    $("form-otro").addEventListener("submit", (e) => {
      e.preventDefault();
      agregarAlCarrito({ tipo: "otro", descripcion: $("otro-desc").value.trim(), precio: parseFloat($("otro-precio").value), editable: true });
      e.target.reset();
    });
  }
}

function agregarAlCarrito(item) {
  const existente = estado.carrito.find((x) =>
    x.tipo === item.tipo && ((item.producto && x.producto === item.producto) || (item.servicio && x.servicio === item.servicio)));
  if (existente) {
    if (existente.max !== undefined && existente.cantidad >= existente.max) return aviso(`De ${item.descripcion} solo quedan ${item.max}.`, true);
    existente.cantidad += 1;
  } else {
    estado.carrito.push({ ...item, cantidad: 1 });
  }
  pintarCarrito();
  if (navigator.vibrate) navigator.vibrate(15);
}

function totalCarrito() {
  return estado.carrito.reduce((s, x) => s + x.precio * x.cantidad, 0);
}

function pintarBarraCarrito() {
  const barra = $("barra-carrito");
  if (!barra) return;
  const unidades = estado.carrito.reduce((n, x) => n + x.cantidad, 0);
  barra.classList.toggle("hidden", !unidades || estado.carritoVisible);
  barra.innerHTML = `<span class="material-symbols-outlined">shopping_cart</span>Ver venta (${unidades}) · ${money(totalCarrito())}`;
}

function pintarCarrito() {
  const cont = $("caja-carrito");
  if (!cont) return;
  pintarBarraCarrito();
  if (!estado.carrito.length) {
    cont.innerHTML = `<div class="flex items-center gap-3 text-on-surface-variant text-sm"><span class="material-symbols-outlined">shopping_cart</span>Toca un producto o servicio para empezar una venta.</div>`;
    return;
  }
  const barberosActivos = estado.barberos.filter((b) => b.activo);
  cont.innerHTML = `
    <p class="panel-label !mb-0 flex items-center gap-1"><span class="material-symbols-outlined text-[16px] text-primary">shopping_cart</span>Venta actual</p>
    <div class="divide-y divide-white/5">${estado.carrito.map((x, i) => `
      <div class="py-2 flex items-center gap-2">
        <div class="min-w-0 flex-1">
          <p class="text-on-surface text-sm font-semibold truncate">${escapeHtml(x.descripcion)}</p>
          ${x.editable
            ? `<label class="text-[11px] text-on-surface-variant flex items-center gap-1">$<input class="panel-input !h-7 !w-20 !px-2 text-sm" data-precio="${i}" inputmode="decimal" min="0" step="0.01" type="number" value="${x.precio.toFixed(2)}"/> c/u</label>`
            : `<p class="text-[11px] text-on-surface-variant">${money(x.precio)} c/u</p>`}
        </div>
        <div class="flex items-center gap-1 shrink-0">
          <button class="btn btn-secundario !h-8 !w-8 !p-0" data-menos="${i}" aria-label="Quitar uno" type="button"><span class="material-symbols-outlined text-[18px]">remove</span></button>
          <span class="w-6 text-center text-on-surface font-semibold">${x.cantidad}</span>
          <button class="btn btn-secundario !h-8 !w-8 !p-0" data-mas="${i}" aria-label="Agregar uno" type="button"><span class="material-symbols-outlined text-[18px]">add</span></button>
        </div>
        <p class="w-16 text-right text-on-surface font-semibold text-sm">${money(x.precio * x.cantidad)}</p>
      </div>`).join("")}
    </div>
    <div>
      <span class="panel-label">Forma de pago</span>
      <div class="flex flex-wrap gap-2">${Object.entries(METODOS).filter(([id]) => METODOS_CAJA.includes(id)).map(([id, [t, ic]]) => `<button class="chip-opcion flex items-center gap-1" data-metodo="${id}" aria-pressed="${estado.metodo === id}" type="button"><span class="material-symbols-outlined text-[16px]">${ic}</span>${t}</button>`).join("")}</div>
    </div>
    <div class="grid ${esDueno() && barberosActivos.length > 1 ? "grid-cols-2" : "grid-cols-1"} gap-2">
      ${esDueno() && barberosActivos.length > 1 ? `<div><label class="panel-label" for="venta-barbero">¿Quién vendió?</label><select class="panel-input" id="venta-barbero">${barberosActivos.map((b) => `<option value="${b.id}" ${b.id === estado.resumen.yo.barbero_id ? "selected" : ""}>${escapeHtml(b.nombre)}</option>`).join("")}</select></div>` : ""}
      <div><label class="panel-label" for="venta-cliente">Cliente (opcional)</label><input class="panel-input" id="venta-cliente" maxlength="100" placeholder="Nombre"/></div>
    </div>
    <div class="flex gap-2">
      <button class="btn btn-secundario" id="vaciar-carrito" type="button" aria-label="Vaciar"><span class="material-symbols-outlined text-[18px]">delete</span></button>
      <button class="btn btn-primario flex-1 !h-12 text-base" id="cobrar" type="button"><span class="material-symbols-outlined">check_circle</span>Cobrar ${money(totalCarrito())}</button>
    </div>`;

  cont.querySelectorAll("[data-mas]").forEach((b) => b.addEventListener("click", () => {
    const x = estado.carrito[b.dataset.mas];
    if (x.max !== undefined && x.cantidad >= x.max) return aviso(`De ${x.descripcion} solo quedan ${x.max}.`, true);
    x.cantidad += 1;
    pintarCarrito();
  }));
  cont.querySelectorAll("[data-menos]").forEach((b) => b.addEventListener("click", () => {
    const i = parseInt(b.dataset.menos, 10);
    estado.carrito[i].cantidad -= 1;
    if (estado.carrito[i].cantidad <= 0) estado.carrito.splice(i, 1);
    pintarCarrito();
  }));
  cont.querySelectorAll("[data-precio]").forEach((inp) => inp.addEventListener("change", () => {
    const v = parseFloat(inp.value);
    estado.carrito[inp.dataset.precio].precio = Number.isFinite(v) && v >= 0 ? v : 0;
    pintarCarrito();
  }));
  cont.querySelectorAll("[data-metodo]").forEach((b) => b.addEventListener("click", () => {
    estado.metodo = b.dataset.metodo;
    cont.querySelectorAll("[data-metodo]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  }));
  $("vaciar-carrito").onclick = () => { estado.carrito = []; pintarCarrito(); };
  $("cobrar").onclick = cobrar;
}

async function cobrar() {
  const boton = $("cobrar");
  boton.disabled = true;
  const cuerpo = {
    metodo_pago: estado.metodo,
    cliente_nombre: $("venta-cliente").value.trim(),
    items: estado.carrito.map((x) => {
      const item = { tipo: x.tipo, cantidad: x.cantidad };
      if (x.producto) item.producto = x.producto;
      if (x.servicio) item.servicio = x.servicio;
      if (x.editable) item.precio_unitario = x.precio.toFixed(2);
      if (x.tipo === "otro") item.descripcion = x.descripcion;
      return item;
    }),
  };
  if ($("venta-barbero")) cuerpo.barbero = parseInt($("venta-barbero").value, 10);
  try {
    const venta = await api(`${P}/ventas/`, { method: "POST", body: JSON.stringify(cuerpo) });
    estado.carrito = [];
    estado.diaCaja = hoyISO();
    aviso(`¡Venta registrada! ${money(venta.total)} en ${(METODOS[venta.metodo_pago] || [venta.metodo_pago])[0].toLowerCase()}.`);
    renderCaja();
  } catch (err) {
    aviso(err.message, true);
    boton.disabled = false;
  }
}

async function cargarVentasDelDia() {
  const cont = $("caja-ventas");
  const dia = estado.diaCaja;
  const ventas = await api(`${P}/ventas/?desde=${dia}&hasta=${dia}`);
  const validas = ventas.filter((v) => !v.anulada);
  const total = validas.reduce((s, v) => s + parseFloat(v.total), 0);
  cont.innerHTML = `
    <div class="flex items-center justify-between gap-2 pt-2">
      <button class="btn btn-secundario !h-9" id="caja-dia-ant" aria-label="Día anterior"><span class="material-symbols-outlined">chevron_left</span></button>
      <div class="text-center">
        <p class="text-on-surface font-semibold">Ventas · ${fechaLarga(dia)}</p>
        <p class="text-[12px] text-on-surface-variant">${validas.length} venta(s) · <strong class="text-primary">${money(total)}</strong></p>
      </div>
      <button class="btn btn-secundario !h-9" id="caja-dia-sig" aria-label="Día siguiente" ${dia >= hoyISO() ? "disabled" : ""}><span class="material-symbols-outlined">chevron_right</span></button>
    </div>
    ${ventas.length ? ventas.map((v) => {
      const f = new Date(v.creada_en);
      return `<div class="panel-card !p-3 ${v.anulada ? "opacity-50" : ""}">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <p class="text-on-surface font-semibold text-sm">${v.items.map((i) => `${i.cantidad}× ${escapeHtml(i.descripcion)}`).join(", ")}</p>
            <p class="text-[12px] text-on-surface-variant">${f.toLocaleTimeString("es-EC", { hour: "2-digit", minute: "2-digit" })} · ${(METODOS[v.metodo_pago] || [v.metodo_pago])[0]}${v.barbero_nombre ? ` · ${escapeHtml(v.barbero_nombre)}` : ""}${v.cliente_nombre ? ` · ${escapeHtml(v.cliente_nombre)}` : ""}</p>
            ${v.anulada ? `<p class="text-[12px] text-error">Anulada${v.motivo_anulacion ? `: ${escapeHtml(v.motivo_anulacion)}` : ""}</p>` : ""}
          </div>
          <div class="text-right shrink-0">
            <p class="text-on-surface font-bold ${v.anulada ? "line-through" : ""}">${money(v.total)}</p>
            ${esDueno() && !v.anulada ? `<button class="text-[12px] text-error underline" data-anular="${v.id}" type="button">Anular</button>` : ""}
          </div>
        </div>
      </div>`;
    }).join("") : vacio("receipt_long", "No hay ventas este día.")}`;

  $("caja-dia-ant").onclick = () => { estado.diaCaja = sumarDias(dia, -1); cargarVentasDelDia(); };
  $("caja-dia-sig").onclick = () => { estado.diaCaja = sumarDias(dia, 1); cargarVentasDelDia(); };
  cont.querySelectorAll("[data-anular]").forEach((b) => b.addEventListener("click", async () => {
    const motivo = prompt("¿Por qué se anula esta venta? (los productos vuelven al stock)");
    if (motivo === null) return;
    try {
      await api(`${P}/ventas/${b.dataset.anular}/anular/`, { method: "POST", body: JSON.stringify({ motivo }) });
      aviso("Venta anulada. El stock se devolvió.");
      renderCaja();
    } catch (err) { aviso(err.message, true); }
  }));
}

// Pedidos de la tienda que los clientes apartaron desde la app (pagan al retirar).
async function cargarPedidosTienda() {
  const cont = $("caja-pedidos");
  if (!cont) return;
  const pedidos = await api(`${P}/pedidos/?estado=pendiente`).catch(() => []);
  if (!pedidos.length) { cont.innerHTML = ""; return; }
  cont.innerHTML = `
    <p class="panel-label !mb-0 flex items-center gap-1.5"><span class="material-symbols-outlined text-[16px] text-primary">shopping_bag</span>Pedidos por retirar (${pedidos.length})</p>
    ${pedidos.map((p) => `
      <div class="panel-card !p-3 space-y-2 border !border-primary-container/40">
        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <p class="text-on-surface font-semibold">#${p.id} · ${escapeHtml(p.cliente_nombre)}</p>
            <p class="text-[13px] text-on-surface-variant">${p.items.map((i) => `${i.cantidad}× ${escapeHtml(i.nombre)}`).join(", ")}</p>
            ${p.notas ? `<p class="text-[12px] text-secondary">Nota: ${escapeHtml(p.notas)}</p>` : ""}
            ${p.cliente_telefono ? `<a class="text-[12px] text-primary underline" href="https://wa.me/${telefonoWhatsapp(p.cliente_telefono)}" rel="noopener" target="_blank">WhatsApp</a>` : ""}
          </div>
          <p class="text-on-surface font-bold shrink-0">${money(p.total)}</p>
        </div>
        <div class="flex gap-2 items-center">
          <select class="panel-input !h-9 !w-auto text-sm" data-metodo-pedido="${p.id}" aria-label="Forma de pago">
            ${METODOS_CAJA.map((m) => `<option value="${m}">${METODOS[m][0]}</option>`).join("")}
          </select>
          <button class="btn btn-primario !h-9 flex-1" data-entregar="${p.id}" type="button"><span class="material-symbols-outlined text-[18px]">check</span>Entregado</button>
          <button class="btn btn-peligro !h-9" data-cancelar-pedido="${p.id}" type="button" aria-label="Cancelar pedido"><span class="material-symbols-outlined text-[18px]">close</span></button>
        </div>
      </div>`).join("")}`;
  cont.querySelectorAll("[data-entregar]").forEach((b) => b.addEventListener("click", async () => {
    const id = b.dataset.entregar;
    const metodo = cont.querySelector(`[data-metodo-pedido="${id}"]`).value;
    b.disabled = true;
    try {
      await api(`${P}/pedidos/${id}/entregar/`, { method: "POST", body: JSON.stringify({ metodo_pago: metodo }) });
      aviso("Pedido entregado y venta registrada.");
      renderCaja();
    } catch (err) { aviso(err.message, true); b.disabled = false; }
  }));
  cont.querySelectorAll("[data-cancelar-pedido]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Cancelar este pedido? Los productos vuelven al stock.")) return;
    try {
      await api(`${P}/pedidos/${b.dataset.cancelarPedido}/cancelar/`, { method: "POST" });
      aviso("Pedido cancelado. El stock se devolvió.");
      renderCaja();
    } catch (err) { aviso(err.message, true); }
  }));
}

// ======================================================================= productos (gestión)

async function renderProductos(editando = null) {
  const productos = await api(`${P}/productos/`);
  const e = editando ? productos.find((p) => p.id === editando) : null;
  const valor = (k, d = "") => (e ? e[k] : d);
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-producto">
      <p class="panel-label">${e ? `Editar ${escapeHtml(e.nombre)}` : "Nuevo producto"}</p>
      ${e ? `
      <div class="flex items-center gap-3">
        <div class="w-20 h-20 rounded-xl bg-surface-container-high overflow-hidden flex items-center justify-center shrink-0">
          ${e.imagen_url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(e.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary text-[32px]">add_photo_alternate</span>'}
        </div>
        <div class="flex flex-col gap-1.5">
          <label class="btn btn-secundario cursor-pointer"><span class="material-symbols-outlined text-[18px]">photo_camera</span>${e.imagen_url ? "Cambiar foto" : "Subir foto"}<input accept="image/*" class="hidden" id="prod-foto" type="file"/></label>
          ${e.imagen_url ? '<button class="text-[12px] text-error underline text-left" id="prod-quitar-foto" type="button">Quitar foto</button>' : ""}
        </div>
      </div>` : '<p class="text-[12px] text-on-surface-variant">Después de crearlo podrás subirle una foto.</p>'}
      <div><label class="panel-label" for="prod-nombre">Nombre</label><input class="panel-input" id="prod-nombre" maxlength="100" placeholder="Ej. Cera mate 100g" required value="${escapeHtml(valor("nombre"))}"/></div>
      <div><label class="panel-label" for="prod-desc">Descripción (opcional)</label><input class="panel-input" id="prod-desc" maxlength="300" value="${escapeHtml(valor("descripcion"))}"/></div>
      <div class="grid grid-cols-2 gap-2">
        <div><label class="panel-label" for="prod-precio">Precio de venta ($)</label><input class="panel-input" id="prod-precio" inputmode="decimal" min="0" required step="0.01" type="number" value="${valor("precio")}"/></div>
        <div><label class="panel-label" for="prod-costo">Te cuesta ($)</label><input class="panel-input" id="prod-costo" inputmode="decimal" min="0" step="0.01" type="number" value="${valor("costo", "0")}"/></div>
        <div><label class="panel-label" for="prod-stock">Unidades en stock</label><input class="panel-input" id="prod-stock" inputmode="numeric" min="0" required type="number" value="${valor("stock", "0")}"/></div>
        <div><label class="panel-label" for="prod-minimo">Avisarme cuando queden</label><input class="panel-input" id="prod-minimo" inputmode="numeric" min="0" type="number" value="${valor("stock_minimo", "2")}"/></div>
      </div>
      <label class="flex items-center gap-2 text-sm text-on-surface"><input class="accent-primary-container w-4 h-4" id="prod-visible" type="checkbox" ${!e || e.visible_para_clientes ? "checked" : ""}/> Mostrarlo a los clientes en mi página de reservas</label>
      <div class="flex gap-2">
        <button class="btn btn-primario flex-1" type="submit">${e ? "Guardar cambios" : "Agregar producto"}</button>
        ${e ? '<button class="btn btn-secundario" id="prod-cancelar" type="button">Cancelar</button>' : ""}
      </div>
    </form>
    <div class="space-y-2">
      ${productos.length ? productos.map((p) => `
        <div class="panel-card !p-3 flex items-center gap-3 ${p.activo ? "" : "opacity-50"}">
          <div class="w-14 h-14 rounded-xl bg-surface-container-high overflow-hidden flex items-center justify-center shrink-0">
            ${p.imagen_url ? `<img alt="" class="w-full h-full object-cover" loading="lazy" src="${escapeHtml(p.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary">inventory_2</span>'}
          </div>
          <div class="min-w-0 flex-1">
            <p class="text-on-surface font-semibold truncate">${escapeHtml(p.nombre)} ${p.activo ? "" : '<span class="chip bg-surface-variant text-on-surface-variant">Oculto</span>'}</p>
            <p class="text-sm text-on-surface-variant">${money(p.precio)} · ganas ${money(parseFloat(p.precio) - parseFloat(p.costo || 0))}</p>
            <span class="chip ${p.stock <= 0 ? "bg-error-container/60 text-error" : p.stock_bajo ? "bg-secondary/20 text-secondary" : "bg-tertiary/15 text-tertiary"}">${p.stock <= 0 ? "Agotado" : `${p.stock} en stock`}</span>
          </div>
          <div class="flex flex-col gap-1 shrink-0">
            <button class="btn btn-secundario !h-9" data-editar="${p.id}" aria-label="Editar"><span class="material-symbols-outlined text-[18px]">edit</span></button>
            ${p.activo
              ? `<button class="btn btn-peligro !h-9" data-ocultar="${p.id}" aria-label="Ocultar"><span class="material-symbols-outlined text-[18px]">visibility_off</span></button>`
              : `<button class="btn btn-secundario !h-9" data-mostrar="${p.id}" aria-label="Mostrar"><span class="material-symbols-outlined text-[18px]">visibility</span></button>`}
          </div>
        </div>`).join("") : vacio("inventory_2", "Todavía no tienes productos. Agrega el primero arriba.")}
    </div>`;

  $("form-producto").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const cuerpo = {
      nombre: $("prod-nombre").value, descripcion: $("prod-desc").value,
      precio: $("prod-precio").value, costo: $("prod-costo").value || "0",
      stock: parseInt($("prod-stock").value, 10) || 0, stock_minimo: parseInt($("prod-minimo").value, 10) || 0,
      visible_para_clientes: $("prod-visible").checked,
    };
    try {
      const p = await api(e ? `${P}/productos/${e.id}/` : `${P}/productos/`, { method: e ? "PATCH" : "POST", body: JSON.stringify(cuerpo) });
      aviso(e ? "Cambios guardados." : "Producto agregado. Ahora puedes subirle una foto.");
      renderProductos(e ? null : p.id);
    } catch (err) { aviso(err.message, true); }
  });
  if ($("prod-cancelar")) $("prod-cancelar").onclick = () => renderProductos();
  if ($("prod-foto")) $("prod-foto").onchange = async (ev) => {
    const archivo = ev.target.files[0];
    if (!archivo) return;
    try {
      await subirFoto(`${P}/productos/${e.id}/imagen/`, archivo, 800);
      aviso("Foto guardada.");
      renderProductos(e.id);
    } catch (err) { aviso(err.message, true); }
  };
  if ($("prod-quitar-foto")) $("prod-quitar-foto").onclick = async () => {
    await api(`${P}/productos/${e.id}/imagen/`, { method: "DELETE" });
    renderProductos(e.id);
  };
  document.querySelectorAll("[data-editar]").forEach((b) => b.addEventListener("click", () => {
    renderProductos(parseInt(b.dataset.editar, 10));
    window.scrollTo({ top: 0, behavior: "smooth" });
  }));
  document.querySelectorAll("[data-ocultar]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Ocultar este producto? Ya no aparecerá en la caja ni para los clientes.")) return;
    await api(`${P}/productos/${b.dataset.ocultar}/`, { method: "DELETE" });
    renderProductos();
  }));
  document.querySelectorAll("[data-mostrar]").forEach((b) => b.addEventListener("click", async () => {
    await api(`${P}/productos/${b.dataset.mostrar}/`, { method: "PATCH", body: JSON.stringify({ activo: true }) });
    renderProductos();
  }));
}

// ======================================================================= personalizar

async function renderPersonalizar() {
  const a = await api(`${P}/ajustes/`);
  let temaElegido = a.tema;
  const vistaPrevia = () => `
    <div class="relative h-40 rounded-2xl overflow-hidden ${a.portada_url ? "" : "brillo-marca"}">
      ${a.portada_url ? `<img alt="" class="absolute inset-0 w-full h-full object-cover" src="${escapeHtml(a.portada_url)}"/>` : ""}
      <div class="absolute inset-0 bg-gradient-to-t ${a.portada_url ? "from-black/85 via-black/30" : "from-black/45 via-black/10"} to-transparent"></div>
      <div class="absolute inset-x-0 bottom-0 p-4 flex items-end gap-3">
        <img alt="" class="w-14 h-14 rounded-full object-cover bg-surface-container-high ring-2 ring-white/25" src="${escapeHtml(a.logo_url || LOGO_POR_DEFECTO)}"/>
        <div class="min-w-0">
          <p class="font-headline-md text-headline-md text-white leading-tight truncate" id="prev-nombre">${escapeHtml(a.nombre)}</p>
          <p class="text-[13px] text-white/80 truncate" id="prev-eslogan">${escapeHtml(a.eslogan || "")}</p>
        </div>
      </div>
    </div>`;

  $("contenido-gestion").innerHTML = `
    <p class="text-sm text-on-surface-variant">Así te ven tus clientes cuando abren tu link de reservas.</p>
    <div id="vista-previa">${vistaPrevia()}</div>
    <div class="grid grid-cols-2 gap-2">
      <div class="panel-card !p-3 space-y-2">
        <p class="panel-label !mb-0">Logo</p>
        <label class="btn btn-secundario w-full cursor-pointer"><span class="material-symbols-outlined text-[18px]">upload</span>Subir<input accept="image/*" class="hidden" data-foto="logo" type="file"/></label>
        ${a.logo_url ? '<button class="text-[12px] text-error underline" data-quitar="logo" type="button">Quitar</button>' : '<p class="text-[11px] text-on-surface-variant">Cuadrado, se ve redondo</p>'}
      </div>
      <div class="panel-card !p-3 space-y-2">
        <p class="panel-label !mb-0">Foto de portada</p>
        <label class="btn btn-secundario w-full cursor-pointer"><span class="material-symbols-outlined text-[18px]">add_photo_alternate</span>Subir<input accept="image/*" class="hidden" data-foto="portada" type="file"/></label>
        ${a.portada_url ? '<button class="text-[12px] text-error underline" data-quitar="portada" type="button">Quitar</button>' : '<p class="text-[11px] text-on-surface-variant">Tu local por dentro</p>'}
      </div>
    </div>
    <div class="panel-card !p-3 flex gap-3">
      <div class="w-20 h-36 rounded-xl overflow-hidden bg-surface-container-high shrink-0 flex items-center justify-center">
        ${a.fondo_login_url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(a.fondo_login_url)}"/>` : '<span class="material-symbols-outlined text-on-surface-variant text-[28px]">wallpaper</span>'}
      </div>
      <div class="space-y-2 min-w-0">
        <p class="text-on-surface font-semibold">Fondo de la pantalla de inicio de sesión</p>
        <p class="text-[12px] text-on-surface-variant">Imagen vertical (como la pantalla del celular), <strong>sin logo ni letras</strong>: tu logo y tu nombre se ponen encima solos.</p>
        <div class="flex items-center gap-3">
          <label class="btn btn-secundario !h-9 cursor-pointer"><span class="material-symbols-outlined text-[18px]">upload</span>${a.fondo_login_url ? "Cambiar" : "Subir"}<input accept="image/*" class="hidden" data-foto="fondo_login" type="file"/></label>
          ${a.fondo_login_url ? '<button class="text-[12px] text-error underline" data-quitar="fondo_login" type="button">Quitar</button>' : ""}
        </div>
      </div>
    </div>
    <div class="panel-card !p-3 space-y-2">
      <p class="text-on-surface font-semibold">Fondo de la app (página de servicios)</p>
      <p class="text-[12px] text-on-surface-variant">Una foto de tu barbería en acción. Sube una horizontal para computadora y una vertical para celular.</p>
      <div class="grid grid-cols-2 gap-2">
        ${[["fondo_pc", "Computadora (horizontal)", a.fondo_pc_url, "h-20"], ["fondo_movil", "Celular (vertical)", a.fondo_movil_url, "h-32"], ["foto_lateral", "Foto al lado de la Agenda (PC, vertical)", a.foto_lateral_url, "h-32"]].map(([campo, texto, url, alto]) => `
        <div class="space-y-1.5">
          <div class="${alto} rounded-xl overflow-hidden bg-surface-container-high flex items-center justify-center">
            ${url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(url)}"/>` : '<span class="material-symbols-outlined text-on-surface-variant">wallpaper</span>'}
          </div>
          <p class="text-[11px] text-on-surface-variant">${texto}</p>
          <div class="flex items-center gap-2">
            <label class="btn btn-secundario !h-8 !text-[12px] cursor-pointer">${url ? "Cambiar" : "Subir"}<input accept="image/*" class="hidden" data-foto="${campo}" type="file"/></label>
            ${url ? `<button class="text-[12px] text-error underline" data-quitar="${campo}" type="button">Quitar</button>` : ""}
          </div>
        </div>`).join("")}
      </div>
    </div>
    <form class="panel-card space-y-3" id="form-marca">
      <div><label class="panel-label" for="marca-nombre">Nombre de la barbería</label><input class="panel-input" id="marca-nombre" maxlength="120" required value="${escapeHtml(a.nombre)}"/></div>
      <div><label class="panel-label" for="marca-eslogan">Frase corta (opcional)</label><input class="panel-input" id="marca-eslogan" maxlength="120" placeholder="Ej. Estilo clásico, corte moderno" value="${escapeHtml(a.eslogan || "")}"/></div>
      <div><span class="panel-label">Redes sociales de la barbería</span>${camposRedes("marca", a)}</div>
      <div>
        <span class="panel-label">Color de tu marca</span>
        <div class="grid grid-cols-4 gap-2">${a.temas.map((t) => `
          <button class="rounded-xl p-2 flex flex-col items-center gap-1 border-2 ${t.id === temaElegido ? "border-white/70" : "border-transparent"} bg-surface-container-high/60" data-tema="${t.id}" type="button" aria-pressed="${t.id === temaElegido}">
            <span class="w-8 h-8 rounded-full shadow-inner" style="background:${t.muestra}"></span>
            <span class="text-[11px] text-on-surface">${t.nombre}</span>
          </button>`).join("")}</div>
      </div>
      <button class="btn btn-primario w-full" type="submit">Guardar</button>
    </form>`;

  $("marca-nombre").oninput = (e) => { $("prev-nombre").textContent = e.target.value; };
  $("marca-eslogan").oninput = (e) => { $("prev-eslogan").textContent = e.target.value; };
  document.querySelectorAll("[data-tema]").forEach((b) => b.addEventListener("click", () => {
    temaElegido = b.dataset.tema;
    document.querySelectorAll("[data-tema]").forEach((x) => {
      const elegido = x === b;
      x.setAttribute("aria-pressed", String(elegido));
      x.classList.toggle("border-white/70", elegido);
      x.classList.toggle("border-transparent", !elegido);
    });
    aplicarColores(a.temas.find((t) => t.id === temaElegido).colores); // vista previa en vivo
  }));
  document.querySelectorAll("[data-foto]").forEach((inp) => inp.addEventListener("change", async () => {
    const archivo = inp.files[0];
    if (!archivo) return;
    const campo = inp.dataset.foto;
    aviso("Subiendo foto…");
    try {
      await subirFoto(`${P}/marca/${campo}/`, archivo, campo === "logo" ? 512 : 1800);
      estado.resumen = await api(`${P}/resumen/`);
      pintarCabecera();
      aviso({ logo: "Logo actualizado.", portada: "Portada actualizada.", fondo_login: "Fondo del inicio de sesión actualizado.", fondo_pc: "Fondo para computadora actualizado.", fondo_movil: "Fondo para celular actualizado.", foto_lateral: "Foto de la Agenda actualizada." }[campo]);
      renderPersonalizar();
    } catch (err) { aviso(err.message, true); }
  }));
  document.querySelectorAll("[data-quitar]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Quitar esta foto?")) return;
    await api(`${P}/marca/${b.dataset.quitar}/`, { method: "DELETE" });
    estado.resumen = await api(`${P}/resumen/`);
    pintarCabecera();
    renderPersonalizar();
  }));
  $("form-marca").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api(`${P}/ajustes/`, {
        method: "PATCH",
        body: JSON.stringify({ nombre: $("marca-nombre").value, eslogan: $("marca-eslogan").value, tema: temaElegido, ...leerRedes("marca") }),
      });
      estado.resumen = await api(`${P}/resumen/`);
      pintarCabecera();
      aviso("¡Listo! Tu barbería ya se ve con su nueva imagen.");
    } catch (err) { aviso(err.message, true); }
  });
}

// ======================================================================= mi cuenta

async function renderMiCuenta() {
  const c = await api(`${P}/mi-cuenta/`);
  $("contenido-gestion").innerHTML = `
    ${c.barbero_id ? `
    <div class="panel-card flex items-center gap-4">
      <img alt="" class="w-20 h-20 rounded-full object-cover bg-surface-container-high ring-2 ring-primary-container/40" src="${escapeHtml(c.foto_url || LOGO_POR_DEFECTO)}"/>
      <div class="space-y-1.5">
        <p class="text-on-surface font-semibold">Tu foto de perfil</p>
        <p class="text-[12px] text-on-surface-variant">La ven los clientes al elegir con quién atenderse.</p>
        <div class="flex gap-2 items-center">
          <label class="btn btn-secundario !h-9 cursor-pointer"><span class="material-symbols-outlined text-[18px]">photo_camera</span>${c.foto_url ? "Cambiar" : "Subir foto"}<input accept="image/*" class="hidden" id="cuenta-foto" type="file"/></label>
          ${c.foto_url ? '<button class="text-[12px] text-error underline" id="cuenta-quitar-foto" type="button">Quitar</button>' : ""}
        </div>
      </div>
    </div>` : ""}
    <form class="panel-card space-y-3" id="form-cuenta">
      <div><label class="panel-label" for="cuenta-nombre">Tu nombre</label><input class="panel-input" id="cuenta-nombre" maxlength="150" value="${escapeHtml(c.nombre || "")}"/></div>
      ${c.nombre_barbero !== null ? `<div><label class="panel-label" for="cuenta-barbero">Nombre que ven los clientes al reservar</label><input class="panel-input" id="cuenta-barbero" maxlength="80" required value="${escapeHtml(c.nombre_barbero)}"/><p class="text-[12px] text-on-surface-variant mt-1">Puede ser tu apodo, ej. "Jean El Barbero".</p></div>` : ""}
      ${c.barbero_id ? `
      <div><label class="panel-label" for="cuenta-especialidad">Tu especialidad (opcional)</label><input class="panel-input" id="cuenta-especialidad" maxlength="80" placeholder="Ej. Fades, barba y diseños" value="${escapeHtml(c.especialidad || "")}"/></div>
      <div><span class="panel-label">Tus redes sociales</span>${camposRedes("cuenta", c)}</div>` : ""}
      <div><label class="panel-label" for="cuenta-telefono">Teléfono</label><input class="panel-input" id="cuenta-telefono" maxlength="20" type="tel" value="${escapeHtml(c.telefono || "")}"/></div>
      <div><span class="panel-label">Correo</span><p class="text-on-surface text-sm">${escapeHtml(c.email)}</p></div>
      <button class="btn btn-primario w-full" type="submit">Guardar</button>
    </form>
    <div class="panel-card text-sm text-on-surface-variant space-y-1">
      <p class="text-on-surface font-semibold flex items-center gap-1"><span class="material-symbols-outlined text-[18px] text-primary">lock</span>Contraseña</p>
      <p>Para cambiarla, cierra sesión y toca "Activar cuenta / olvidé mi contraseña": te llega un código a tu correo.</p>
    </div>`;
  $("form-cuenta").addEventListener("submit", async (e) => {
    e.preventDefault();
    const cuerpo = { nombre: $("cuenta-nombre").value, telefono: $("cuenta-telefono").value };
    if ($("cuenta-barbero")) cuerpo.nombre_barbero = $("cuenta-barbero").value;
    if ($("cuenta-especialidad")) Object.assign(cuerpo, { especialidad: $("cuenta-especialidad").value, ...leerRedes("cuenta") });
    try {
      await api(`${P}/mi-cuenta/`, { method: "PATCH", body: JSON.stringify(cuerpo) });
      [estado.resumen, estado.barberos] = await Promise.all([api(`${P}/resumen/`), api(`${P}/barberos/`)]);
      pintarCabecera();
      aviso("Datos guardados.");
    } catch (err) { aviso(err.message, true); }
  });
  if ($("cuenta-foto")) $("cuenta-foto").onchange = async (ev) => {
    const archivo = ev.target.files[0];
    if (!archivo) return;
    try {
      await subirFoto(`${P}/barberos/${c.barbero_id}/foto/`, archivo, 600);
      aviso("Foto de perfil guardada.");
      renderMiCuenta();
    } catch (err) { aviso(err.message, true); }
  };
  if ($("cuenta-quitar-foto")) $("cuenta-quitar-foto").onclick = async () => {
    await api(`${P}/barberos/${c.barbero_id}/foto/`, { method: "DELETE" });
    renderMiCuenta();
  };
}

// ======================================================================= trabajos (portafolio)

async function renderTrabajos() {
  const trabajos = await api(`${P}/trabajos/`);
  const activos = estado.barberos.filter((b) => b.activo);
  const miId = estado.resumen.yo.barbero_id;
  if (!esDueno() && !miId) {
    $("contenido-gestion").innerHTML = vacio("photo_library", "Tu cuenta no tiene perfil de barbero.");
    return;
  }
  $("contenido-gestion").innerHTML = `
    <form class="panel-card space-y-3" id="form-trabajo">
      <p class="text-sm text-on-surface-variant">Sube fotos de tus mejores cortes. Los clientes las ven en tu perfil al reservar y en la página de la barbería: ayudan a que te elijan.</p>
      <label class="flex flex-col items-center justify-center gap-1 h-36 rounded-xl border-2 border-dashed border-primary-container/40 bg-primary-container/5 cursor-pointer" id="zona-foto">
        <span class="material-symbols-outlined text-primary text-[36px]">add_a_photo</span>
        <span class="text-sm text-on-surface font-semibold" id="texto-foto">Toca para elegir la foto</span>
        <input accept="image/*" class="hidden" id="trabajo-foto" type="file"/>
      </label>
      <div><label class="panel-label" for="trabajo-desc">¿Qué corte es? (opcional)</label><input class="panel-input" id="trabajo-desc" maxlength="80" placeholder="Ej. Mid fade con diseño"/></div>
      ${esDueno() ? `<div><label class="panel-label" for="trabajo-barbero">¿De quién es el trabajo?</label><select class="panel-input" id="trabajo-barbero">
        ${activos.map((b) => `<option value="${b.id}" ${b.id === miId ? "selected" : ""}>${escapeHtml(b.nombre)}</option>`).join("")}
        <option value="">Del local (referencia / tendencia)</option>
      </select></div>` : ""}
      <button class="btn btn-primario w-full" type="submit"><span class="material-symbols-outlined text-[18px]">upload</span>Publicar foto</button>
    </form>
    ${trabajos.length ? `<div class="grid grid-cols-3 gap-2">${trabajos.map((t) => `
      <div class="relative aspect-square rounded-xl overflow-hidden bg-surface-container-high">
        <img alt="" class="w-full h-full object-cover" loading="lazy" src="${escapeHtml(t.url)}"/>
        <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 to-transparent p-1.5">
          <p class="text-[10px] text-white truncate">${escapeHtml(t.descripcion || "")}</p>
          ${esDueno() ? `<p class="text-[10px] text-white/70 truncate">${escapeHtml(t.barbero_nombre || "Del local")}</p>` : ""}
        </div>
        <button class="absolute top-1 right-1 w-7 h-7 rounded-full bg-black/60 text-white flex items-center justify-center" data-borrar-trabajo="${t.id}" aria-label="Borrar foto"><span class="material-symbols-outlined text-[16px]">delete</span></button>
      </div>`).join("")}</div>` : vacio("photo_library", "Todavía no hay fotos. ¡Sube la primera!")}`;

  $("trabajo-foto").onchange = (ev) => {
    const archivo = ev.target.files[0];
    $("texto-foto").textContent = archivo ? `📷 ${archivo.name}` : "Toca para elegir la foto";
  };
  $("form-trabajo").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const archivo = $("trabajo-foto").files[0];
    if (!archivo) return aviso("Primero elige la foto.", true);
    const boton = ev.target.querySelector("button[type=submit]");
    boton.disabled = true;
    try {
      const blob = await achicarImagen(archivo, 1200);
      const datos = new FormData();
      datos.append("imagen", blob, blob.type === "image/webp" ? "foto.webp" : "foto.jpg");
      datos.append("descripcion", $("trabajo-desc").value);
      if ($("trabajo-barbero")) datos.append("barbero", $("trabajo-barbero").value);
      await api(`${P}/trabajos/`, { method: "POST", body: datos });
      aviso("¡Foto publicada! Tus clientes ya la ven.");
      renderTrabajos();
    } catch (err) {
      aviso(err.message, true);
      boton.disabled = false;
    }
  });
  document.querySelectorAll("[data-borrar-trabajo]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Borrar esta foto?")) return;
    try {
      await api(`${P}/trabajos/${b.dataset.borrarTrabajo}/`, { method: "DELETE" });
      renderTrabajos();
    } catch (err) { aviso(err.message, true); }
  }));
}

function camposRedes(prefijo, datos) {
  const campo = (clave, etiqueta, ejemplo) => `<div><label class="panel-label" for="${prefijo}-${clave}">${etiqueta}</label>
    <div class="relative"><span class="absolute left-3 top-1/2 -translate-y-1/2 text-on-surface-variant text-sm">@</span>
    <input class="panel-input !pl-7" id="${prefijo}-${clave}" maxlength="60" placeholder="${ejemplo}" value="${escapeHtml((datos && datos[clave]) || "")}"/></div></div>`;
  return `<div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
    ${campo("instagram", "Instagram", "tu_usuario")}
    ${campo("tiktok", "TikTok", "tu_usuario")}
    ${campo("facebook", "Facebook", "tu.pagina")}
  </div>
  <p class="text-[11px] text-on-surface-variant">Escribe solo tu usuario (o pega el link de tu perfil). Los clientes verán botones para ir a tus redes.</p>`;
}

function leerRedes(prefijo) {
  return {
    instagram: $(`${prefijo}-instagram`).value,
    tiktok: $(`${prefijo}-tiktok`).value,
    facebook: $(`${prefijo}-facebook`).value,
  };
}

iniciar();
