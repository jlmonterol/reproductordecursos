"""
Función: Conversión de formatos de los apuntes.

Los apuntes se guardan como HTML (texto enriquecido: negrita, colores, resaltado,
listas, enlaces). Las versiones anteriores los guardaban como texto plano, por lo
que aquí se detecta el formato almacenado y se ofrecen conversiones a texto plano,
Markdown y fragmento HTML para la exportación.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import re

from PyQt6.QtGui import QTextDocument

from app.utils.helpers import plain_text_to_html_fragment

# =================================================
# MARCAS DE TIEMPO (ENLACES "rc-time:SEGUNDOS")
# =================================================

# En los apuntes, una marca de tiempo es un enlace con el texto "[12:34]" y la dirección "rc-time:754".
# Con Ctrl + clic el vídeo salta a ese punto. Al exportar se quedan como texto ("[12:34]").

TIME_LINK_PREFIX = "rc-time:"
_TIME_ANCHOR_RE = re.compile(r'<a\s[^>]*href="rc-time:\d+"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)


def time_href(ms: int) -> str:
    return f"{TIME_LINK_PREFIX}{max(0, int(ms)) // 1000}"


# Milisegundos de una marca de tiempo, o None si el enlace no lo es.
def parse_time_href(href: str):
    if href and href.startswith(TIME_LINK_PREFIX) and href[len(TIME_LINK_PREFIX):].isdigit():
        return int(href[len(TIME_LINK_PREFIX):]) * 1000
    return None


# Texto visible de una marca: "[12:34]" o "[1:02:03]".
def time_label(ms: int) -> str:
    total = max(0, int(ms)) // 1000
    hours, minutes, seconds = total // 3600, total % 3600 // 60, total % 60
    return f"[{hours}:{minutes:02d}:{seconds:02d}]" if hours else f"[{minutes:02d}:{seconds:02d}]"


# Quita el enlace de las marcas de tiempo (para exportar): queda solo el texto "[12:34]".
def strip_time_links(html: str) -> str:
    return _TIME_ANCHOR_RE.sub(r"\1", html or "")

# =================================================
# DETECCIÓN DE FORMATO (IS_RICH_NOTE)
# =================================================

# Devuelve True si el apunte almacenado ya es HTML (guardado por el editor enriquecido) y False si es texto plano de versiones anteriores.
# Solo se considera HTML lo que genera el propio editor (QTextDocument.toHtml empieza por <!DOCTYPE HTML>), así un apunte antiguo que contenga, por ejemplo, "<div>" como texto se sigue tratando como texto plano.

def is_rich_note(stored: str) -> bool:
    if not stored:
        return False
    head = stored.lstrip()[:30].lower()
    return head.startswith("<!doctype html") or head.startswith("<html")

# =================================================
# CARGA COMO DOCUMENTO (NOTE_TO_DOCUMENT)
# =================================================

# Crea un QTextDocument a partir del apunte almacenado, sea HTML o texto plano. Los apuntes antiguos en texto plano se convierten conservando los saltos de línea y transformando las URLs en enlaces.

def note_to_html(stored: str) -> str:
    if not stored:
        return ""
    if is_rich_note(stored):
        return stored
    return plain_text_to_html_fragment(stored)

def note_to_document(stored: str) -> QTextDocument:
    doc = QTextDocument()
    doc.setHtml(note_to_html(stored))
    return doc

# =================================================
# CONVERSIONES PARA EXPORTAR
# =================================================

# Texto plano (para CSV). Los enlaces se conservan mostrando su URL si el texto visible es distinto, para no perder la información.

def note_to_plain_text(stored: str) -> str:
    if not stored:
        return ""
    if not is_rich_note(stored):
        return stored.strip()

    doc = note_to_document(strip_time_links(stored))
    text = doc.toPlainText()

    # Añadir la URL entre paréntesis a los enlaces cuyo texto visible no es la propia URL.
    links = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            fragment = it.fragment()
            fmt = fragment.charFormat()
            if fmt.isAnchor() and fmt.anchorHref():
                visible = fragment.text()
                href = fmt.anchorHref()
                if visible.strip() and visible.strip() not in href:
                    links.append((visible, href))
            it += 1
        block = block.next()

    for visible, href in links:
        text = text.replace(visible, f"{visible} ({href})", 1)

    # El carácter U+2029 (separador de párrafo) y U+2028 aparecen en toPlainText en algunos casos.
    return text.replace(" ", "\n").replace(" ", "\n").strip()

# Markdown (Qt 6 lo genera directamente desde el documento).

def note_to_markdown(stored: str) -> str:
    if not stored:
        return ""
    doc = note_to_document(strip_time_links(stored))
    return doc.toMarkdown().strip()

# Fragmento HTML (solo el contenido de <body>) para incrustar varios apuntes en un único documento exportado.

_BODY_RE = re.compile(r"<body[^>]*>(.*)</body>", re.IGNORECASE | re.DOTALL)

def note_to_html_fragment(stored: str) -> str:
    if not stored:
        return ""
    if not is_rich_note(stored):
        return plain_text_to_html_fragment(stored)
    stored = strip_time_links(stored)
    match = _BODY_RE.search(stored)
    return match.group(1).strip() if match else stored

# =================================================
# APUNTE VACÍO (IS_NOTE_EMPTY)
# =================================================

def is_note_empty(stored: str) -> bool:
    return not note_to_plain_text(stored).strip()
