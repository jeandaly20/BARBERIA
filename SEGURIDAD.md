# Seguridad y protección de datos

Este documento resume qué controles de seguridad tiene la plataforma, cómo se relacionan con
la norma **ISO/IEC 27001:2022** (Anexo A) y con la **Ley Orgánica de Protección de Datos
Personales del Ecuador (LOPDP)**, y qué falta hacer fuera del código.

> **Importante:** ISO 27001 certifica a una *organización* (sus procesos, responsables y
> evidencias), no a un programa. El código implementa los controles técnicos; la parte
> organizativa (políticas, análisis de riesgos, auditorías) está en la sección final.

## Controles técnicos implementados

| Control ISO 27001:2022 | Qué hace la plataforma | Dónde |
|---|---|---|
| **A.5.15 / A.8.3 Control de acceso** | Tres roles: cliente, barbero y dueño. Cada consulta se filtra por la barbería del usuario: nadie ve ni modifica datos de otra barbería aunque adivine un id. Un barbero solo gestiona sus citas, sus clientes, su horario y sus bloqueos. | `core/permissions.py`, `barberias/panel.py`, `citas/views.py` |
| **A.5.17 Información de autenticación** | Contraseñas con hash PBKDF2 y sal; mínimo 8 caracteres y sin contraseñas comunes. El dueño nunca elige ni ve la contraseña de un barbero: el barbero recibe un código y crea la suya. | `config/settings.py`, `barberias/equipo.py` |
| **A.5.18 Derechos de acceso** | Al dar de baja a un barbero pierde el acceso al panel al instante y se cierran todas sus sesiones. | `barberias/equipo.py` (`quitar_acceso`) |
| **A.8.5 Autenticación segura** | Sesiones JWT de 30 minutos que se renuevan con rotación (el token viejo queda anulado). Cerrar sesión anula el token. Cambiar la contraseña cierra las sesiones de todos los dispositivos. Los códigos de recuperación usan un generador criptográfico (`secrets`), vencen en 10 minutos (3 días para invitaciones), solo vale el último y se anulan tras 5 intentos fallidos. | `usuarios/views.py`, `config/settings.py` |
| **A.8.6 Gestión de capacidad / abuso** | Límites de uso: 10 intentos por minuto en login, registro y recuperación; 15 reservas por minuto; límites generales por IP y por usuario. Un cliente no puede tener más de 3 reservas sin pagar a la vez (evita acaparar turnos). | `config/settings.py`, `citas/serializers.py` |
| **A.8.15 Registro de eventos** | Bitácora de auditoría: quién hizo qué, cuándo y desde qué IP (citas, servicios, equipo, horarios, bloqueos, ajustes, contraseñas, eliminación de cuentas). No se puede editar ni borrar desde el admin. El dueño la ve en su panel. | `core/auditoria.py`, `barberias/models.py` (`RegistroAuditoria`) |
| **A.8.16 Monitoreo** | Los eventos de seguridad de Django y de la bitácora se registran en los logs del servidor. | `config/settings.py` (`LOGGING`) |
| **A.8.24 Criptografía** | HTTPS obligatorio en producción, HSTS, cookies seguras y `HttpOnly`, conexión cifrada a la base de datos (`DB_SSL_REQUIRE`). | `config/settings.py` |
| **A.8.26 / A.8.28 Desarrollo seguro** | Protección contra XSS (todo texto de usuarios se escapa antes de mostrarse), clickjacking (`X-Frame-Options: DENY`), CSRF, inyección SQL (solo ORM) y asignación masiva (los serializers declaran campos explícitos; la barbería la pone el servidor). Validación de todos los datos de entrada (precios, duraciones, horarios, fechas). Reservas con bloqueo en la base de datos para que no haya dobles reservas. 145+ pruebas automáticas. | `frontend/static/frontend/js/api.js` (`escapeHtml`), `config/settings.py`, tests |
| **A.8.7 Protección contra código malicioso (fotos subidas)** | Logo, portada y fotos de productos: el teléfono las achica y les quita los metadatos (GPS) antes de subirlas; el servidor acepta máximo 800 KB y reconoce el formato por sus primeros bytes (JPG, PNG o WEBP), no por el nombre ni por lo que diga el navegador. Se entregan con `X-Content-Type-Options: nosniff` y `Content-Security-Policy: sandbox`, así que el navegador nunca ejecuta nada aunque se intente colar un archivo disfrazado. Solo el dueño puede subirlas. | `barberias/marca.py`, `barberias/views_media.py` |
| **A.8.15 / integridad de la caja** | Las ventas no se editan ni se borran (tampoco desde el admin): se **anulan**, solo el dueño, con motivo, y quedan en la bitácora; el stock vuelve solo. El stock se descuenta con bloqueo en la base de datos para que dos barberos no vendan la última unidad a la vez. Un barbero registra ventas solo a su nombre, ve solo las suyas y no ve el costo de los productos. | `ventas/api.py`, `ventas/admin.py` |
| **A.8.4 / A.8.9 Configuración segura** | Secretos solo en variables de entorno, nunca en el código. El servidor no arranca en producción con la clave de desarrollo. Ruta del admin configurable (`ADMIN_URL`). | `config/settings.py`, `.env.example` |

