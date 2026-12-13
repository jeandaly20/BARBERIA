// Paso 2 de la reserva: elegir barbero, día y hora. El cliente siempre elige con quién se
// atiende (si solo hay un barbero para ese servicio, se elige solo).
// Los turnos (libres y ocupados) los calcula el servidor; aquí solo se dibujan.
// Si se entra directo a Agenda (desde la barra de abajo) sin haber elegido servicio, se toma el
// primero de la barbería y se muestra arriba con un botón para cambiarlo, en vez de devolver al
// cliente a la página anterior.
let seleccion = JSON.parse(sessionStorage.getItem("reserva_seleccion") || "null");
if (!seleccion || seleccion.barberia !== BARBERIA.slug) seleccion = null;
let servicioDeLaCita = null;

// El calendario muestra los próximos 7 días a partir de HOY (no la semana de lunes a domingo:
// un domingo eso dejaba solo un día para elegir y los demás ya pasados).
let inicioSemana = hoySinHora();
let fechaSeleccionada = null;
let horaSeleccionada = null;
let turnosDelDia = [];
let barberoSeleccionado = null;

const NOMBRES_DIA = ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"];
const NOMBRES_MES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

function hoySinHora() {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
}

function lunesDeEstaSemana(fecha) {
  const d = new Date(fecha);
  const dia = d.getDay();
  d.setDate(d.getDate() + (dia === 0 ? -6 : 1 - dia));
  d.setHours(0, 0, 0, 0);
  return d;
}

