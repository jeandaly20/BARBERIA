// Configuración y utilidades compartidas por todas las páginas (cliente y panel).
const API_BASE = "/api";

// El panel del equipo (/panel/) y la app del cliente (/b/<barbería>/) guardan su sesión por
// separado: cerrar sesión en una no cierra la otra, aunque se usen en el mismo teléfono (ej. el
// dueño que también reserva como cliente, o el celular del local que usan barberos y clientes).
const PREFIJO_SESION = location.pathname.startsWith("/panel") ? "panel_" : "";
const CLAVE_ACCESS = `${PREFIJO_SESION}access_token`;
const CLAVE_REFRESH = `${PREFIJO_SESION}refresh_token`;

// Con "Recordarme" la sesión va en localStorage (queda guardada); sin él, en sessionStorage
// (se borra al cerrar el navegador).
function almacenActual() {
  return sessionStorage.getItem(CLAVE_REFRESH) ? sessionStorage : localStorage;
}

function getAccessToken() {
  return almacenActual().getItem(CLAVE_ACCESS);
}

function getRefreshToken() {
  return almacenActual().getItem(CLAVE_REFRESH);
}

function setTokens({ access, refresh }, recordar) {
  // recordar: true/false al iniciar sesión; sin indicar (al renovar) sigue donde estaba.
  const destino = recordar === undefined ? almacenActual() : recordar ? localStorage : sessionStorage;
  const otro = destino === localStorage ? sessionStorage : localStorage;
  if (recordar !== undefined) {
    otro.removeItem(CLAVE_ACCESS);
    otro.removeItem(CLAVE_REFRESH);
  }
  destino.setItem(CLAVE_ACCESS, access);
  if (refresh) destino.setItem(CLAVE_REFRESH, refresh);
}

function clearTokens() {
  [localStorage, sessionStorage].forEach((a) => {
    a.removeItem(CLAVE_ACCESS);
    a.removeItem(CLAVE_REFRESH);
  });
}

