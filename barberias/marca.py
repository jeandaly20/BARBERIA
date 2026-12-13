"""La marca de cada barbería: colores (temas) y fotos (logo, portada, productos).

Los temas son una lista cerrada y no un color libre: así cada combinación ya tiene buen
contraste (texto legible sobre botones) y lo que se inyecta en el CSS nunca es texto que haya
escrito un usuario."""
import re

from django.db import transaction
from rest_framework import serializers

from .models import Imagen

# Cada valor es "R G B" para usar en Tailwind como rgb(var(--c-x) / <alpha-value>).
TEMAS = {
    "ambar": {
        "nombre": "Ámbar", "muestra": "#f59e0b",
        "primary": "255 193 116", "primary-container": "245 158 11", "on-primary-container": "97 59 0",
        "on-primary": "71 42 0", "secondary": "255 183 125", "secondary-container": "217 119 7",
    },
    "dorado": {
        "nombre": "Dorado", "muestra": "#d4a72c",
        "primary": "242 212 138", "primary-container": "212 167 44", "on-primary-container": "61 44 0",
        "on-primary": "61 44 0", "secondary": "233 196 106", "secondary-container": "184 134 11",
    },
    "rojo": {
        "nombre": "Rojo", "muestra": "#dc2626",
        "primary": "255 179 173", "primary-container": "220 38 38", "on-primary-container": "255 255 255",
        "on-primary": "95 20 16", "secondary": "255 180 168", "secondary-container": "185 28 28",
    },
    "azul": {
        "nombre": "Azul", "muestra": "#2563eb",
        "primary": "158 202 255", "primary-container": "37 99 235", "on-primary-container": "255 255 255",
        "on-primary": "0 47 101", "secondary": "168 200 255", "secondary-container": "29 78 216",
    },
    "esmeralda": {
        "nombre": "Esmeralda", "muestra": "#10b981",
        "primary": "110 231 183", "primary-container": "16 185 129", "on-primary-container": "0 56 42",
        "on-primary": "0 56 40", "secondary": "139 224 192", "secondary-container": "5 150 105",
    },
    "violeta": {
        "nombre": "Violeta", "muestra": "#7c3aed",
        "primary": "208 188 255", "primary-container": "124 58 237", "on-primary-container": "255 255 255",
        "on-primary": "46 16 101", "secondary": "220 198 255", "secondary-container": "109 40 217",
    },
    "rosa": {
        "nombre": "Rosa", "muestra": "#db2777",
        "primary": "255 176 205", "primary-container": "219 39 119", "on-primary-container": "255 255 255",
        "on-primary": "92 17 51", "secondary": "255 177 200", "secondary-container": "190 24 93",
    },
    "plata": {
        "nombre": "Plata", "muestra": "#cbd5e1",
        "primary": "226 232 240", "primary-container": "203 213 225", "on-primary-container": "30 41 59",
        "on-primary": "30 41 59", "secondary": "207 216 227", "secondary-container": "148 163 184",
    },
}

VARIABLES_TEMA = ["primary", "primary-container", "on-primary-container", "on-primary", "secondary", "secondary-container"]


def variables_tema(clave):
    tema = TEMAS.get(clave) or TEMAS["ambar"]
    return {v: tema[v] for v in VARIABLES_TEMA}


def css_tema(clave):
    """Bloque :root con las variables del tema. Solo sale de TEMAS (nunca de texto del usuario),
    así que es seguro marcarlo como HTML confiable en la plantilla."""
    return ":root{" + "".join(f"--c-{k}:{v};" for k, v in variables_tema(clave).items()) + "}"


def temas_para_elegir():
    return [
        {"id": k, "nombre": t["nombre"], "muestra": t["muestra"], "colores": variables_tema(k)}
        for k, t in TEMAS.items()
    ]


# --------------------------------------------------------------------------- imágenes

TAMANO_MAXIMO = 800 * 1024  # el navegador la achica antes de subirla; esto es el tope duro


def tipo_de_imagen(datos: bytes):
    """Reconoce el formato por sus primeros bytes ("firma"), no por el nombre del archivo ni por
    lo que diga el navegador: así no se puede colar un HTML o un script haciéndolo pasar por foto."""
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


def guardar_imagen(barberia, archivo):
    """Valida y guarda la foto subida. Devuelve el objeto Imagen."""
    if archivo is None:
        raise serializers.ValidationError("Elige una foto.")
    if archivo.size > TAMANO_MAXIMO:
        raise serializers.ValidationError("La foto pesa demasiado (máximo 800 KB).")
    datos = archivo.read(TAMANO_MAXIMO + 1)
    tipo = tipo_de_imagen(datos)
    if tipo is None:
        raise serializers.ValidationError("El archivo no es una foto válida (usa JPG, PNG o WEBP).")
    return Imagen.objects.create(barberia=barberia, tipo_contenido=tipo, datos=datos, tamano=len(datos))


def reemplazar_imagen(objeto, campo, nueva):
    """Pone `nueva` (o None) en objeto.campo y borra la foto anterior para no acumular basura."""
    with transaction.atomic():
        anterior_id = getattr(objeto, f"{campo}_id")
        setattr(objeto, campo, nueva)
        objeto.save(update_fields=[campo])
        if anterior_id:
            Imagen.objects.filter(pk=anterior_id).delete()


def url_imagen(imagen_id):
    return f"/media/i/{imagen_id}/" if imagen_id else None


# --------------------------------------------------------------------------- redes sociales


_USUARIO_RED = re.compile(r"^[A-Za-z0-9._-]{1,60}$")


def limpiar_usuario_red(valor, nombre_red, maximo=40):
    """Acepta "@usuario", "usuario" o el link completo (instagram.com/usuario) y guarda solo el
    usuario. Así el link siempre se arma con el dominio oficial de la red y nadie puede poner un
    link a otra página haciéndolo pasar por su Instagram."""
    valor = (valor or "").strip()
    if not valor:
        return ""
    if "/" in valor:
        partes = [p for p in valor.split("?")[0].split("/") if p]
        valor = partes[-1] if partes else ""
    valor = valor.lstrip("@")
    if not _USUARIO_RED.match(valor) or len(valor) > maximo:
        raise serializers.ValidationError(f"Usuario de {nombre_red} no válido (solo letras, números, punto y guion bajo).")
    return valor


def campo_red():
    # Se acepta texto largo (el link completo) y validate_<red> lo deja en solo el usuario.
    return serializers.CharField(max_length=300, required=False, allow_blank=True)


class RedesMixin:
    """Validación común de instagram/tiktok/facebook para los serializers que los tengan.
    Quien la use declara además: instagram = campo_red(), tiktok = campo_red(), facebook = campo_red()."""

    def validate_instagram(self, valor):
        return limpiar_usuario_red(valor, "Instagram")

    def validate_tiktok(self, valor):
        return limpiar_usuario_red(valor, "TikTok")

    def validate_facebook(self, valor):
        return limpiar_usuario_red(valor, "Facebook", maximo=60)
