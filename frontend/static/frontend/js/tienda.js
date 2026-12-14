// Mini tienda: el cliente agrega productos al carrito y aparta su pedido para retirarlo (y
// pagarlo) en el local. El carrito es el mismo que "Llévate también" en Servicios.
const PRODUCTOS_TIENDA = (BARBERIA && BARBERIA.productos) || [];
const dinero = (n) => `$${(parseFloat(n) || 0).toFixed(2)}`;

function cambiarCantidad(id, delta) {
  const carrito = carritoLeer();
  const p = PRODUCTOS_TIENDA.find((x) => x.id === id);
  if (!p) return;
  const nueva = Math.max(0, Math.min((carrito[id] || 0) + delta, p.maximo));
  if (nueva) carrito[id] = nueva; else delete carrito[id];
  carritoGuardar(carrito);
  if (delta > 0 && navigator.vibrate) navigator.vibrate(15);
  pintarTienda();
  if (!document.getElementById("hoja-carrito").classList.contains("hidden")) pintarCarrito();
}

function botonesCantidad(p, n, grande = false) {
  const alto = grande ? "h-10" : "h-9";
  return `<div class="flex items-center justify-between rounded-xl bg-black/50 border border-white/10 ${alto}">
      <button class="w-10 h-full flex items-center justify-center text-white" data-menos="${p.id}" aria-label="Quitar uno" type="button"><span class="material-symbols-outlined text-[20px]">remove</span></button>
      <span class="text-white font-bold">${n}</span>
      <button class="w-10 h-full flex items-center justify-center text-white ${n >= p.maximo ? "opacity-30" : ""}" data-mas="${p.id}" aria-label="Agregar uno" type="button" ${n >= p.maximo ? "disabled" : ""}><span class="material-symbols-outlined text-[20px]">add</span></button>
    </div>`;
}

function conectarBotones(raiz) {
  raiz.querySelectorAll("[data-mas]").forEach((b) => (b.onclick = () => cambiarCantidad(parseInt(b.dataset.mas, 10), 1)));
  raiz.querySelectorAll("[data-menos]").forEach((b) => (b.onclick = () => cambiarCantidad(parseInt(b.dataset.menos, 10), -1)));
}

function pintarTienda() {
  const carrito = carritoLeer();
  const cont = document.getElementById("tienda-productos");
  document.getElementById("tienda-vacia").classList.toggle("hidden", PRODUCTOS_TIENDA.length > 0);
  cont.innerHTML = PRODUCTOS_TIENDA.map((p) => {
    const n = carrito[p.id] || 0;
    return `
      <article class="rounded-2xl tarjeta overflow-hidden flex flex-col ${n ? "ring-2 ring-primary-container" : ""}">
        <div class="aspect-square bg-black/60 relative flex items-center justify-center">
          ${p.imagen_url
            ? `<img alt="${escapeHtml(p.nombre)}" class="absolute inset-0 w-full h-full object-cover" loading="lazy" src="${escapeHtml(p.imagen_url)}"/>`
            : '<span class="material-symbols-outlined text-primary text-[48px]">inventory_2</span>'}
          ${n ? `<span class="absolute top-2 right-2 min-w-[26px] h-[26px] px-1.5 rounded-full oro-fondo text-[13px] font-bold flex items-center justify-center">${n}</span>` : ""}
          ${p.maximo <= 3 ? `<span class="absolute bottom-2 left-2 rounded-full bg-black/70 text-[11px] text-primary px-2 py-0.5">¡Quedan ${p.maximo}!</span>` : ""}
        </div>
        <div class="p-3 flex-1 flex flex-col gap-1">
          <h2 class="text-white font-semibold leading-tight line-clamp-2">${escapeHtml(p.nombre)}</h2>
          ${p.descripcion ? `<p class="text-[12px] text-white/60 line-clamp-2">${escapeHtml(p.descripcion)}</p>` : ""}
          <p class="text-[20px] font-bold oro mt-auto pt-1">${dinero(p.precio)}</p>
          ${n
            ? botonesCantidad(p, n)
            : `<button class="h-9 rounded-xl oro-fondo font-bold text-[14px] flex items-center justify-center gap-1.5 active:scale-[0.97] transition-transform" data-mas="${p.id}" type="button"><span class="material-symbols-outlined text-[18px]">add_shopping_cart</span>Agregar</button>`}
        </div>
      </article>`;
  }).join("");
  conectarBotones(cont);

  const unidades = carritoUnidades(carrito);
  document.getElementById("barra-carrito").classList.toggle("hidden", !unidades);
  document.getElementById("resumen-carrito").textContent =
    `${unidades} producto${unidades === 1 ? "" : "s"} · ${dinero(carritoTotal(carrito))}`;
}