function formatoISO(fecha) {
  const y = fecha.getFullYear();
  const m = String(fecha.getMonth() + 1).padStart(2, "0");
  const d = String(fecha.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function minutosATexto12h(min) {
  let h = Math.floor(min / 60);
  const m = min % 60;
  const ampm = h >= 12 ? "PM" : "AM";
  h = h % 12 || 12;
  return `${h}:${String(m).padStart(2, "0")} ${ampm}`;
}

// --- Barberos ---------------------------------------------------------------------------

function barberosDelServicio() {
  return BARBERIA.barberos.filter(
    (b) => b.servicios.length === 0 || b.servicios.includes(seleccion.servicio_id)
  );
}

function horarioDeBarberoEnFecha(barbero, fecha) {
  const dia = (fecha.getDay() + 6) % 7; // backend: 0=lunes
  const h = barbero.horario.find((x) => x.dia_semana === dia);
  return h && h.abierto ? h : null;
}

// Horario del barbero elegido ese día (null = no atiende o todavía no eligió barbero).
function horarioParaFecha(fecha) {
  const b = barberosDelServicio().find((x) => x.id === barberoSeleccionado);
  return b ? horarioDeBarberoEnFecha(b, fecha) : null;
}

function iniciales(nombre) {
  return String(nombre || "?").split(/\s+/).slice(0, 2).map((p) => p[0]).join("").toUpperCase();
}

function avatarBarbero(b, clases) {
  return b.foto_url
    ? `<img alt="" class="${clases} object-cover" src="${escapeHtml(b.foto_url)}"/>`
    : `<span class="${clases} brillo-marca flex items-center justify-center font-bold">${escapeHtml(iniciales(b.nombre))}</span>`;
}

function elegirBarbero(id) {
  barberoSeleccionado = id;
  horaSeleccionada = null;
  renderBarberos();
  renderWeekChips();
  if (fechaSeleccionada) seleccionarDia(fechaSeleccionada);
  actualizarResumenTurno();
}

// Perfil del barbero: foto, especialidad, redes y sus trabajos.
function abrirPerfilBarbero(b) {
  const capa = document.createElement("div");
  capa.className = "fixed inset-0 z-[90] bg-black/70 backdrop-blur-sm flex items-end sm:items-center justify-center";
  capa.setAttribute("role", "dialog");
  capa.setAttribute("aria-modal", "true");
  capa.innerHTML = `
    <div class="w-full max-w-md max-h-[88vh] overflow-y-auto rounded-t-3xl sm:rounded-3xl bg-surface-container-low p-5 space-y-4">
      <div class="flex items-center gap-4">
        ${avatarBarbero(b, "w-20 h-20 rounded-full text-2xl shrink-0 ring-2 ring-primary-container/50")}
        <div class="min-w-0 flex-1">
          <h2 class="font-headline-md text-headline-md text-on-surface">${escapeHtml(b.nombre)}</h2>
          ${b.especialidad ? `<p class="text-sm text-primary">${escapeHtml(b.especialidad)}</p>` : ""}
          <p class="text-[12px] text-on-surface-variant">${b.trabajos.length} trabajo(s) publicados</p>
        </div>
        <button class="w-10 h-10 rounded-full bg-surface-container-high flex items-center justify-center shrink-0" data-cerrar aria-label="Cerrar"><span class="material-symbols-outlined">close</span></button>
      </div>
      ${enlacesRedes(b) ? `<div class="flex flex-wrap gap-2">${enlacesRedes(b)}</div>` : ""}
      ${b.trabajos.length
        ? `<div class="grid grid-cols-3 gap-2">${miniaturasTrabajos(b.trabajos, "data-trabajo")}</div>`
        : '<p class="text-sm text-on-surface-variant text-center py-4">Todavía no subió fotos de sus trabajos.</p>'}
      <button class="w-full h-12 rounded-xl bg-primary-container text-on-primary-container font-bold" data-elegir type="button">Reservar con ${escapeHtml(b.nombre)}</button>
    </div>`;
  const cerrar = () => { capa.remove(); document.body.style.overflow = ""; };
  capa.addEventListener("click", (e) => { if (e.target === capa) cerrar(); });
  capa.querySelector("[data-cerrar]").onclick = cerrar;
  capa.querySelector("[data-elegir]").onclick = () => { cerrar(); elegirBarbero(b.id); };
  capa.querySelectorAll("[data-trabajo]").forEach((t) => t.addEventListener("click", () =>
    abrirVisor(b.trabajos.map((x) => ({ ...x, barbero: b.nombre })), parseInt(t.dataset.trabajo, 10))));
  document.body.style.overflow = "hidden";
  document.body.appendChild(capa);
}

function renderBarberos() {
  const barberos = barberosDelServicio();
  const seccion = document.getElementById("barber-section");
  seccion.classList.remove("hidden");
  if (barberos.length === 1) barberoSeleccionado = barberos[0].id;
  const contenedor = document.getElementById("barber-chips");
  contenedor.innerHTML = barberos.map((b) => {
    const activo = b.id === barberoSeleccionado;
    return `
      <div class="snap-start shrink-0 w-[300px] sm:w-[340px] rounded-2xl tarjeta flex items-stretch overflow-hidden transition-all relative ${activo ? "barbero-activo" : ""}">
        <button class="w-32 shrink-0 relative overflow-hidden" data-elegir="${b.id}" type="button" aria-label="Elegir a ${escapeHtml(b.nombre)}">
          ${b.foto_url
            ? `<img alt="" class="absolute inset-0 w-full h-full object-cover object-top" src="${escapeHtml(b.foto_url)}"/>`
            : `<span class="absolute inset-0 flex items-center justify-center"><span class="w-20 h-20 rounded-full brillo-marca flex items-center justify-center text-2xl font-bold">${escapeHtml(iniciales(b.nombre))}</span></span>`}
          <span class="absolute inset-x-3 bottom-0 h-24 rounded-t-full border-t-2 border-x-2 border-primary-container/70 pointer-events-none"></span>
        </button>
        <div class="flex-1 min-w-0 p-4 flex flex-col">
          <button class="text-left" data-elegir="${b.id}" type="button" aria-pressed="${activo}">
            <span class="block text-white text-[20px] font-bold leading-tight truncate">${escapeHtml(b.nombre)}</span>
            <span class="block text-[13px] text-white/70 mt-0.5 line-clamp-2 min-h-[18px]">${escapeHtml(b.especialidad || "Barbero")}</span>
            <span class="block text-[12px] text-white/55 mt-1">${b.trabajos.length ? `${b.trabajos.length} trabajo${b.trabajos.length > 1 ? "s" : ""} publicado${b.trabajos.length > 1 ? "s" : ""}` : "&nbsp;"}</span>
          </button>
          <button class="mt-auto self-start h-9 px-4 rounded-full border border-primary-container/70 text-primary text-[14px] font-semibold flex items-center gap-1.5 hover:bg-primary-container/10" data-perfil="${b.id}" type="button">
            <span class="material-symbols-outlined text-[18px]">person</span>Ver perfil
          </button>
        </div>
        ${activo ? '<span class="absolute top-3 right-3 w-8 h-8 rounded-full oro-fondo flex items-center justify-center"><span class="material-symbols-outlined text-[20px]">check</span></span>' : ""}
      </div>`;
  }).join("");
  contenedor.querySelectorAll("[data-elegir]").forEach((el) =>
    el.addEventListener("click", () => elegirBarbero(parseInt(el.dataset.elegir, 10))));
  contenedor.querySelectorAll("[data-perfil]").forEach((el) =>
    el.addEventListener("click", () => abrirPerfilBarbero(barberos.find((b) => b.id === parseInt(el.dataset.perfil, 10)))));
}

// --- Días -------------------------------------------------------------------------------

function renderWeekChips() {
  const container = document.getElementById("day-chips");
  {
    const fin = new Date(inicioSemana);
    fin.setDate(fin.getDate() + 6);
    document.getElementById("week-range-label").textContent =
      `${inicioSemana.getDate()} ${NOMBRES_MES[inicioSemana.getMonth()]} — ${fin.getDate()} ${NOMBRES_MES[fin.getMonth()]}, ${fin.getFullYear()}`;
  }
  if (!barberoSeleccionado) {
    container.innerHTML = '<p class="text-sm text-on-surface-variant py-3">👆 Primero elige a tu barbero para ver sus días y horas libres.</p>';
    document.getElementById("schedule-container").classList.add("hidden");
    return;
  }
  const dias = [];
  for (let i = 0; i < 7; i++) {
    const d = new Date(inicioSemana);
    d.setDate(d.getDate() + i);
    dias.push(d);
  }
  const hoy = new Date();
  hoy.setHours(0, 0, 0, 0);

  const primero = dias[0];
  const ultimo = dias[6];
  document.getElementById("week-range-label").textContent =
    `${primero.getDate()} ${NOMBRES_MES[primero.getMonth()]} — ${ultimo.getDate()} ${NOMBRES_MES[ultimo.getMonth()]}, ${ultimo.getFullYear()}`;

  container.innerHTML = dias
    .map((d) => {
      const pasado = d < hoy;
      const cerrado = pasado || horarioParaFecha(d) === null;
      const iso = formatoISO(d);
      const activo = fechaSeleccionada === iso;
      let classes = "day-chip flex-shrink-0 w-[58px] py-3 rounded-xl flex flex-col items-center justify-center transition-all snap-start ";
      if (cerrado) {
        classes += "bg-surface-container-lowest/60 text-on-surface-variant/40 opacity-70";
      } else if (activo) {
        classes += "bg-primary-container text-on-primary-container shadow-[0_0_16px_rgba(245,158,11,0.25)]";
      } else {
        classes += "bg-surface-container text-on-surface-variant";
      }
      const etiqueta = pasado ? "" : cerrado ? "Cerrado" : "";
      return `
        <button class="${classes}" data-date="${iso}" data-closed="${cerrado}" ${pasado ? "disabled" : ""}>
          <span class="font-label-sm text-label-sm uppercase ${cerrado ? "line-through" : ""}">${NOMBRES_DIA[d.getDay()]}</span>
          <span class="font-headline-sm text-headline-sm mt-0.5">${d.getDate()}</span>
          ${etiqueta ? `<span class="font-label-sm text-[9px] text-error mt-0.5 leading-none font-semibold">${etiqueta}</span>` : cerrado ? "" : '<span class="w-1.5 h-1.5 rounded-full bg-primary/60 mt-1"></span>'}
        </button>`;
    })
    .join("");

  container.querySelectorAll(".day-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      if (chip.dataset.closed === "true") {
        fechaSeleccionada = null;
        horaSeleccionada = null;
        document.getElementById("schedule-container").classList.add("hidden");
        document.getElementById("rest-day-banner").classList.remove("hidden");
        actualizarResumenTurno();
        renderWeekChips();
        return;
      }
      seleccionarDia(chip.dataset.date);
    });
  });
}

