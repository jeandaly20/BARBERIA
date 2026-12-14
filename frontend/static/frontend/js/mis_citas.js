if (!getAccessToken()) {
  window.location.href = `${APP_BASE}/login/`;
}

const ESTADO_LABEL = {
  pendiente_pago: { texto: "Pendiente de pago", color: "text-secondary" },
  confirmada: { texto: "Confirmada", color: "text-primary" },
  completada: { texto: "Completada", color: "text-on-surface-variant" },
  cancelada: { texto: "Cancelada", color: "text-error" },
  no_show: { texto: "No se presentó", color: "text-error" },
  expirada: { texto: "Expirada", color: "text-error" },
};

function money(n) {
  return `$${parseFloat(n).toFixed(2)}`;
}

function mostrarAviso(texto, esError) {
  const el = document.getElementById("citas-aviso");
  if (!el) return alert(texto);
  el.textContent = texto;
  el.className = `rounded-lg px-4 py-3 font-body-sm text-body-sm ${
    esError ? "bg-error-container/40 text-error" : "bg-primary/10 text-primary"
  }`;
}

async function cargarMisCitas() {
  const resp = await apiFetch(`${API_BASE}/citas/mias/`);
  if (resp.status === 401) {
    window.location.href = `${APP_BASE}/login/`;
    return;
  }
  const citas = await resp.json();
  const container = document.getElementById("citas-list");

  if (citas.length === 0) {
    container.innerHTML = `<p class="font-body-sm text-body-sm text-on-surface-variant text-center py-space-lg">Todavía no tienes citas agendadas.</p>`;
    return;
  }

  container.innerHTML = citas
    .map((c) => {
      const estado = ESTADO_LABEL[c.estado] || { texto: c.estado, color: "text-on-surface-variant" };
      const puedeCancelar = ["pendiente_pago", "confirmada"].includes(c.estado);
      const deOtraBarberia = c.barberia !== BARBERIA.slug;
      return `
        <div class="rounded-xl bg-surface-container p-space-md shadow-md space-y-2">
          <div class="flex items-center justify-between gap-2">
            <span class="font-label-lg text-label-lg text-on-surface font-semibold">${escapeHtml(c.fecha)} — ${escapeHtml(c.hora_inicio.slice(0, 5))}</span>
            <span class="font-label-sm text-label-sm font-semibold ${estado.color}">${estado.texto}</span>
          </div>
          <p class="font-body-sm text-body-sm text-on-surface">
            ${escapeHtml(c.servicio_nombre)}${c.barbero_nombre ? ` · con <strong>${escapeHtml(c.barbero_nombre)}</strong>` : ""}
            ${deOtraBarberia ? `<br><span class="text-on-surface-variant">${escapeHtml(c.barberia_nombre)}</span>` : ""}
            ${(c.productos_detalle || []).length ? `<br><span class="text-on-surface-variant">🛍️ ${c.productos_detalle.map((p) => `${p.cantidad} × ${escapeHtml(p.nombre)}`).join(", ")}</span>` : ""}
          </p>
          <div class="flex items-center justify-between text-on-surface-variant font-body-sm text-body-sm">
            <span>Total: <strong class="text-on-surface">${money(c.precio_total)}</strong></span>
            <span>Pagado online: <strong class="text-on-surface">${money(c.monto_a_pagar_online)}</strong></span>
          </div>
          ${puedeCancelar ? `<button class="btn-cancelar w-full h-10 rounded-lg bg-surface-container-high text-error font-label-md text-label-md font-semibold" data-id="${c.id}">Cancelar cita</button>` : ""}
        </div>`;
    })
    .join("");

  container.querySelectorAll(".btn-cancelar").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("¿Seguro que quieres cancelar esta cita?")) return;
      const r = await apiFetch(`${API_BASE}/citas/${btn.dataset.id}/cancelar/`, { method: "POST" });
      if (!r.ok) {
        mostrarAviso(mensajeDeError(await r.json(), "No se pudo cancelar la cita."), true);
        return;
      }
      mostrarAviso("Tu cita fue cancelada.", false);
      cargarMisCitas();
    });
  });
}

cargarMisCitas();

// Pedidos de la tienda (apartados para retirar en el local).
const ESTILO_PEDIDO = {
  pendiente: "bg-primary-container/20 text-primary",
  entregado: "bg-emerald-500/15 text-emerald-300",
  cancelado: "bg-error-container/40 text-error",
};

async function cargarMisPedidos() {
  const resp = await apiFetch(`${API_BASE}/pedidos/`);
  if (!resp.ok) return;
  const pedidos = await resp.json();
  const seccion = document.getElementById("pedidos-section");
  if (!pedidos.length) return;
  document.getElementById("pedidos-list").innerHTML = pedidos.map((p) => {
    const f = new Date(p.creado_en);
    return `<div class="rounded-2xl tarjeta p-4 space-y-2">
      <div class="flex items-center justify-between gap-2">
        <p class="text-white font-semibold">Pedido #${p.id} · <span class="text-white/60 text-[13px] font-normal">${f.toLocaleDateString("es-EC")}</span></p>
        <span class="text-[12px] font-bold px-2.5 py-1 rounded-full ${ESTILO_PEDIDO[p.estado] || ""}">${escapeHtml(p.estado_texto)}</span>
      </div>
      <p class="text-[14px] text-white/80">${p.items.map((i) => `${i.cantidad} × ${escapeHtml(i.nombre)}`).join(", ")}</p>
      <div class="flex items-center justify-between">
        <p class="text-white">Total <strong class="oro text-[18px]">$${parseFloat(p.total).toFixed(2)}</strong>${p.estado === "pendiente" ? ' <span class="text-[12px] text-white/60">· pagas al retirar</span>' : ""}</p>
        ${p.estado === "pendiente" ? `<button class="text-[13px] text-error underline" data-cancelar-pedido="${p.id}" type="button">Cancelar</button>` : ""}
      </div>
    </div>`;
  }).join("");
  seccion.classList.remove("hidden");
  document.querySelectorAll("[data-cancelar-pedido]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("¿Cancelar este pedido? Los productos vuelven a la tienda.")) return;
    const r = await apiFetch(`${API_BASE}/pedidos/${b.dataset.cancelarPedido}/cancelar/`, { method: "POST" });
    if (r.ok) cargarMisPedidos();
  }));
}

if (getAccessToken()) cargarMisPedidos();
