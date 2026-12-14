let servicios = [];
let extras = [];
let servicioSeleccionado = null;
let extrasSeleccionados = [];
// Productos que el cliente agrega a su reserva: { id: cantidad }
const PRODUCTOS = (BARBERIA && BARBERIA.productos) || [];
// Es el mismo carrito de la Tienda: lo que el cliente agregó allá aparece aquí, y al revés.
let productosSeleccionados = carritoLeer();

function money(n) {
  return `$${n.toFixed(2)}`;
}

function calcularTotales() {
  if (!servicioSeleccionado) return { subtotal: 0, tarifaReserva: TARIFA_RESERVA, total: 0, deposito: 0, saldo: 0 };
  const subtotalExtras = extrasSeleccionados.reduce((sum, e) => sum + parseFloat(e.precio), 0);
  const subtotal = parseFloat(servicioSeleccionado.precio) + subtotalExtras;
  const tarifaReserva = TARIFA_RESERVA;
  const totalProductos = totalDeProductos();
  const total = subtotal + tarifaReserva + totalProductos;
  const deposito = Math.round((total / 2) * 100) / 100;
  const saldo = Math.round((total - deposito) * 100) / 100;
  return { subtotal, subtotalExtras, tarifaReserva, totalProductos, total, deposito, saldo };
}

function totalDeProductos() {
  return Object.entries(productosSeleccionados).reduce((s, [id, n]) => {
    const p = PRODUCTOS.find((x) => x.id === parseInt(id, 10));
    return s + (p ? parseFloat(p.precio) * n : 0);
  }, 0);
}

function unidadesDeProductos() {
  return Object.values(productosSeleccionados).reduce((s, n) => s + n, 0);
}

function renderServiceCards() {
  const container = document.getElementById("service-options");
  container.innerHTML = servicios
    .map((s) => {
      const activo = servicioSeleccionado && servicioSeleccionado.id === s.id;
      const foto = s.imagen_url
        ? `<img alt="" class="w-full h-full object-cover" loading="lazy" src="${escapeHtml(s.imagen_url)}"/>`
        : '<span class="material-symbols-outlined text-primary text-[34px]">content_cut</span>';
      return `
        <button class="service-card w-full text-left rounded-2xl tarjeta p-3 flex items-center gap-3 lg:gap-4 transition-all duration-200 ${activo ? "servicio-activo" : "hover:border-white/20"}" data-id="${s.id}" type="button" aria-pressed="${activo}">
          <span class="w-16 h-16 sm:w-20 sm:h-20 lg:w-24 lg:h-24 rounded-xl overflow-hidden bg-black/60 flex items-center justify-center shrink-0">${foto}</span>
          <span class="min-w-0 flex-1">
            <span class="block text-white text-[16px] sm:text-[18px] font-bold leading-tight">${escapeHtml(s.nombre)}</span>
            ${s.descripcion ? `<span class="block text-[13px] text-white/70 mt-0.5 line-clamp-2">${escapeHtml(s.descripcion)}</span>` : ""}
            <span class="flex items-center gap-1.5 text-[13px] text-white/80 mt-1.5"><span class="material-symbols-outlined text-primary text-[18px]">schedule</span>${s.duracion_minutos} min</span>
          </span>
          <span class="text-right shrink-0">
            ${s.precio_desde ? '<span class="block text-[11px] text-white/70 leading-none mb-0.5">desde</span>' : ""}
            <span class="block text-[19px] sm:text-[22px] font-bold leading-none ${activo ? "oro" : "text-white"}">${money(parseFloat(s.precio))}</span>
            <span class="block text-[11px] text-white/65 mt-1">+${money(TARIFA_RESERVA)} reserva</span>
          </span>
          <span class="w-6 h-6 sm:w-7 sm:h-7 rounded-full shrink-0 flex items-center justify-center ${activo ? "oro-fondo" : "border-2 border-white/30"}">
            ${activo ? '<span class="material-symbols-outlined text-[18px]">check</span>' : ""}
          </span>
        </button>`;
    })
    .join("");

  container.querySelectorAll(".service-card").forEach((card) => {
    card.addEventListener("click", () => {
      const id = parseInt(card.dataset.id, 10);
      servicioSeleccionado = servicios.find((s) => s.id === id);
      renderServiceCards();
      actualizarResumen();
    });
  });
}