function seleccionarDia(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  if (horarioParaFecha(new Date(y, m - 1, d)) === null) {
    fechaSeleccionada = null;
    document.getElementById("schedule-container").classList.add("hidden");
    document.getElementById("rest-day-banner").classList.remove("hidden");
    renderWeekChips();
    actualizarResumenTurno();
    return;
  }
  fechaSeleccionada = iso;
  horaSeleccionada = null;
  document.getElementById("schedule-container").classList.remove("hidden");
  document.getElementById("rest-day-banner").classList.add("hidden");
  renderWeekChips();
  cargarDisponibilidad();
}

// --- Turnos -----------------------------------------------------------------------------

async function cargarDisponibilidad() {
  const params = new URLSearchParams({ fecha: fechaSeleccionada, servicio: seleccion.servicio_id });
  if (seleccion.extra_ids.length) params.set("extras", seleccion.extra_ids.join(","));
  if (barberoSeleccionado) params.set("barbero", barberoSeleccionado);

  ["slots-manana", "slots-tarde"].forEach((id) => {
    document.getElementById(id).innerHTML =
      '<p class="col-span-3 font-body-sm text-body-sm text-on-surface-variant">Cargando horarios…</p>';
  });

  // apiFetch renueva la sesión sola si venció (dura 30 min); solo si no se puede, va al login.
  const resp = await apiFetch(`${API_BARBERIA}/disponibilidad/?${params.toString()}`);
  if (resp.status === 401) {
    window.location.href = `${APP_BASE}/login/`;
    return;
  }
  const data = await resp.json();
  if (!resp.ok) {
    turnosDelDia = [];
  } else {
    turnosDelDia = data.turnos.map((t) => ({
      hora24: t.hora.slice(0, 5),
      minutos: horaAMinutosHHMM(t.hora.slice(0, 5)),
      disponible: t.disponible,
    }));
  }
  dibujarTurnos();
}

