"""
Función: Búsqueda en los cursos (nombres de vídeos/audios y secciones, apuntes y descripciones).

Se busca en el vídeo/audio actual, en el curso abierto o en todos los cursos de la biblioteca, con una
condición sobre el texto (contiene, no contiene, igual a, diferente de, empieza por) y filtros opcionales:
visto / no visto, con / sin apuntes y fechas (visto o apunte modificado después / antes de un día).

- No distingue mayúsculas ni acentos ("introduccion" encuentra "Introducción").
- Los nombres y secciones se leen de las carpetas con las mismas reglas que el árbol del curso;
  los apuntes salen de la base de datos (también los de cursos cuya carpeta ya no está disponible).
- En los apuntes, cada coincidencia lleva el minuto de la marca de tiempo anterior más cercana
  ([12:34]), para que al abrir el resultado el vídeo vaya directamente a ese punto.

Este módulo no tiene interfaz (se prueba solo); la ventana está en gui/dialogs/search_dialog.py.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import re
import unicodedata
from html.parser import HTMLParser
from dataclasses import dataclass, field
from typing import List, Optional, Set, Tuple

from app.config import VIDEO_EXTS, AUDIO_EXTS
from app.utils.helpers import natural_sort_key, format_date_name
from app.utils.notes_format import is_rich_note, parse_time_href

# =================================================
# CONSTANTES (CONDICIONES, ÁMBITOS Y FILTROS)
# =================================================

# Dónde buscar.
SCOPE_MEDIA, SCOPE_COURSE, SCOPE_LIBRARY = "media", "course", "library"

# Condición sobre el texto.
OP_CONTAINS, OP_NOT_CONTAINS, OP_EQUALS, OP_NOT_EQUALS, OP_STARTS = "contains", "not_contains", "equals", "not_equals", "starts"
OPERATORS = (OP_CONTAINS, OP_NOT_CONTAINS, OP_EQUALS, OP_NOT_EQUALS, OP_STARTS)

# En qué buscar ("course_info" no se elige aparte: va con las descripciones).
FIELD_NAME, FIELD_SECTION, FIELD_NOTES, FIELD_DESCRIPTION = "name", "section", "notes", "description"
FIELDS = (FIELD_NAME, FIELD_SECTION, FIELD_NOTES, FIELD_DESCRIPTION)

# Tipo de cada resultado.
KIND_MEDIA, KIND_NAME, KIND_SECTION, KIND_NOTES, KIND_DESCRIPTION, KIND_COURSE_INFO = (
    "media", "name", "section", "notes", "description", "course_info")

# Filtros.
STATUS_ANY, STATUS_DONE, STATUS_PENDING = "any", "done", "pending"
NOTES_ANY, NOTES_WITH, NOTES_WITHOUT = "any", "with", "without"
DATE_ANY, DATE_DONE_AFTER, DATE_DONE_BEFORE, DATE_NOTE_AFTER, DATE_NOTE_BEFORE = (
    "any", "done_after", "done_before", "note_after", "note_before")

MAX_RESULTS = 1000            # Más resultados no se muestran (se avisa en la ventana).
MAX_HITS_PER_TEXT = 20        # Coincidencias como máximo dentro de un mismo apunte o descripción.
SNIPPET_BEFORE, SNIPPET_AFTER = 40, 80
COURSE_INFO_FILE = "info.txt"


@dataclass
class SearchQuery:
    text: str = ""
    operator: str = OP_CONTAINS
    fields: Set[str] = field(default_factory=lambda: set(FIELDS))
    scope: str = SCOPE_COURSE
    status: str = STATUS_ANY
    notes: str = NOTES_ANY
    date_mode: str = DATE_ANY
    date: str = ""            # AAAA-MM-DD (solo si date_mode no es DATE_ANY)

    # True si hay algún filtro sobre los vídeos/audios (entonces las secciones y la info del curso no aparecen).
    def has_media_filters(self) -> bool:
        return self.status != STATUS_ANY or self.notes != NOTES_ANY or self.date_mode != DATE_ANY


# Un curso donde buscar.
@dataclass
class CourseTarget:
    path: str
    name: str
    is_audio: bool
    only_media: str = ""      # Ruta relativa: solo ese vídeo/audio (ámbito "vídeo/audio actual").


@dataclass
class SearchResult:
    kind: str
    course_path: str
    course_name: str
    is_audio: bool
    rel_path: str = ""        # Medio (o carpeta, en las secciones) relativo al curso.
    section: str = ""         # Sección tal como se ve en el árbol.
    name: str = ""            # Nombre del vídeo/audio tal como se ve en el árbol.
    snippet: str = ""         # Fragmento con la coincidencia.
    match_start: int = -1     # Posición de la coincidencia dentro de 'snippet' (-1 si no aplica).
    match_length: int = 0
    time_ms: Optional[int] = None   # Marca de tiempo anterior a la coincidencia (apuntes).
    done: bool = False
    available: bool = True    # False si el archivo/carpeta no existe en este equipo.

    @property
    def full_path(self) -> str:
        return os.path.join(self.course_path, self.rel_path) if self.rel_path else self.course_path


# =================================================
# NORMALIZACIÓN (SIN MAYÚSCULAS NI ACENTOS)
# =================================================

def _fold_char(c: str) -> str:
    decomposed = unicodedata.normalize("NFD", c)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold()


# Devuelve el texto normalizado y, para cada carácter normalizado, su posición en el original.
def fold_with_map(text: str) -> Tuple[str, List[int]]:
    out, index = [], []
    for i, c in enumerate(text):
        folded = _fold_char(c)
        out.append(folded)
        index.extend([i] * len(folded))
    return "".join(out), index


def fold(text: str) -> str:
    return fold_with_map(text)[0]


# =================================================
# APUNTES: TEXTO PLANO Y MARCAS DE TIEMPO
# =================================================

class _NoteParser(HTMLParser):
    _BLOCKS = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self.length = 0
        self.marks: List[Tuple[int, int]] = []   # (posición en el texto, milisegundos)
        self._skip = 0

    def _add(self, text: str):
        self.parts.append(text)
        self.length += len(text)

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "head", "title", "script"):
            self._skip += 1
        elif tag == "br":
            self._add("\n")
        elif tag in self._BLOCKS and self.length:
            self._add("\n")
        elif tag == "a":
            ms = parse_time_href(dict(attrs).get("href") or "")
            if ms is not None:
                self.marks.append((self.length, ms))

    def handle_endtag(self, tag):
        if tag in ("style", "head", "title", "script") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self._add(data)


# Texto plano de un apunte guardado (HTML del editor o texto de versiones anteriores) y sus marcas de tiempo.
def note_text_and_marks(stored: str) -> Tuple[str, List[Tuple[int, int]]]:
    if not stored:
        return "", []
    if not is_rich_note(stored):
        return stored, []
    parser = _NoteParser()
    parser.feed(stored)
    parser.close()
    return "".join(parser.parts).replace(" ", "\n").replace(" ", "\n"), parser.marks


def _time_before(marks: List[Tuple[int, int]], position: int) -> Optional[int]:
    found = None
    for pos, ms in marks:
        if pos <= position:
            found = ms
        else:
            break
    return found


# =================================================
# CONDICIÓN SOBRE EL TEXTO
# =================================================

# Coincidencias de 'query' en 'text': lista de (inicio, longitud) en el texto original.
# Las condiciones negativas y "igual a" se aplican al texto entero: devuelven [(0, 0)] si se cumplen.
def find_matches(text: str, query: str, operator: str, limit: int = MAX_HITS_PER_TEXT) -> List[Tuple[int, int]]:
    folded, index = fold_with_map(text)
    q = fold(query.strip())
    whole = fold(text.strip())
    if operator == OP_EQUALS:
        return [(0, 0)] if whole == q else []
    if operator == OP_NOT_EQUALS:
        return [(0, 0)] if whole != q else []
    if operator == OP_NOT_CONTAINS:
        return [] if q and q in folded else [(0, 0)]
    if operator == OP_STARTS:
        if not q:
            return [(0, 0)]
        lead = len(folded) - len(folded.lstrip())
        if folded[lead:].startswith(q):
            start = index[lead]
            end = index[lead + len(q) - 1] + 1
            return [(start, end - start)]
        return []
    # Contiene.
    if not q:
        return [(0, 0)]
    hits, pos = [], folded.find(q)
    while pos >= 0 and len(hits) < limit:
        start = index[pos]
        end = index[pos + len(q) - 1] + 1
        hits.append((start, end - start))
        pos = folded.find(q, pos + len(q))
    return hits


# Fragmento de una sola línea alrededor de la coincidencia: (texto, inicio_de_la_coincidencia_en_el_fragmento).
def make_snippet(text: str, start: int, length: int) -> Tuple[str, int]:
    if length <= 0:
        flat = " ".join(text.split())
        return (flat[:SNIPPET_BEFORE + SNIPPET_AFTER] + ("…" if len(flat) > SNIPPET_BEFORE + SNIPPET_AFTER else "")), -1
    a = max(0, start - SNIPPET_BEFORE)
    b = min(len(text), start + length + SNIPPET_AFTER)
    prefix = "…" if a > 0 else ""
    before = _flat(text[a:start]).lstrip()
    match = _flat(text[start:start + length])
    after = _flat(text[start + length:b]).rstrip()
    snippet = prefix + before + match + after + ("…" if b < len(text) else "")
    return snippet, len(prefix) + len(before)


def _flat(part: str) -> str:
    return re.sub(r"\s+", " ", part)


# Nombres con dos formas (la del árbol y la del archivo): las condiciones positivas se cumplen si alguna coincide;
# las negativas ("no contiene", "diferente de"), solo si se cumplen en las dos. Devuelve (nombre, (inicio, longitud)) o None.
def _match_names(names: List[str], text: str, operator: str):
    names = list(dict.fromkeys(names))
    if operator in (OP_NOT_CONTAINS, OP_NOT_EQUALS):
        return (names[0], (0, 0)) if all(find_matches(n, text, operator, 1) for n in names) else None
    for n in names:
        hits = find_matches(n, text, operator, 1)
        if hits:
            return n, hits[0]
    return None


# =================================================
# CONTENIDO DE UN CURSO (MISMAS REGLAS QUE EL ÁRBOL)
# =================================================

@dataclass
class MediaEntry:
    rel_path: str
    name: str             # Como se ve en el árbol.
    raw_name: str         # Nombre del archivo sin extensión.
    section: str          # Sección (capítulo o carpeta) como se ve en el árbol.
    available: bool = True


@dataclass
class SectionEntry:
    rel_path: str
    name: str
    raw_name: str


def _listdir(path: str) -> List[str]:
    try:
        return sorted(os.listdir(path), key=natural_sort_key)
    except OSError:
        return []


def _is_media(name: str, exts) -> bool:
    return os.path.splitext(name)[1].lower() in exts


# Vídeos: archivos sueltos en la raíz y un nivel de capítulos (carpetas).
def _scan_video_course(root: str) -> Tuple[List[MediaEntry], List[SectionEntry]]:
    media, sections = [], []
    exts = VIDEO_EXTS + AUDIO_EXTS
    entries = _listdir(root)
    for f in entries:
        full = os.path.join(root, f)
        if _is_media(f, exts) and os.path.isfile(full):
            base = os.path.splitext(f)[0]
            media.append(MediaEntry(os.path.relpath(full, root), base, base, ""))
    for d in entries:
        full_dir = os.path.join(root, d)
        if not os.path.isdir(full_dir):
            continue
        files = [f for f in _listdir(full_dir) if _is_media(f, exts)]
        if not files:
            continue
        sections.append(SectionEntry(d, d, d))
        for f in files:
            base = os.path.splitext(f)[0]
            media.append(MediaEntry(os.path.relpath(os.path.join(full_dir, f), root), base, base, d))
    return media, sections


# Audios: carpetas anidadas; una carpeta con un único audio del mismo nombre se muestra como ese audio.
def _scan_audio_course(root: str) -> Tuple[List[MediaEntry], List[SectionEntry]]:
    media, sections = [], []
    root_name = os.path.basename(root.rstrip("\\/"))

    def visit(current: str, section_display: str):
        entries = _listdir(current)
        for d in (e for e in entries if os.path.isdir(os.path.join(current, e))):
            full_dir = os.path.join(current, d)
            target = next((f for f in _listdir(full_dir)
                           if os.path.splitext(f)[0] == d and _is_media(f, AUDIO_EXTS)), None)
            if target:
                media.append(MediaEntry(os.path.relpath(os.path.join(full_dir, target), root),
                                        format_date_name(d), d, section_display))
            else:
                display = format_date_name(d)
                count = len(media)
                visit(full_dir, display)
                if len(media) > count:
                    sections.append(SectionEntry(os.path.relpath(full_dir, root), display, d))
        for f in entries:
            if f.lower().endswith(AUDIO_EXTS) and os.path.isfile(os.path.join(current, f)):
                base = os.path.splitext(f)[0]
                media.append(MediaEntry(os.path.relpath(os.path.join(current, f), root),
                                        format_date_name(base), base, section_display))

    visit(root, root_name)
    return media, sections


def scan_course(root: str, is_audio: bool) -> Tuple[List[MediaEntry], List[SectionEntry]]:
    if not os.path.isdir(root):
        return [], []
    return _scan_audio_course(root) if is_audio else _scan_video_course(root)


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def _course_info_path(root: str) -> str:
    for f in _listdir(root):
        if f.lower() == COURSE_INFO_FILE:
            return os.path.join(root, f)
    return ""


# =================================================
# BÚSQUEDA
# =================================================

def _day(iso: str) -> str:
    return (iso or "")[:10]


# ¿Pasa el medio los filtros de estado, apuntes y fecha?
def _passes_filters(query: SearchQuery, done_at: Optional[str], note: Optional[Tuple[str, str]], note_text: str) -> bool:
    if query.status == STATUS_DONE and done_at is None:
        return False
    if query.status == STATUS_PENDING and done_at is not None:
        return False
    has_note = bool(note_text.strip())
    if query.notes == NOTES_WITH and not has_note:
        return False
    if query.notes == NOTES_WITHOUT and has_note:
        return False
    if query.date_mode != DATE_ANY and query.date:
        if query.date_mode in (DATE_DONE_AFTER, DATE_DONE_BEFORE):
            day = _day(done_at) if done_at is not None else ""
        else:
            day = _day(note[1]) if note and has_note else ""
        if not day:
            return False
        if query.date_mode in (DATE_DONE_AFTER, DATE_NOTE_AFTER) and not day > query.date:
            return False
        if query.date_mode in (DATE_DONE_BEFORE, DATE_NOTE_BEFORE) and not day < query.date:
            return False
    return True


# Busca en los cursos indicados. 'search_data(course_path)' devuelve ({rel: fecha_visto}, {rel: (apunte, fecha)})
# (es DataManager.get_search_data). Devuelve (resultados, True si se cortó en MAX_RESULTS).
def search(query: SearchQuery, courses: List[CourseTarget], search_data) -> Tuple[List[SearchResult], bool]:
    results: List[SearchResult] = []
    text = query.text.strip()
    listing = not text and query.operator in (OP_CONTAINS, OP_STARTS)   # Sin texto: lista los medios que pasan los filtros.

    def add(result: SearchResult) -> bool:
        results.append(result)
        return len(results) >= MAX_RESULTS

    for course in courses:
        completed, notes = search_data(course.path)
        media, sections = scan_course(course.path, course.is_audio)
        available = os.path.isdir(course.path)

        # Medios con apuntes o vistos que ya no se encuentran (curso movido o archivo borrado): también se buscan.
        known = {m.rel_path for m in media}
        for rel in sorted(set(notes) | set(completed), key=natural_sort_key):
            if rel not in known:
                name = os.path.splitext(os.path.basename(rel))[0]
                parent = os.path.basename(os.path.dirname(rel))
                media.append(MediaEntry(rel, name, name, parent, available=False))
        if course.only_media:
            media = [m for m in media if os.path.normcase(m.rel_path) == os.path.normcase(course.only_media)]
            sections = []

        def base(kind: str, **kw) -> SearchResult:
            return SearchResult(kind=kind, course_path=course.path, course_name=course.name, is_audio=course.is_audio, **kw)

        # 1. Secciones e información del curso (solo sin filtros de vídeos/audios).
        if not listing and not query.has_media_filters():
            if FIELD_SECTION in query.fields:
                for s in sections:
                    hit = _match_names([s.name, s.raw_name], text, query.operator)
                    if hit:
                        shown, (start, length) = hit
                        snippet, mstart = make_snippet(shown, start, length)
                        if add(base(KIND_SECTION, rel_path=s.rel_path, section=s.name, snippet=snippet,
                                    match_start=mstart, match_length=length)):
                            return results, True
            if FIELD_DESCRIPTION in query.fields and not course.only_media and available:
                info_path = _course_info_path(course.path)
                info = _read_text(info_path) if info_path else ""
                if info.strip():
                    for start, length in find_matches(info, text, query.operator):
                        snippet, mstart = make_snippet(info, start, length)
                        if add(base(KIND_COURSE_INFO, snippet=snippet, match_start=mstart, match_length=length)):
                            return results, True

        # 2. Vídeos/audios.
        for m in media:
            done_at = completed.get(m.rel_path)
            note = notes.get(m.rel_path)
            note_text, marks = note_text_and_marks(note[0]) if note else ("", [])
            if not _passes_filters(query, done_at, note, note_text):
                continue
            common = dict(rel_path=m.rel_path, section=m.section, name=m.name,
                          done=done_at is not None, available=m.available)

            if listing:
                if add(base(KIND_MEDIA, **common)):
                    return results, True
                continue

            # Nombre (como se ve en el árbol o el del archivo, si es distinto).
            if FIELD_NAME in query.fields:
                hit = _match_names([m.name, m.raw_name], text, query.operator)
                if hit:
                    shown, (start, length) = hit
                    snippet, mstart = make_snippet(shown, start, length)
                    if add(base(KIND_NAME, snippet=snippet, match_start=mstart, match_length=length, **common)):
                        return results, True

            # Apuntes (con la marca de tiempo anterior a cada coincidencia).
            if FIELD_NOTES in query.fields and note_text.strip():
                for start, length in find_matches(note_text, text, query.operator):
                    snippet, mstart = make_snippet(note_text, start, length)
                    time_ms = _time_before(marks, start) if length else None
                    if add(base(KIND_NOTES, snippet=snippet, match_start=mstart, match_length=length,
                                time_ms=time_ms, **common)):
                        return results, True

            # Descripción del vídeo/audio (el .txt con su mismo nombre).
            if FIELD_DESCRIPTION in query.fields and m.available:
                desc = _read_text(os.path.splitext(os.path.join(course.path, m.rel_path))[0] + ".txt")
                if desc.strip():
                    for start, length in find_matches(desc, text, query.operator):
                        snippet, mstart = make_snippet(desc, start, length)
                        if add(base(KIND_DESCRIPTION, snippet=snippet, match_start=mstart, match_length=length, **common)):
                            return results, True
    return results, False
