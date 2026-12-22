"""
Función: Localiza los tests (.test) de un curso, sea cual sea su organización.

No todos los cursos siguen "capítulo/vídeos + capítulo/Tests". También se admiten:
- Todos los vídeos/audios en la raíz y una sola carpeta "Tests" (y otra "Ejercicios") para todo el curso.
- Capítulos con vídeos y una carpeta "Tests" común en la raíz del curso.
- Tests sueltos junto a los vídeos, o dentro de la carpeta de ejercicios.

No depende de la interfaz gráfica.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import unicodedata
from typing import Iterable, List, Tuple

from app.config import VIDEO_EXTS, AUDIO_EXTS
from app.utils.helpers import natural_sort_key

TEST_EXT = ".test"

# Inicio del nombre (sin acentos ni mayúsculas) de las carpetas que contienen tests.
TEST_DIR_PREFIXES = ("test", "evaluacion", "cuestionario", "exam", "quiz", "assessment")   # "exam": examen, exams.

# Niveles de subcarpetas que se revisan dentro de una carpeta de tests ("Tests/Capítulo 1/x.test").
_MAX_TEST_DEPTH = 2
# Niveles que se revisan para saber si una carpeta tiene vídeos/audios.
_MAX_MEDIA_DEPTH = 4


def _list_dir(path: str) -> List[str]:
    try:
        return sorted(os.listdir(path), key=natural_sort_key)
    except OSError:
        return []


# Nombre comparable: sin acentos, mayúsculas ni espacios repetidos.
def name_key(name: str) -> str:
    decomposed = unicodedata.normalize("NFD", name)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(plain.casefold().split())


# True si el nombre de una carpeta empieza por alguno de los prefijos de ejercicios (sin distinguir acentos ni mayúsculas).
def is_exercise_dir(name: str, prefixes: Iterable[str]) -> bool:
    keys = tuple(key for key in map(name_key, prefixes) if key)
    return bool(keys) and name_key(name).startswith(keys)


def _is_test(name: str) -> bool:
    return name.lower().endswith(TEST_EXT)


# =================================================
# FUNCIÓN FIND_TESTS (TESTS DE UNA CARPETA)
# =================================================

# Devuelve (tests, carpetas): las rutas de los .test sueltos en 'folder' y de los que hay en sus carpetas de tests o
# de ejercicios, y los nombres de esas carpetas (no son capítulos). Las carpetas con vídeos/audios propios no se
# revisan: son capítulos y buscan sus propios tests.

def find_tests(folder: str, exercise_prefixes: Iterable[str] = ()) -> Tuple[List[str], List[str]]:
    entries = _list_dir(folder)
    tests = [os.path.join(folder, e) for e in entries if _is_test(e) and os.path.isfile(os.path.join(folder, e))]
    dirs = []
    exercise_prefixes = tuple(exercise_prefixes)

    for entry in entries:
        path = os.path.join(folder, entry)
        if not os.path.isdir(path):
            continue
        children = _list_dir(path)
        if _has_media(path, _MAX_MEDIA_DEPTH):
            continue
        by_name = name_key(entry).startswith(TEST_DIR_PREFIXES) or is_exercise_dir(entry, exercise_prefixes)
        if by_name or any(_is_test(c) for c in children):
            dirs.append(entry)
            tests.extend(_tests_within(path, _MAX_TEST_DEPTH))
    return tests, dirs


def _has_media(path: str, depth: int) -> bool:
    entries = _list_dir(path)
    if any(e.lower().endswith(VIDEO_EXTS + AUDIO_EXTS) for e in entries):
        return True
    return depth > 0 and any(_has_media(os.path.join(path, e), depth - 1)
                             for e in entries if os.path.isdir(os.path.join(path, e)))


def _tests_within(path: str, depth: int) -> List[str]:
    found, subdirs = [], []
    for entry in _list_dir(path):
        full = os.path.join(path, entry)
        if os.path.isdir(full):
            subdirs.append(full)
        elif _is_test(entry):
            found.append(full)
    if depth > 0:
        for sub in subdirs:
            found.extend(_tests_within(sub, depth - 1))
    return found