function dibujarTurnos() {
  const [y, m, d] = fechaSeleccionada.split("-").map(Number);
  const horario = horarioParaFecha(new Date(y, m - 1, d));
  const inicioAlmuerzo = horario ? horaAMinutosHHMM(horario.almuerzo_inicio) : null;
  const finAlmuerzo = horario ? horaAMinutosHHMM(horario.almuerzo_fin) : null;
  // Sin almuerzo configurado, la mañana termina a las 12:00.
  const corte = inicioAlmuerzo ?? 12 * 60;

  const lunchBanner = document.getElementById("lunch-banner");
  if (inicioAlmuerzo !== null && finAlmuerzo !== null) {
    document.getElementById("lunch-text").textContent =
      `${minutosATexto12h(inicioAlmuerzo)} — ${minutosATexto12h(finAlmuerzo)}`;
    lunchBanner.classList.remove("hidden");
  } else {
    lunchBanner.classList.add("hidden");
  }

  renderSlots("slots-manana", turnosDelDia.filter((t) => t.minutos < corte));
  renderSlots("slots-tarde", turnosDelDia.filter((t) => t.minutos >= corte));
  actualizarResumenTurno();
}

function renderSlots(containerId, turnos) {
  const container = document.getElementById(containerId);
  if (turnos.length === 0) {
    container.innerHTML =
      '<p class="col-span-3 font-body-sm text-body-sm text-on-surface-variant">Sin turnos en este horario.</p>';
    return;
  }
  container.innerHTML = turnos
    .map((t) => {
      const texto = minutosATexto12h(t.minutos);
      if (!t.disponible) {
        return `
          <button class="h-14 rounded-xl bg-surface-container-lowest/50 flex flex-col items-center justify-center text-on-surface-variant/35 cursor-not-allowed" disabled>
            <span class="font-time-slot text-time-slot font-medium line-through">${texto}</span>
            <span class="font-label-sm text-[10px] text-on-surface-variant/40">Ocupado</span>
          </button>`;
      }
      const activo = horaSeleccionada === t.hora24;
      const classes = activo
        ? "time-slot-btn h-14 rounded-xl bg-primary-container text-on-primary-container shadow-[0_0_18px_rgba(245,158,11,0.35)] flex flex-col items-center justify-center transition-all active:scale-95"
        : "time-slot-btn h-14 rounded-xl bg-surface-container flex flex-col items-center justify-center text-on-surface transition-all active:scale-95 shadow-sm";
      return `
        <button class="${classes}" data-time="${t.hora24}">
          <span class="font-time-slot text-time-slot font-medium">${texto}</span>
          <span class="font-label-sm text-[10px] ${activo ? "font-bold uppercase tracking-wide" : "text-primary"}">${activo ? "Seleccionado" : "Disponible"}</span>
        </button>`;
    })
    .join("");

  container.querySelectorAll(".time-slot-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      horaSeleccionada = btn.dataset.time;
      dibujarTurnos(); // sin volver a pedir al servidor
    });
  });
}

function nombreBarberoSeleccionado() {
  if (!barberoSeleccionado) return null;
  // (siempre hay uno elegido antes de poder reservar)
  const b = BARBERIA.barberos.find((x) => x.id === barberoSeleccionado);
  return b ? b.nombre : null;
}

