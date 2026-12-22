"""
Función: Aplicaciones sugeridas para los ejercicios/prácticas de un curso.

Cuenta los tipos de archivo de las carpetas de ejercicios (.py, .blend, .psd...) y elige, entre las
aplicaciones instaladas, las que abren la mayor parte de ellos. Qué aplicación abre cada tipo lo dice
el sistema (ver app_catalog.apps_for_extension).

No depende de Qt, para poder probarlo sin interfaz.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import time
from collections import Counter
from typing import Dict, Iterable, List, Tuple

from app.config import VIDEO_EXTS, AUDIO_EXTS
from app.logic import app_catalog
from app.logic.app_catalog import CatalogApp
from app.logic.course_layout import TEST_EXT, is_exercise_dir

MAX_SUGGESTIONS = 5
MAX_EXTENSIONS = 6                  # Tipos de archivo que se tienen en cuenta (los más frecuentes).

# Límites de la revisión del curso: basta una muestra, y así no se nota en discos lentos o cursos enormes.
_MAX_FILES = 5000
_MAX_SECONDS = 2.0

# Carpetas generadas o de dependencias: tienen miles de archivos que no son del ejercicio.
_SKIPPED_DIRS = {"node_modules", "__pycache__", "venv", "env", "bin", "obj", "dist", "build", "vendor", "packages"}

# Archivos que no dicen nada sobre la aplicación del curso.
_IGNORED_EXTS = {TEST_EXT, ".exe", ".dll", ".pyc", ".class", ".lnk", ".url", ".desktop", ".ini", ".db", ".log", ".tmp",
                 ".zip", ".rar", ".7z", ".gz", ".tar", ".lock", ".map", ".srt", ".vtt"}

# Enunciados, imágenes y datos que acompañan a ejercicios de cualquier tema: solo cuentan si las carpetas de
# ejercicios no tienen nada más (por ejemplo, las fotos de un curso de fotografía).
_COMMON_EXTS = {".txt", ".md", ".pdf", ".rtf", ".json", ".xml", ".csv", ".yml", ".yaml",
                ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".svg", ".webp", ".ico"}


# =================================================
# TIPOS DE ARCHIVO DEL CURSO
# =================================================

def exercise_extensions(course_path: str, prefixes: Iterable[str]) -> Dict[str, int]:
    """{extensión: cantidad} de las carpetas de ejercicios, de más a menos frecuente. Si el curso no tiene esas
    carpetas, se miran los archivos que acompañan a los vídeos, sin contar portadas, textos ni PDF: no dicen de qué
    es el curso. Vacío si no hay nada que permita sugerir una aplicación."""
    prefixes = tuple(prefixes)
    exercises: Counter = Counter()
    others: Counter = Counter()
    deadline = time.monotonic() + _MAX_SECONDS
    pending: List[Tuple[str, bool]] = [(course_path, False)] if course_path else []
    files = 0

    while pending and files < _MAX_FILES and time.monotonic() < deadline:
        folder, is_exercise = pending.pop()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            name = entry.name.lower()
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if name not in _SKIPPED_DIRS and not name.startswith("."):
                    pending.append((entry.path, is_exercise or is_exercise_dir(name, prefixes)))
                continue
            files += 1
            ext = os.path.splitext(name)[1]
            if ext and ext not in _IGNORED_EXTS and ext not in VIDEO_EXTS + AUDIO_EXTS:
                (exercises if is_exercise else others)[ext] += 1

    counts = _specific(exercises) or _specific(others) or exercises
    # Con el mismo número de archivos, orden alfabético: el resultado no depende del orden del disco.
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return dict(ordered[:MAX_EXTENSIONS])


def _specific(counts: Counter) -> Counter:
    return Counter({ext: n for ext, n in counts.items() if ext not in _COMMON_EXTS})


# =================================================
# APLICACIONES SUGERIDAS
# =================================================

def suggest_apps(apps: List[CatalogApp], extensions: Dict[str, int]) -> List[CatalogApp]:
    """Aplicaciones de 'apps' que abren más archivos del curso. A igualdad, primero la que el sistema prefiere."""
    covered: Counter = Counter()
    position: Counter = Counter()
    by_reference = {}
    for ext, count in extensions.items():
        for index, app in enumerate(app_catalog.apps_for_extension(ext, apps)):
            by_reference[app.reference] = app
            covered[app.reference] += count
            position[app.reference] += index * count
    # Puesto medio en las listas del sistema, para comparar aplicaciones que abren los mismos archivos.
    ranking = sorted(by_reference, key=lambda ref: (-covered[ref], position[ref] / covered[ref]))
    return [by_reference[ref] for ref in ranking[:MAX_SUGGESTIONS]]