function renderAddons() {
  const list = document.getElementById("addons-list");
  list.innerHTML = extras
    .map(
      (e) => `
      <label class="addon-item flex items-center justify-between p-3 rounded-xl bg-black/40 cursor-pointer select-none border border-white/10 hover:border-white/25 transition-all">
        <div class="flex items-center gap-3">
          <input class="addon-checkbox w-4 h-4 rounded accent-primary-container bg-surface-variant shrink-0" type="checkbox" data-id="${e.id}"/>
          <div class="space-y-0.5">
            <div class="text-[14px] text-white font-medium">${escapeHtml(e.nombre)}</div>
            <div class="text-[11px] text-white/60">+${e.duracion_minutos} min</div>
          </div>
        </div>
        <div class="font-label-lg text-label-lg text-primary font-bold">+${money(parseFloat(e.precio))}</div>
      </label>`
    )
    .join("");

  list.querySelectorAll(".addon-checkbox").forEach((box) => {
    box.addEventListener("change", (e) => {
      const id = parseInt(e.target.dataset.id, 10);
      const extra = extras.find((x) => x.id === id);
      const parentLabel = e.target.closest(".addon-item");
      if (e.target.checked) {
        extrasSeleccionados.push(extra);
        parentLabel.classList.add("border-primary-container/60");
      } else {
        extrasSeleccionados = extrasSeleccionados.filter((x) => x.id !== id);
        parentLabel.classList.remove("border-primary-container/60");
      }
      actualizarResumen();
    });
  });
}

function actualizarResumen() {
  const t = calcularTotales();
  const countLabel = document.getElementById("addons-count-label");
  countLabel.textContent = `Personaliza tu turno (${extrasSeleccionados.length} seleccionados)`;

  document.getElementById("detail-service-name").textContent = servicioSeleccionado ? servicioSeleccionado.nombre : "—";
  document.getElementById("detail-service-price").textContent = servicioSeleccionado ? money(parseFloat(servicioSeleccionado.precio)) : money(0);

  const addonsRow = document.getElementById("detail-addons-row");
  if (extrasSeleccionados.length > 0) {
    addonsRow.classList.remove("hidden");
    document.getElementById("detail-addons-label").textContent = `Complementos (${extrasSeleccionados.length})`;
    document.getElementById("detail-addons-price").textContent = money(t.subtotalExtras || 0);
  } else {
    addonsRow.classList.add("hidden");
  }

  const filaProductos = document.getElementById("detail-products-row");
  const unidades = unidadesDeProductos();
  filaProductos.classList.toggle("hidden", !unidades);
  document.getElementById("detail-products-label").textContent = `Productos (${unidades})`;
  document.getElementById("detail-products-price").textContent = money(t.totalProductos || 0);

  document.getElementById("detail-total-price").textContent = money(t.total);
  document.getElementById("detail-online-deposit").textContent = money(t.deposito);
  document.getElementById("detail-in-person").textContent = money(t.saldo);

  const nombreCorto = servicioSeleccionado ? servicioSeleccionado.nombre : "Elige un servicio";
  const partes = [nombreCorto];
  if (extrasSeleccionados.length) partes.push(`${extrasSeleccionados.length} extra`);
  if (unidades) partes.push(`${unidades} producto${unidades > 1 ? "s" : ""}`);
  document.getElementById("dock-service-name").textContent = partes.join(" + ");
  document.getElementById("dock-total-cost").textContent = money(t.total);
  document.getElementById("dock-balance").textContent = money(t.saldo);
  document.getElementById("dock-deposit-amount").textContent = money(t.deposito);
}

async function cargarCatalogo() {
  ({ servicios, extras } = await catalogoBarberia());

  document.getElementById("services-loading").remove();
  servicioSeleccionado = servicios[0] || null;
  renderServiceCards();
  renderAddons();
  actualizarResumen();
}

document.getElementById("addons-toggle").addEventListener("click", () => {
  const list = document.getElementById("addons-list");
  const chevron = document.getElementById("addons-chevron");
  list.classList.toggle("hidden");
  chevron.style.transform = list.classList.contains("hidden") ? "rotate(0deg)" : "rotate(180deg)";
});

document.getElementById("btn-continue-booking").addEventListener("click", () => {
  if (!servicioSeleccionado) return;
  if (!getAccessToken()) {
    window.location.href = `${APP_BASE}/login/`;
    return;
  }
  sessionStorage.setItem(
    "reserva_seleccion",
    JSON.stringify({
      barberia: BARBERIA.slug,
      servicio_id: servicioSeleccionado.id,
      extra_ids: extrasSeleccionados.map((e) => e.id),
      productos: Object.entries(productosSeleccionados).map(([id, cantidad]) => ({ producto: parseInt(id, 10), cantidad })),
    })
  );
  window.location.href = `${APP_BASE}/agenda/`;
});

cargarCatalogo();