function actualizarResumenTurno() {
  const bookBtn = document.getElementById("book-btn");
  const summary = document.getElementById("appointment-summary");
  if (fechaSeleccionada && horaSeleccionada) {
    const [y, m, d] = fechaSeleccionada.split("-").map(Number);
    const fechaObj = new Date(y, m - 1, d);
    const conQuien = nombreBarberoSeleccionado();
    summary.textContent =
      `${NOMBRES_DIA[fechaObj.getDay()]} ${d} ${NOMBRES_MES[m - 1]} — ${minutosATexto12h(horaAMinutosHHMM(horaSeleccionada))}` +
      (conQuien ? ` · ${conQuien}` : "");
    bookBtn.disabled = false;
  } else {
    summary.textContent = barberoSeleccionado ? "Elige día y hora" : "Elige a tu barbero";
    bookBtn.disabled = true;
  }
}

document.getElementById("prev-week-btn").addEventListener("click", () => {
  const anterior = new Date(inicioSemana);
  anterior.setDate(anterior.getDate() - 7);
  if (anterior < hoySinHora()) {
    inicioSemana = hoySinHora(); // no tiene sentido ir al pasado
    renderWeekChips();
    return;
  }
  inicioSemana = anterior;
  renderWeekChips();
});
document.getElementById("next-week-btn").addEventListener("click", () => {
  inicioSemana.setDate(inicioSemana.getDate() + 7);
  renderWeekChips();
});

document.getElementById("book-btn").addEventListener("click", () => {
  if (!fechaSeleccionada || !horaSeleccionada || !barberoSeleccionado) return;
  sessionStorage.setItem(
    "reserva_fecha_hora",
    JSON.stringify({
      fecha: fechaSeleccionada,
      hora_inicio: `${horaSeleccionada}:00`,
      barbero_id: barberoSeleccionado,
      barbero_nombre: nombreBarberoSeleccionado(),
    })
  );
  window.location.href = `${APP_BASE}/pago/`;
});

async function prepararServicio() {
  const servicios = await fetch(`${API_BARBERIA}/servicios/`).then((r) => r.json()).catch(() => []);
  if (!seleccion || !servicios.some((s) => s.id === seleccion.servicio_id)) {
    if (!servicios.length) return false;
    seleccion = { barberia: BARBERIA.slug, servicio_id: servicios[0].id, extra_ids: [], productos: [] };
    sessionStorage.setItem("reserva_seleccion", JSON.stringify(seleccion));
  }
  servicioDeLaCita = servicios.find((s) => s.id === seleccion.servicio_id);
  const caja = document.getElementById("servicio-elegido");
  caja.innerHTML = `
    <div class="flex items-center gap-3 sm:gap-4 rounded-2xl tarjeta p-2 pr-3">
      <span class="w-14 h-14 sm:w-20 sm:h-16 rounded-xl overflow-hidden bg-black/60 flex items-center justify-center shrink-0 border-r border-white/10">
        ${servicioDeLaCita.imagen_url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(servicioDeLaCita.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary">content_cut</span>'}
      </span>
      <span class="min-w-0 flex-1">
        <span class="block text-[12px] uppercase tracking-wider text-primary font-bold">Tu servicio</span>
        <span class="block text-white text-[17px] sm:text-[20px] font-bold truncate">${escapeHtml(servicioDeLaCita.nombre)}${seleccion.extra_ids.length ? ` + ${seleccion.extra_ids.length} extra` : ""}</span>
      </span>
      <a class="shrink-0 h-10 sm:h-11 px-3 sm:px-4 rounded-xl border border-primary-container/70 text-primary text-[13px] sm:text-[15px] font-semibold flex items-center gap-1 hover:bg-primary-container/10" href="${APP_BASE}/servicios/"><span class="material-symbols-outlined text-[18px] sm:text-[20px]">swap_horiz</span>Cambiar</a>
    </div>`;
  caja.classList.remove("hidden");
  return true;
}

(async function init() {
  if (!(await prepararServicio())) {
    document.getElementById("servicio-elegido").innerHTML = '<p class="text-on-surface-variant">Esta barbería todavía no tiene servicios para reservar.</p>';
    document.getElementById("servicio-elegido").classList.remove("hidden");
    return;
  }
  renderBarberos();
  renderWeekChips();
  actualizarResumenTurno();
})();