// Escapa texto antes de meterlo en innerHTML. TODO dato que venga de usuarios (nombres,
// teléfonos, servicios, motivos...) pasa por aquí: si alguien escribe <script> en su nombre,
// se muestra como texto y no se ejecuta en el teléfono del barbero (evita ataques XSS).
function escapeHtml(valor) {
  return String(valor ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// fetch con el token de sesión. Si el token venció, lo renueva una vez con el refresh token
// (que también se rota) y repite la petición. Si no se puede, devuelve la respuesta 401.
let renovando = null;
async function renovarSesion() {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  if (!renovando) {
    renovando = fetch(`${API_BASE}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
    })
      .then(async (r) => {
        if (!r.ok) return false;
        setTokens(await r.json());
        return true;
      })
      .finally(() => { renovando = null; });
  }
  return renovando;
}

async function apiFetch(url, opciones = {}) {
  const hacer = () => {
    const headers = { ...(opciones.headers || {}) };
    const token = getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (opciones.body && !(opciones.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    return fetch(url, { ...opciones, headers });
  };
  let resp = await hacer();
  if (resp.status === 401 && (await renovarSesion())) {
    resp = await hacer();
  }
  return resp;
}

// Primer mensaje de error legible de una respuesta de la API (DRF devuelve varios formatos).
function mensajeDeError(data, porDefecto = "Ocurrió un error. Intenta de nuevo.") {
  if (!data) return porDefecto;
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return mensajeDeError(data[0], porDefecto);
  if (data.detail) return data.detail;
  const primero = Object.values(data)[0];
  return primero ? mensajeDeError(primero, porDefecto) : porDefecto;
}

async function cerrarSesion() {
  const refresh = getRefreshToken();
  if (refresh) {
    try {
      await apiFetch(`${API_BASE}/auth/logout/`, { method: "POST", body: JSON.stringify({ refresh }) });
    } catch (e) {
      /* sin conexión: igual se borran los tokens locales */
    }
  }
  clearTokens();
}

// Datos de la barbería de esta página (solo en las páginas del cliente, /b/<slug>/...): nombre,
// slug, tarifa de reserva, horario y barberos. El panel no los tiene.
const _datosBarberia = document.getElementById("barberia-data");
const BARBERIA = _datosBarberia ? JSON.parse(_datosBarberia.textContent) : null;
const APP_BASE = BARBERIA ? BARBERIA.app_base : "";
const API_BARBERIA = BARBERIA ? `${API_BASE}/barberias/${BARBERIA.slug}` : "";
const TARIFA_RESERVA = BARBERIA ? parseFloat(BARBERIA.tarifa_reserva) : 0;

// Horario general del local en una fecha (Date), o null si ese día no abre.
// En el backend dia_semana va de 0=lunes a 6=domingo; Date.getDay() va de 0=domingo a 6=sábado.
function horarioDelDia(fecha) {
  if (!BARBERIA) return null;
  const diaSemana = (fecha.getDay() + 6) % 7;
  const h = BARBERIA.horario.find((x) => x.dia_semana === diaSemana);
  return h && h.abierto ? h : null;
}

function horaAMinutosHHMM(hhmm) {
  if (!hhmm) return null;
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

// Botón de "ojo" para ver la contraseña que se está escribiendo. Se agrega solo a los campos
// marcados con data-ver-clave, así no se duplica en los que ya traen su propio botón.
function agregarBotonVerClave(input) {
  const envoltura = document.createElement("div");
  envoltura.style.position = "relative";
  envoltura.style.width = "100%";
  input.parentNode.insertBefore(envoltura, input);
  envoltura.appendChild(input);
  input.style.paddingRight = "2.75rem";

  const boton = document.createElement("button");
  boton.type = "button";
  boton.setAttribute("aria-label", "Mostrar contraseña");
  boton.style.cssText = "position:absolute;right:.5rem;top:50%;transform:translateY(-50%);display:flex;align-items:center;color:#a08e7a;";
  boton.innerHTML = '<span class="material-symbols-outlined" style="font-size:20px">visibility_off</span>';
  boton.addEventListener("click", () => {
    const mostrar = input.type === "password";
    input.type = mostrar ? "text" : "password";
    boton.firstChild.textContent = mostrar ? "visibility" : "visibility_off";
    boton.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
    input.focus();
  });
  envoltura.appendChild(boton);
}

document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("input[data-ver-clave]").forEach(agregarBotonVerClave);
});

// Servicios y extras de la barbería: vienen dentro de la página (sin esperar otro pedido al
// servidor). Si por algo no están, se piden a la API como antes.
async function catalogoBarberia() {
  if (BARBERIA && Array.isArray(BARBERIA.servicios) && Array.isArray(BARBERIA.extras)) {
    return { servicios: BARBERIA.servicios, extras: BARBERIA.extras };
  }
  const [s, e] = await Promise.all([
    fetch(`${API_BARBERIA}/servicios/`).then((r) => r.json()).catch(() => []),
    fetch(`${API_BARBERIA}/extras/`).then((r) => r.json()).catch(() => []),
  ]);
  return { servicios: s, extras: e };
}

// Links a redes sociales. Se guardan solo los usuarios y el link se arma aquí con el dominio
// oficial de cada red, así nunca lleva a otra página.
const REDES = {
  instagram: { nombre: "Instagram", url: (u) => `https://instagram.com/${encodeURIComponent(u)}`, color: "#E1306C" },
  tiktok: { nombre: "TikTok", url: (u) => `https://www.tiktok.com/@${encodeURIComponent(u)}`, color: "#25F4EE" },
  facebook: { nombre: "Facebook", url: (u) => `https://facebook.com/${encodeURIComponent(u)}`, color: "#1877F2" },
};

function enlacesRedes(obj, extraWhatsapp = "") {
  const links = Object.entries(REDES)
    .filter(([clave]) => obj && obj[clave])
    .map(([clave, red]) => `
      <a class="inline-flex items-center gap-1.5 h-9 px-3 rounded-full bg-white/10 hover:bg-white/15 text-[12px] font-semibold text-white" href="${red.url(obj[clave])}" rel="noopener" target="_blank">
        <span class="w-2 h-2 rounded-full" style="background:${red.color}"></span>${red.nombre}
      </a>`);
  if (extraWhatsapp) {
    let num = String(extraWhatsapp).replace(/\D/g, "");
    if (num.startsWith("0")) num = "593" + num.slice(1);
    if (num) links.push(`
      <a class="inline-flex items-center gap-1.5 h-9 px-3 rounded-full bg-white/10 hover:bg-white/15 text-[12px] font-semibold text-white" href="https://wa.me/${num}" rel="noopener" target="_blank">
        <span class="w-2 h-2 rounded-full" style="background:#25D366"></span>WhatsApp
      </a>`);
  }
  return links.join("");
}

// Visor de fotos a pantalla completa (galería de trabajos). fotos: [{url, descripcion, barbero}]
function abrirVisor(fotos, indice = 0) {
  if (!fotos.length) return;
  let i = indice;
  const capa = document.createElement("div");
  capa.className = "fixed inset-0 z-[100] bg-black/95 flex flex-col";
  capa.setAttribute("role", "dialog");
  capa.setAttribute("aria-modal", "true");
  const pintar = () => {
    const f = fotos[i];
    capa.innerHTML = `
      <div class="flex items-center justify-between p-3 text-white">
        <span class="text-sm text-white/70">${i + 1} / ${fotos.length}</span>
        <button class="w-10 h-10 rounded-full bg-white/10 flex items-center justify-center" data-cerrar aria-label="Cerrar"><span class="material-symbols-outlined">close</span></button>
      </div>
      <div class="flex-1 flex items-center justify-center relative px-2 min-h-0">
        <img alt="${escapeHtml(f.descripcion || "Trabajo")}" class="max-h-full max-w-full object-contain rounded-lg" src="${escapeHtml(f.url)}"/>
        ${fotos.length > 1 ? `
        <button class="absolute left-2 w-11 h-11 rounded-full bg-black/50 text-white flex items-center justify-center" data-mover="-1" aria-label="Anterior"><span class="material-symbols-outlined">chevron_left</span></button>
        <button class="absolute right-2 w-11 h-11 rounded-full bg-black/50 text-white flex items-center justify-center" data-mover="1" aria-label="Siguiente"><span class="material-symbols-outlined">chevron_right</span></button>` : ""}
      </div>
      <div class="p-4 text-center text-white">
        ${f.descripcion ? `<p class="font-semibold">${escapeHtml(f.descripcion)}</p>` : ""}
        ${f.barbero ? `<p class="text-sm text-white/70">por ${escapeHtml(f.barbero)}</p>` : ""}
      </div>`;
    capa.querySelector("[data-cerrar]").onclick = cerrar;
    capa.querySelectorAll("[data-mover]").forEach((b) => (b.onclick = (e) => {
      e.stopPropagation();
      i = (i + parseInt(b.dataset.mover, 10) + fotos.length) % fotos.length;
      pintar();
    }));
  };
  const teclas = (e) => {
    if (e.key === "Escape") cerrar();
    if (e.key === "ArrowRight" && fotos.length > 1) { i = (i + 1) % fotos.length; pintar(); }
    if (e.key === "ArrowLeft" && fotos.length > 1) { i = (i - 1 + fotos.length) % fotos.length; pintar(); }
  };
  function cerrar() {
    document.removeEventListener("keydown", teclas);
    capa.remove();
    document.body.style.overflow = "";
  }
  document.addEventListener("keydown", teclas);
  document.body.style.overflow = "hidden";
  pintar();
  document.body.appendChild(capa);
}

function miniaturasTrabajos(fotos, atributo) {
  return fotos.map((f, i) => `
    <button class="relative aspect-square rounded-xl overflow-hidden bg-surface-container-high group" ${atributo}="${i}" type="button">
      <img alt="${escapeHtml(f.descripcion || "Trabajo")}" class="w-full h-full object-cover group-active:scale-95 transition-transform" loading="lazy" src="${escapeHtml(f.url)}"/>
      ${f.descripcion ? `<span class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/80 to-transparent p-1.5 text-[10px] text-white text-left truncate">${escapeHtml(f.descripcion)}</span>` : ""}
    </button>`).join("");
}

// ---------------------------------------------------------------- carrito de la tienda
// Un solo carrito por barbería, guardado en el teléfono. Lo usan la Tienda y "Llévate también"
// en Servicios: lo que el cliente agrega en un lado aparece en el otro.
const CLAVE_CARRITO = BARBERIA ? `carrito_${BARBERIA.slug}` : null;

function carritoLeer() {
  if (!CLAVE_CARRITO) return {};
  try {
    const datos = JSON.parse(localStorage.getItem(CLAVE_CARRITO) || "{}");
    // Solo productos que siguen a la venta, y nunca más de lo que hay.
    const limpio = {};
    Object.entries(datos).forEach(([id, n]) => {
      const p = (BARBERIA.productos || []).find((x) => x.id === parseInt(id, 10));
      const cantidad = Math.min(parseInt(n, 10) || 0, p ? p.maximo : 0);
      if (p && cantidad > 0) limpio[id] = cantidad;
    });
    return limpio;
  } catch (e) {
    return {};
  }
}

function carritoGuardar(carrito) {
  if (!CLAVE_CARRITO) return;
  try {
    localStorage.setItem(CLAVE_CARRITO, JSON.stringify(carrito));
  } catch (e) { /* sin espacio o modo privado: el carrito vive solo en esta página */ }
  pintarInsigniaCarrito();
}

function carritoUnidades(carrito = carritoLeer()) {
  return Object.values(carrito).reduce((s, n) => s + n, 0);
}

function carritoTotal(carrito = carritoLeer()) {
  return Object.entries(carrito).reduce((s, [id, n]) => {
    const p = (BARBERIA.productos || []).find((x) => x.id === parseInt(id, 10));
    return s + (p ? parseFloat(p.precio) * n : 0);
  }, 0);
}

function pintarInsigniaCarrito() {
  const insignia = document.getElementById("insignia-carrito");
  if (!insignia) return;
  const n = carritoUnidades();
  insignia.textContent = n;
  insignia.classList.toggle("hidden", !n);
}

document.addEventListener("DOMContentLoaded", pintarInsigniaCarrito);