function pintarCarrito(mensaje = "") {
  const carrito = carritoLeer();
  const items = Object.entries(carrito)
    .map(([id, n]) => ({ p: PRODUCTOS_TIENDA.find((x) => x.id === parseInt(id, 10)), n }))
    .filter((x) => x.p);
  const cont = document.getElementById("contenido-carrito");
  cont.innerHTML = `
    <div class="flex items-center justify-between">
      <h2 class="marca text-white text-[22px] font-bold" id="titulo-carrito">Tu carrito</h2>
      <button class="w-10 h-10 rounded-full bg-white/10 flex items-center justify-center text-white" data-cerrar aria-label="Cerrar" type="button"><span class="material-symbols-outlined">close</span></button>
    </div>
    ${mensaje ? `<p class="rounded-xl bg-error-container/80 text-on-error-container px-4 py-3 text-[14px]" role="alert">${escapeHtml(mensaje)}</p>` : ""}
    ${items.length ? `
    <div class="divide-y divide-white/10">${items.map(({ p, n }) => `
      <div class="py-3 flex items-center gap-3">
        <span class="w-16 h-16 rounded-xl overflow-hidden bg-black/60 flex items-center justify-center shrink-0">
          ${p.imagen_url ? `<img alt="" class="w-full h-full object-cover" src="${escapeHtml(p.imagen_url)}"/>` : '<span class="material-symbols-outlined text-primary">inventory_2</span>'}
        </span>
        <div class="min-w-0 flex-1">
          <p class="text-white font-semibold truncate">${escapeHtml(p.nombre)}</p>
          <p class="text-[13px] text-white/60">${dinero(p.precio)} c/u</p>
          <div class="w-32 mt-1">${botonesCantidad(p, n)}</div>
        </div>
        <p class="text-white font-bold">${dinero(parseFloat(p.precio) * n)}</p>
      </div>`).join("")}
    </div>
    <div class="flex items-center justify-between border-t border-white/10 pt-3">
      <span class="text-white font-semibold">Total</span>
      <span class="text-[26px] font-bold oro">${dinero(carritoTotal(carrito))}</span>
    </div>
    <div>
      <label class="text-[12px] uppercase tracking-wider text-white/60" for="notas-pedido">Nota para la barbería (opcional)</label>
      <input class="mt-1 w-full h-11 rounded-xl bg-black/50 border border-white/10 px-3 text-white" id="notas-pedido" maxlength="200" placeholder="Ej. Lo retiro el sábado"/>
    </div>
    <p class="text-[13px] text-white/70 flex gap-2"><span class="material-symbols-outlined text-primary text-[18px]">info</span>Te apartamos los productos. <strong class="text-white">Los pagas al retirarlos</strong> en {{ barberia }}.</p>
    <button class="w-full h-13 py-3.5 rounded-xl oro-fondo brillo-boton font-bold text-[16px] flex items-center justify-center gap-2 disabled:opacity-60" id="confirmar-pedido" type="button">
      <span class="material-symbols-outlined">shopping_bag</span>Apartar mi pedido
    </button>
    <a class="block text-center text-primary text-[14px] font-semibold underline" href="${APP_BASE}/servicios/">O llévalos en tu próxima cita</a>`
    : `<div class="text-center py-6"><span class="material-symbols-outlined text-white/40 text-[44px]">shopping_cart</span><p class="text-white/70">Tu carrito está vacío.</p></div>`}`;
  cont.innerHTML = cont.innerHTML.replace("{{ barberia }}", escapeHtml(BARBERIA.nombre));
  conectarBotones(cont);
  cont.querySelector("[data-cerrar]").onclick = cerrarCarrito;
  const confirmar = document.getElementById("confirmar-pedido");
  if (confirmar) confirmar.onclick = apartarPedido;
}

function abrirCarrito() {
  pintarCarrito();
  document.getElementById("hoja-carrito").classList.remove("hidden");
  document.body.style.overflow = "hidden";
}

function cerrarCarrito() {
  document.getElementById("hoja-carrito").classList.add("hidden");
  document.body.style.overflow = "";
}

async function apartarPedido() {
  if (!getAccessToken()) {
    window.location.href = `${APP_BASE}/login/`;
    return;
  }
  const boton = document.getElementById("confirmar-pedido");
  boton.disabled = true;
  const carrito = carritoLeer();
  try {
    const resp = await apiFetch(`${API_BARBERIA}/pedidos/`, {
      method: "POST",
      body: JSON.stringify({
        items: Object.entries(carrito).map(([producto, cantidad]) => ({ producto: parseInt(producto, 10), cantidad })),
        notas: document.getElementById("notas-pedido").value,
      }),
    });
    if (resp.status === 401) {
      window.location.href = `${APP_BASE}/login/`;
      return;
    }
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      pintarCarrito(mensajeDeError(data, "No se pudo apartar el pedido."));
      return;
    }
    carritoGuardar({});
    pintarTienda();
    document.getElementById("contenido-carrito").innerHTML = `
      <div class="text-center space-y-3 py-4">
        <span class="mx-auto w-16 h-16 rounded-full oro-fondo flex items-center justify-center"><span class="material-symbols-outlined text-[34px]">check</span></span>
        <h2 class="marca text-white text-[24px] font-bold">¡Pedido apartado!</h2>
        <p class="text-white/80">Pedido #${data.id} por <strong class="text-white">${dinero(data.total)}</strong>.<br/>Retíralo en ${escapeHtml(BARBERIA.nombre)} y págalo ahí.</p>
        <a class="block w-full py-3 rounded-xl oro-fondo font-bold" href="${APP_BASE}/citas/">Ver mis pedidos</a>
        <button class="text-white/70 underline" data-cerrar type="button">Seguir comprando</button>
      </div>`;
    document.querySelector("#contenido-carrito [data-cerrar]").onclick = cerrarCarrito;
  } catch (e) {
    pintarCarrito("Sin conexión. Intenta de nuevo.");
  }
}

document.getElementById("abrir-carrito").onclick = abrirCarrito;
document.getElementById("hoja-carrito").addEventListener("click", (e) => {
  if (e.target.id === "hoja-carrito") cerrarCarrito();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrarCarrito(); });
pintarTienda();
