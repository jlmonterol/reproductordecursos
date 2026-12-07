"""
Función: Funciones auxiliares de texto.

Convierte milisegundos a formato de tiempo "MM:SS", limpia nombres de archivos
(quita "01 - "), formatea fechas y convierte texto con enlaces a HTML clicable.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import re
import html
from app.utils.i18n import tr

# =================================================
# FUNCIÓN FORMAT_MS_TO_TIME (FORMATO DE TIEMPO)
# =================================================

# Recibe una cantidad de milisegundos (int) y la convierte en una cadena legible tipo reloj: "MM:SS" (ej: 05:30) o "HH:MM:SS" (ej: 01:15:20) si supera la hora.

def format_ms_to_time(ms: int) -> str:
    """Convierte milisegundos a formato MM:SS o HH:MM:SS"""
    if ms < 0:
        ms = 0

    total_seconds = int(ms / 1000)
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60
    seconds = total_seconds % 60

    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    return f"{minutes:02d}:{seconds:02d}"

# =================================================
# FUNCIÓN SAFE_RELPATH (RUTA RELATIVA SEGURA)
# =================================================

# Calcula la ruta relativa de un archivo respecto al curso.
# En Windows, os.path.relpath lanza ValueError si ambas rutas están en unidades distintas (ej: C:\ y E:\); en ese caso se devuelve la ruta absoluta para no romper la aplicación.

def safe_relpath(path: str, start: str) -> str:
    """Devuelve la ruta relativa o, si no es posible, la ruta absoluta."""
    try:
        return os.path.relpath(path, start)
    except ValueError:
        return os.path.abspath(path)

# =================================================
# FUNCIÓN GET_MEDIA_PATH (RUTA DEL MEDIO)
# =================================================

# Los nodos del árbol guardan la ruta con claves distintas según su origen ("path" en vídeos, "audio_path" en audios). Esta función centraliza esa lectura.

def get_media_path(info: dict) -> str:
    """Devuelve la ruta del medio almacenada en la metadata de un nodo."""
    if not info:
        return ""
    return info.get("path") or info.get("audio_path") or info.get("video_path") or ""

# =================================================
# FUNCIÓN NATURAL_SORT_KEY (ORDEN NATURAL)
# =================================================

# Clave para sorted() que compara los números por su valor: "2 - Tema" va antes que "10 - Tema" (el orden alfabético puro los invertía).
# Tampoco distingue mayúsculas/minúsculas.

def natural_sort_key(name: str):
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.casefold())
            for part in re.split(r"(\d+)", name) if part]

# =================================================
# FUNCIÓN FORMAT_PLAYBACK_RATE (VELOCIDAD)
# =================================================

# Formatea el valor flotante de la velocidad de reproducción para mostrarlo en la interfaz (ej: convierte 1.0 en "x1.0").

def format_playback_rate(rate: float) -> str:
    """Formatea la velocidad de reproducción (ej. 1.0 -> x1.0)"""
    return f"x{rate:.1f}"

# =================================================
# FUNCIÓN CLEAN_TITLE_TEXT (LIMPIEZA DE TÍTULOS)
# =================================================

# Elimina los prefijos numéricos de los nombres de archivos o carpetas para mostrar un título más limpio en la interfaz.
# Ej: Transforma "01 - Introducción" en "Introducción".

def clean_title_text(text: str) -> str:
    """Elimina la numeración 'XX - ' del inicio si existe."""
    parts = text.split(" - ", 1)
    if len(parts) > 1 and parts[0].strip().isdigit():
        return parts[1].strip()
    return text

# =================================================
# FUNCIÓN FORMAT_DATE_NAME (FORMATO DE FECHAS)
# =================================================

# Detecta nombres de archivos que contienen fechas (DD-MM-AAAA) y los convierte a un formato de texto largo y elegante en español.
# Ej: "23-01-2025" -> "23 de Enero del 2025".

def format_date_name(filename: str, include_index: bool = True) -> str:
    name_no_ext = os.path.splitext(filename)[0]

    # Regex: Detecta
    match = re.match(r'^\s*(\d+\s*-\s*)?(\d{2})-(\d{2})-(\d{4})\s*$', name_no_ext)

    if not match:
        return name_no_ext

    prefix = match.group(1) or ""
    day = int(match.group(2))
    month = int(match.group(3))
    year = int(match.group(4))

    meses = {
        1: tr("Enero"), 2: tr("Febrero"), 3: tr("Marzo"), 4: tr("Abril"),
        5: tr("Mayo"), 6: tr("Junio"), 7: tr("Julio"), 8: tr("Agosto"),
        9: tr("Septiembre"), 10: tr("Octubre"), 11: tr("Noviembre"), 12: tr("Diciembre")
    }
    mes_nombre = meses.get(month, str(month))

    date_str = tr("{day} de {month} del {year}", day=f"{day:02d}", month=mes_nombre, year=year)

    if include_index and prefix:
        return f"{prefix}{date_str}"

    return date_str

# =================================================
# FUNCIÓN TEXT_TO_HTML_LINK (ENLACES CLICABLES)
# =================================================

# Convierte texto plano que contenga URLs (http://...) en código HTML válido con etiquetas <a> para que sean clicables dentro de los widgets de PyQt.
# También aplica estilos de color personalizados (para modo oscuro/claro).

# Expresión regular compartida para detectar URLs en texto plano.
URL_PATTERN = re.compile(r'((?:https?://|www\.)[^\s<>"]+)')

# Signos que suelen pegarse al final de una URL en un texto pero no forman parte de ella (ej: "visita https://x.com.").
URL_TRAILING_PUNCTUATION = ".,;:!?)]}'\""

def url_to_href(url: str) -> str:
    """Añade el protocolo a las URLs que empiezan por 'www.'."""
    return "http://" + url if url.startswith("www.") else url

# Convierte texto plano en un fragmento HTML: escapa caracteres especiales, convierte las URLs en enlaces <a> y los saltos de línea en <br>.

def plain_text_to_html_fragment(text: str) -> str:
    safe_text = html.escape(text)

    def link_wrap(match):
        url = match.group(1)
        # Separar la puntuación final que no pertenece a la URL.
        trailing = ""
        while url and url[-1] in URL_TRAILING_PUNCTUATION:
            trailing = url[-1] + trailing
            url = url[:-1]
        # 'url' ya viene escapada (ej: &amp;), válida tanto para el atributo href como para el texto visible.
        return f'<a href="{url_to_href(url)}">{url}</a>{trailing}'

    linked_text = URL_PATTERN.sub(link_wrap, safe_text)
    return linked_text.replace("\n", "<br>")

def text_to_html_link(text: str, link_color: str) -> str:
    linked_text = plain_text_to_html_fragment(text)
    return f"""
    <html>
    <head><style>a {{ color: {link_color}; text-decoration: underline; }}</style></head>
    <body>{linked_text}</body>
    </html>
    """