## Protección de datos personales (LOPDP)

| Requisito | Implementación |
|---|---|
| **Consentimiento** | Para registrarse hay que aceptar los términos y la política de privacidad; se guarda la fecha (`terminos_aceptados_en`). Con Google se muestra el aviso antes de continuar. |
| **Minimización** | Solo se piden nombre, correo y teléfono opcional. No se guardan datos de tarjetas (los maneja la pasarela de pagos). |
| **Finalidad y acceso limitado** | Cada barbería solo ve a los clientes que reservaron con ella; un barbero, solo a los que atendió. |
| **Derechos del titular** | El cliente edita sus datos en "Mi perfil" y puede **eliminar su cuenta**: se borran nombre, correo y teléfono, se cancelan sus citas futuras y se cierran sus sesiones. Las citas pasadas quedan anonimizadas para la contabilidad de la barbería. |
| **Transparencia** | Página `/legal/` con términos y política de privacidad. **Es una plantilla: debe revisarla un abogado** y completarse con la razón social, el RUC y el correo de contacto. |

## Configuración obligatoria en producción (Render)

| Variable | Valor |
|---|---|
| `DEBUG` | `False` |
| `SECRET_KEY` | Una clave larga y aleatoria, solo en Render |
| `NUM_PROXIES` | `1` (si no, el límite de intentos de login se comparte entre todos los usuarios) |
| `ADMIN_URL` | Una ruta difícil de adivinar, por ejemplo `gestion-7f3k2/` |
| `DB_SSL_REQUIRE` | `True` |
| `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` | Solo tu dominio |
| `SITE_URL` | `https://tudominio.com` (se usa en los links de los correos) |

## Lo que falta fuera del código (organizativo)

1. **Copias de seguridad diarias** de la base de datos, con una restauración de prueba al mes (A.8.13).
2. **Análisis de riesgos** y una **política de seguridad** escrita de una página: quién tiene acceso a qué, qué hacer si hay un incidente (A.5.1, A.5.24).
3. **Contrato de encargo de tratamiento** con cada barbería: ella es responsable de los datos de sus clientes y tú eres el encargado (LOPDP).
4. **Revisión legal** de `/legal/` y registro como responsable de tratamiento si aplica.
5. **Monitoreo de errores** (por ejemplo, Sentry) y alertas si el servicio se cae (A.8.16).
6. **Actualizar dependencias** cada mes (`pip list --outdated`) y revisar avisos de seguridad (A.8.8).
7. **Verificación en dos pasos (2FA)** para tu cuenta de super-administrador (pendiente en el código).
8. **Política de contenido (CSP):** hoy los estilos se cargan desde un CDN; para endurecerla, generar el CSS en el servidor (también mejora la velocidad).
