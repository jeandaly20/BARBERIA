if (!getAccessToken()) {
  window.location.href = `${APP_BASE}/login/`;
}

let perfil = null;

function mostrarAvisoPerfil(texto, esError) {
  const el = document.getElementById("perfil-aviso");
  el.textContent = texto;
  el.className = `rounded-lg px-4 py-3 font-body-sm text-body-sm ${
    esError ? "bg-error-container/40 text-error" : "bg-primary/10 text-primary"
  }`;
}

async function cargarPerfil() {
  const resp = await apiFetch(`${API_BASE}/auth/mi-perfil/`);
  if (resp.status === 401) {
    window.location.href = `${APP_BASE}/login/`;
    return;
  }
  perfil = await resp.json();
  document.getElementById("perfil-info").innerHTML = `
    <div class="flex items-center gap-space-sm">
      <div class="w-14 h-14 rounded-full bg-primary flex items-center justify-center shrink-0">
        <span class="material-symbols-outlined text-on-primary text-[28px]">person</span>
      </div>
      <div class="min-w-0">
        <p class="font-headline-sm text-headline-sm text-on-surface font-semibold truncate">${escapeHtml(perfil.nombre || "Sin nombre")}</p>
        <p class="font-body-sm text-body-sm text-on-surface-variant truncate">${escapeHtml(perfil.email)}</p>
      </div>
    </div>
    <form class="pt-space-sm border-t border-surface-variant/30 space-y-2" id="form-perfil">
      <label class="block font-label-sm text-label-sm uppercase tracking-wider text-outline" for="perfil-nombre">Nombre</label>
      <input class="w-full h-11 rounded-lg bg-surface-container-high px-3 text-on-surface" id="perfil-nombre" maxlength="150" value="${escapeHtml(perfil.nombre)}"/>
      <label class="block font-label-sm text-label-sm uppercase tracking-wider text-outline" for="perfil-telefono">Teléfono / WhatsApp</label>
      <input class="w-full h-11 rounded-lg bg-surface-container-high px-3 text-on-surface" id="perfil-telefono" maxlength="20" type="tel" value="${escapeHtml(perfil.telefono)}"/>
      <button class="w-full h-11 rounded-lg bg-surface-container-highest text-on-surface font-label-lg text-label-lg font-semibold" type="submit">Guardar cambios</button>
    </form>`;

  document.getElementById("form-perfil").addEventListener("submit", async (e) => {
    e.preventDefault();
    const r = await apiFetch(`${API_BASE}/auth/mi-perfil/`, {
      method: "PATCH",
      body: JSON.stringify({
        nombre: document.getElementById("perfil-nombre").value,
        telefono: document.getElementById("perfil-telefono").value,
      }),
    });
    if (r.ok) {
      mostrarAvisoPerfil("Datos guardados.", false);
      cargarPerfil();
    } else {
      mostrarAvisoPerfil(mensajeDeError(await r.json()), true);
    }
  });

  document.getElementById("btn-eliminar-cuenta").classList.toggle("hidden", perfil.rol === "propietario" || perfil.rol === "barbero");
}

document.getElementById("btn-logout").addEventListener("click", async () => {
  await cerrarSesion();
  window.location.href = `${APP_BASE}/login/`;
});

document.getElementById("btn-eliminar-cuenta").addEventListener("click", async () => {
  const ok = confirm(
    "¿Eliminar tu cuenta? Se cancelan tus citas futuras y se borran tu nombre, correo y teléfono. No se puede deshacer."
  );
  if (!ok) return;
  const r = await apiFetch(`${API_BASE}/auth/mi-perfil/`, { method: "DELETE" });
  if (r.status === 204) {
    clearTokens();
    alert("Tu cuenta fue eliminada.");
    window.location.href = `${APP_BASE}/servicios/`;
  } else {
    mostrarAvisoPerfil(mensajeDeError(await r.json(), "No se pudo eliminar la cuenta."), true);
  }
});

cargarPerfil();
