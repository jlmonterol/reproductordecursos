"""
Función: Escáner de la biblioteca de cursos.

Recorre una carpeta raíz (por ejemplo "D:/Cursos") y encuentra los cursos que contiene,
sin cargar ninguno. Para cada curso calcula un resumen ligero (capítulos y número de
vídeos/audios) que se guarda en la base de datos para mostrar la biblioteca y el progreso.

Regla: una carpeta es un curso si contiene vídeos/audios directamente o dentro de sus
capítulos (subcarpetas inmediatas). Al encontrar un curso no se sigue bajando dentro de él.

Matiz para no confundir una carpeta "contenedora" con un curso: si la carpeta no tiene
medios propios, más de la mitad de sus subcarpetas con contenido multimedia deben
tener los medios directamente (es decir, ser capítulos). Así "D:/Cursos" (cuyos hijos
son cursos con capítulos) no se toma como un curso aunque uno de sus hijos tenga vídeos
sueltos, y un curso con carpetas extra ("00 - Recursos", "Extras") sigue siéndolo.

Colecciones de audios por fechas (p. ej. "Grabaciones/2025/01 - 02-01-2025/01 - 02-01-2025.m4a"):
una carpeta sin medios propios cuyo contenido son solo audios es UNA colección (no un curso por
cada año) si tiene datos propios de curso (info.txt o una imagen de portada) o si sus
subcarpetas con audios tienen nombre de año ("2024", "2025"...).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
from typing import Dict, List, Any, Optional, Callable

from app.config import VIDEO_EXTS, AUDIO_EXTS
from app.utils.helpers import natural_sort_key

MEDIA_EXTS = VIDEO_EXTS + AUDIO_EXTS

# Profundidad máxima de búsqueda bajo la raíz (0 = la propia raíz).
DEFAULT_MAX_DEPTH = 4

# Carpetas que nunca se consideran cursos ni se recorren.
_SKIP_DIRS = {"$recycle.bin", "system volume information", "__pycache__", ".git", "node_modules"}


def _list_dir(path: str):
    try:
        with os.scandir(path) as it:
            return [e for e in it if not e.name.startswith(".")]
    except OSError:
        return []


def _is_media(name: str) -> bool:
    return name.lower().endswith(MEDIA_EXTS)


def _is_video(name: str) -> bool:
    return name.lower().endswith(VIDEO_EXTS)


# Tipos de medio que hay dentro de 'path' (hasta 'depth' niveles): {"audio", "video"}.
def _media_kinds_within(path: str, depth: int) -> set:
    kinds = set()
    for e in _list_dir(path):
        if e.is_file() and _is_media(e.name):
            kinds.add("video" if _is_video(e.name) else "audio")
        elif depth > 0 and e.is_dir() and e.name.lower() not in _SKIP_DIRS:
            kinds |= _media_kinds_within(e.path, depth - 1)
        if "video" in kinds:
            break  # Con un vídeo basta para saber que no es una colección de audios.
    return kinds


# Carpeta sin medios propios que agrupa solo audios por años o con datos de curso (ver la explicación de arriba).
def _is_audio_collection(path: str, entries) -> bool:
    if _media_kinds_within(path, 4) != {"audio"}:
        return False
    names = [e.name.lower() for e in entries if e.is_file()]
    has_course_data = "info.txt" in names or any(n.endswith((".png", ".jpg", ".jpeg")) for n in names)
    if has_course_data:
        return True
    media_dirs = [e for e in entries if e.is_dir() and e.name.lower() not in _SKIP_DIRS
                  and _has_media_within(e.path, 3)]
    return bool(media_dirs) and all(e.name.isdigit() and len(e.name) == 4 for e in media_dirs)


def _count_audio_recursive(path: str, depth: int = 0) -> int:
    if depth > 6:
        return 0
    total = 0
    for e in _list_dir(path):
        if e.is_file() and e.name.lower().endswith(AUDIO_EXTS):
            total += 1
        elif e.is_dir() and e.name.lower() not in _SKIP_DIRS:
            total += _count_audio_recursive(e.path, depth + 1)
    return total


# Indica si hay algún medio dentro de 'path' hasta 'depth' niveles por debajo.
def _has_media_within(path: str, depth: int) -> bool:
    for e in _list_dir(path):
        if e.is_file() and _is_media(e.name):
            return True
    if depth <= 0:
        return False
    return any(_has_media_within(e.path, depth - 1)
               for e in _list_dir(path) if e.is_dir() and e.name.lower() not in _SKIP_DIRS)


# =================================================
# FUNCIÓN SUMMARIZE_COURSE (RESUMEN DE UN CURSO)
# =================================================

# Devuelve el resumen de una carpeta si es un curso, o None si no lo es.
# Cursos de vídeo: medios en la raíz + medios directos de cada capítulo (igual que el árbol).
# Cursos de audio (sin vídeos): se cuentan los audios de forma recursiva (igual que el árbol de audios).

def summarize_course(path: str) -> Optional[Dict[str, Any]]:
    entries = _list_dir(path)
    root_media = [e.name for e in entries if e.is_file() and _is_media(e.name)]
    has_video = any(_is_video(n) for n in root_media)

    chapters = []
    for e in sorted((e for e in entries if e.is_dir() and e.name.lower() not in _SKIP_DIRS),
                    key=lambda e: natural_sort_key(e.name)):
        files = [c.name for c in _list_dir(e.path) if c.is_file() and _is_media(c.name)]
        has_video = has_video or any(_is_video(n) for n in files)
        chapters.append({"name": e.name, "path": e.path, "media": len(files)})

    direct_total = len(root_media) + sum(c["media"] for c in chapters)
    audio_collection = not root_media and _is_audio_collection(path, entries)
    if direct_total == 0 and not audio_collection:
        return None

    # Sin medios propios: comprobar que sus subcarpetas con contenido son mayoritariamente capítulos.
    if not root_media and not audio_collection:
        with_media = [c for c in chapters if c["media"] or _has_media_within(c["path"], 3)]
        as_chapters = [c for c in with_media if c["media"]]
        if len(as_chapters) * 2 <= len(with_media):
            return None

    if has_video:
        total = direct_total
        is_audio = False
    else:
        total = _count_audio_recursive(path)
        is_audio = True
        for c in chapters:
            c["media"] = _count_audio_recursive(c["path"])

    return {
        "path": os.path.abspath(path),
        "name": os.path.basename(os.path.normpath(path)),
        "is_audio": is_audio,
        "total_media": total,
        "structure": {"chapters": [{"name": c["name"], "media": c["media"]} for c in chapters if c["media"]]},
    }


# =================================================
# FUNCIÓN SCAN_LIBRARY (BUSCAR CURSOS BAJO UNA RAÍZ)
# =================================================

# Devuelve la lista de cursos encontrados (ordenada por nombre). 'on_progress(ruta)' permite a la interfaz mostrar qué carpeta se está revisando y mantenerse viva.

def scan_library(root: str, max_depth: int = DEFAULT_MAX_DEPTH,
                 on_progress: Optional[Callable[[str], None]] = None) -> List[Dict[str, Any]]:
    found: List[Dict[str, Any]] = []

    def visit(path: str, depth: int):
        if on_progress:
            on_progress(path)
        summary = summarize_course(path)
        if summary:
            found.append(summary)
            return  # Es un curso: no se buscan cursos dentro de sus capítulos.
        if depth >= max_depth:
            return
        for e in sorted(_list_dir(path), key=lambda e: natural_sort_key(e.name)):
            if e.is_dir() and e.name.lower() not in _SKIP_DIRS:
                visit(e.path, depth + 1)

    if os.path.isdir(root):
        visit(os.path.abspath(root), 0)
    found.sort(key=lambda c: natural_sort_key(c["name"]))
    return found