// Productos: el cliente puede agregarlos a su reserva (se suman al pago).
function renderProductos() {
  const seccion = document.getElementById("productos-local");
  if (!PRODUCTOS.length) return;
  document.getElementById("productos-lista").innerHTML = PRODUCTOS.map((p) => {
    const n = productosSeleccionados[p.id] || 0;
    return `
    <div class="snap-start shrink-0 w-40 rounded-xl vidrio overflow-hidden flex flex-col ${n ? "ring-2 ring-primary-container" : ""}">
      <div class="h-28 bg-surface-container-high flex items-center justify-center relative">
        ${p.imagen_url
          ? `<img alt="" class="w-full h-full object-cover" loading="lazy" src="${escapeHtml(p.imagen_url)}"/>`
          : '<span class="material-symbols-outlined text-primary text-[36px]">inventory_2</span>'}
        ${n ? `<span class="absolute top-1.5 right-1.5 chip-n w-6 h-6 rounded-full bg-primary-container text-on-primary-container text-[12px] font-bold flex items-center justify-center">${n}</span>` : ""}
      </div>
      <div class="p-2.5 flex-1 flex flex-col">
        <p class="text-[13px] text-on-surface font-semibold leading-tight line-clamp-2">${escapeHtml(p.nombre)}</p>
        ${p.descripcion ? `<p class="text-[11px] text-on-surface-variant line-clamp-1">${escapeHtml(p.descripcion)}</p>` : ""}
        <p class="text-primary font-bold mt-1">${money(parseFloat(p.precio))}</p>
        <div class="mt-auto pt-2">
          ${n
            ? `<div class="flex items-center justify-between rounded-lg bg-surface-container-high">
                <button class="w-9 h-8 flex items-center justify-center text-on-surface" data-quitar-prod="${p.id}" aria-label="Quitar uno" type="button"><span class="material-symbols-outlined text-[18px]">remove</span></button>
                <span class="text-on-surface font-semibold text-sm">${n}</span>
                <button class="w-9 h-8 flex items-center justify-center text-on-surface ${n >= p.maximo ? "opacity-30" : ""}" data-agregar-prod="${p.id}" aria-label="Agregar uno" type="button" ${n >= p.maximo ? "disabled" : ""}><span class="material-symbols-outlined text-[18px]">add</span></button>
              </div>`
            : `<button class="w-full h-8 rounded-lg bg-primary-container/15 text-primary text-[12px] font-bold flex items-center justify-center gap-1" data-agregar-prod="${p.id}" type="button"><span class="material-symbols-outlined text-[16px]">add_shopping_cart</span>Agregar</button>`}
        </div>
      </div>
    </div>`;
  }).join("");
  seccion.classList.remove("hidden");
  seccion.querySelectorAll("[data-agregar-prod]").forEach((b) => b.addEventListener("click", () => {
    const p = PRODUCTOS.find((x) => x.id === parseInt(b.dataset.agregarProd, 10));
    const n = productosSeleccionados[p.id] || 0;
    if (n >= p.maximo) return;
    productosSeleccionados[p.id] = n + 1;
    carritoGuardar(productosSeleccionados);
    renderProductos();
    actualizarResumen();
  }));
  seccion.querySelectorAll("[data-quitar-prod]").forEach((b) => b.addEventListener("click", () => {
    const id = parseInt(b.dataset.quitarProd, 10);
    productosSeleccionados[id] = (productosSeleccionados[id] || 0) - 1;
    if (productosSeleccionados[id] <= 0) delete productosSeleccionados[id];
    carritoGuardar(productosSeleccionados);
    renderProductos();
    actualizarResumen();
  }));
}

// Galería de trabajos de la casa y redes sociales del local.
(function mostrarGaleriaYRedes() {
  const galeria = (BARBERIA && BARBERIA.galeria) || [];
  if (galeria.length) {
    const visibles = galeria.slice(0, 6);
    document.getElementById("galeria-lista").innerHTML = miniaturasTrabajos(visibles, "data-foto");
    document.querySelectorAll("#galeria-lista [data-foto]").forEach((b) =>
      b.addEventListener("click", () => abrirVisor(galeria, parseInt(b.dataset.foto, 10))));
    if (galeria.length > visibles.length) {
      const mas = document.getElementById("galeria-mas");
      mas.classList.remove("hidden");
      mas.onclick = () => abrirVisor(galeria, 0);
    }
    document.getElementById("galeria-local").classList.remove("hidden");
  }
  const redes = enlacesRedes(BARBERIA, BARBERIA && BARBERIA.telefono);
  if (redes) {
    const cont = document.getElementById("redes-local");
    cont.innerHTML = redes;
    cont.classList.remove("hidden");
  }
})();

renderProductos();
