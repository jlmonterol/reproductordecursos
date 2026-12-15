"""
Función: Catálogo de aplicaciones instaladas.

Elige la fuente según el sistema: en Windows, los accesos directos del menú Inicio
(app/logic/start_menu.py); en Linux, los archivos ".desktop", que se leen en este módulo.

En Linux, cada aplicación que aparece en el menú del escritorio tiene un archivo ".desktop"
(especificación "Desktop Entry" de freedesktop.org) con su nombre, su icono y la orden para
abrirla. Este módulo los lee para que el usuario elija la aplicación de prácticas de una lista
(con nombre e icono) en lugar de buscar el ejecutable a mano.

La elección se guarda como "desktop:<id>" (por ejemplo "desktop:org.gimp.GIMP.desktop") y, al
abrir, se usa la línea Exec= del archivo. Así funcionan también las aplicaciones de Flatpak y Snap,
que no tienen un ejecutable propio que se pueda seleccionar.

No depende de Qt, para poder probarlo sin interfaz.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import sys
import shlex
import gettext
import shutil
import logging
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Union

from app.logic import start_menu
from app.logic.course_layout import name_key
from app.logic.start_menu import WindowsApp

log = logging.getLogger(__name__)

# Prefijo con el que se guarda una aplicación del catálogo en la configuración.
DESKTOP_PREFIX = "desktop:"

# Carpetas extra por si XDG_DATA_DIRS no las incluye (Flatpak y Snap las añaden al iniciar sesión).
_EXTRA_DATA_DIRS = ("/var/lib/flatpak/exports/share", "/var/lib/snapd/desktop")

# Tamaños en los que se busca el icono, del más adecuado para una lista al menos adecuado.
_ICON_SIZES = ("48x48", "64x64", "scalable", "128x128", "32x32", "256x256", "24x24", "16x16", "512x512")


# =================================================
# CLASE DESKTOPAPP
# =================================================

@dataclass
class DesktopApp:
    desktop_id: str                 # Identificador según la especificación ("org.gimp.GIMP.desktop").
    name: str                       # Nombre en el idioma del usuario ("Editor de imágenes GIMP").
    exec_line: str                  # Orden para abrirla, con códigos de campo (%f, %U...).
    file_path: str                  # Ruta del archivo .desktop.
    icon: str = ""                  # Nombre de icono del tema o ruta absoluta.
    comment: str = ""               # Descripción corta.
    mime_types: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)      # Categorías del menú ("Development", "IDE"...).

    @property
    def reference(self) -> str:
        return DESKTOP_PREFIX + self.desktop_id

    # Texto adicional por el que se puede buscar.
    @property
    def search_id(self) -> str:
        return self.desktop_id


# Aplicación del catálogo de cualquiera de los dos sistemas.
CatalogApp = Union[DesktopApp, WindowsApp]


# =================================================
# SISTEMA Y REFERENCIAS
# =================================================

# En una función para que las pruebas puedan simular el otro sistema.
def _platform() -> str:
    return sys.platform


def is_windows() -> bool:
    return _platform() == "win32"


def is_linux() -> bool:
    return _platform().startswith("linux")


def is_supported() -> bool:
    """Indica si en este sistema se puede elegir la aplicación de una lista."""
    return is_windows() or is_linux()


def is_desktop_reference(value: str) -> bool:
    return bool(value) and value.startswith(DESKTOP_PREFIX)


def is_catalog_reference(value: str) -> bool:
    """Aplicación elegida de la lista, en este sistema o en el otro (los datos se trasladan entre equipos)."""
    return is_desktop_reference(value) or start_menu.is_shortcut_reference(value)


def reference_name(reference: str) -> str:
    """Nombre legible de una referencia sin consultar el sistema (aplicación desinstalada o de otro equipo)."""
    if start_menu.is_shortcut_reference(reference):
        return start_menu.shortcut_name(reference[len(start_menu.SHORTCUT_PREFIX):])
    name = reference[len(DESKTOP_PREFIX):].removesuffix(".desktop").split(".")[-1]
    return name[:1].upper() + name[1:]


# =================================================
# CARPETAS DONDE BUSCAR
# =================================================

def data_dirs() -> List[str]:
    """Carpetas de datos en orden de prioridad (la del usuario primero), según la especificación XDG."""
    home = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    system = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    dirs = [home] + [d for d in system.split(os.pathsep) if d]
    dirs += [os.path.join(home, "flatpak", "exports", "share"), *_EXTRA_DATA_DIRS]

    unique, seen = [], set()
    for d in dirs:
        norm = os.path.normpath(d)
        if norm not in seen:
            seen.add(norm)
            unique.append(norm)
    return unique


def application_dirs() -> List[str]:
    return [os.path.join(d, "applications") for d in data_dirs()]


# =================================================
# LECTURA DE ARCHIVOS .DESKTOP
# =================================================

def _unescape(value: str) -> str:
    # Secuencias de escape de los valores de tipo texto: \s \n \t \r \\
    out, i = [], 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _locale_candidates(language: str) -> List[str]:
    # Para "es_CO.UTF-8": es_CO, es (LANGUAGE tiene prioridad). Se añade el idioma de la interfaz.
    candidates = []
    envs = (os.environ.get("LANGUAGE", "").split(":")
            + [os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""])
    for env in envs:
        env = env.split(".")[0].split("@")[0]
        if env and env not in ("C", "POSIX"):
            candidates += [env, env.split("_")[0]]
    if language:
        candidates.append(language)
    return [c for i, c in enumerate(candidates) if c and c not in candidates[:i]]


def parse_desktop_file(path: str) -> Dict[str, str]:
    """Devuelve las claves del grupo [Desktop Entry] (las de [Desktop Action ...] se ignoran)."""
    entries: Dict[str, str] = {}
    in_main_group = False
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("["):
                    in_main_group = (line == "[Desktop Entry]")
                    continue
                if in_main_group and "=" in line:
                    key, value = line.split("=", 1)
                    entries.setdefault(key.strip(), value.strip())
    except OSError as e:
        log.debug("No se pudo leer %s: %s", path, e)
    return entries


# Carpetas de traducciones del sistema (Ubuntu/Zorin usan también 'locale-langpack').
_LOCALE_DIRS = ("/usr/share/locale-langpack", "/usr/share/locale")


def _gettext(domain: str, text: str, locales: List[str]) -> str:
    # Ubuntu, Zorin y GNOME no guardan Name[es] en el .desktop: lo traducen con el catálogo
    # indicado en X-Ubuntu-Gettext-Domain / X-GNOME-Gettext-Domain.
    for localedir in _LOCALE_DIRS:
        try:
            translated = gettext.translation(domain, localedir, languages=locales).gettext(text)
        except OSError:
            continue
        if translated:
            return translated
    return text


def _localized(entries: Dict[str, str], key: str, locales: List[str]) -> str:
    for loc in locales:
        value = entries.get(f"{key}[{loc}]")
        if value:
            return _unescape(value)
    value = _unescape(entries.get(key, ""))
    domain = entries.get("X-Ubuntu-Gettext-Domain") or entries.get("X-GNOME-Gettext-Domain")
    if value and domain and locales:
        value = _gettext(domain, value, locales)
    return value


def _is_true(value: str) -> bool:
    return value.strip().lower() == "true"


def _try_exec_ok(try_exec: str) -> bool:
    if not try_exec:
        return True
    return os.path.isfile(try_exec) if os.path.isabs(try_exec) else shutil.which(try_exec) is not None


def load_desktop_app(path: str, desktop_id: str, language: str = "") -> Optional[DesktopApp]:
    """Convierte un archivo .desktop en DesktopApp; None si no es una aplicación que se pueda elegir."""
    e = parse_desktop_file(path)
    if e.get("Type") != "Application" or not e.get("Exec"):
        return None
    # Ocultas a propósito, desinstaladas (TryExec) o de terminal (necesitarían abrir una consola).
    if _is_true(e.get("NoDisplay", "")) or _is_true(e.get("Hidden", "")) or _is_true(e.get("Terminal", "")):
        return None
    if not _try_exec_ok(e.get("TryExec", "")):
        return None

    locales = _locale_candidates(language)
    name = _localized(e, "Name", locales)
    if not name:
        return None
    return DesktopApp(
        desktop_id=desktop_id,
        name=name,
        exec_line=e["Exec"],
        file_path=path,
        icon=e.get("Icon", ""),
        comment=_localized(e, "Comment", locales) or _localized(e, "GenericName", locales),
        mime_types=[m for m in e.get("MimeType", "").split(";") if m],
        categories=[c for c in e.get("Categories", "").split(";") if c],
    )


# =================================================
# CATÁLOGO COMPLETO
# =================================================

def _desktop_files() -> Dict[str, str]:
    """{desktop_id: ruta}. Si el mismo id existe en varias carpetas gana la de mayor prioridad."""
    found: Dict[str, str] = {}
    for base in application_dirs():
        if not os.path.isdir(base):
            continue
        for root, _dirs, files in os.walk(base):
            for name in files:
                if not name.endswith(".desktop"):
                    continue
                full = os.path.join(root, name)
                # Las subcarpetas forman parte del id: applications/kde/foo.desktop -> kde-foo.desktop
                desktop_id = os.path.relpath(full, base).replace(os.sep, "-")
                found.setdefault(desktop_id, full)
    return found


def list_installed_apps(language: str = "") -> List[CatalogApp]:
    """Aplicaciones visibles en el menú del sistema, ordenadas por nombre."""
    if is_windows():
        return start_menu.list_apps()
    return _list_desktop_apps(language) if is_linux() else []


def _list_desktop_apps(language: str) -> List[CatalogApp]:
    apps: List[CatalogApp] = []
    for desktop_id, path in _desktop_files().items():
        app = load_desktop_app(path, desktop_id, language)
        if app:
            apps.append(app)
    apps.sort(key=lambda a: name_key(a.name))  # Sin distinguir tildes: "Cámara" va junto a "Calendario".
    return apps


def find_app(reference: str, language: str = "") -> Optional[CatalogApp]:
    """Busca la aplicación de una referencia (None si ya no está instalada o es del otro sistema)."""
    if is_windows():
        return start_menu.find(reference)
    if not is_linux() or not is_desktop_reference(reference):
        return None
    desktop_id = reference[len(DESKTOP_PREFIX):]
    path = _desktop_files().get(desktop_id)
    return load_desktop_app(path, desktop_id, language) if path else None


# =================================================
# APLICACIONES QUE ABREN UN TIPO DE ARCHIVO
# =================================================

def apps_for_extension(extension: str, apps: List[CatalogApp]) -> List[CatalogApp]:
    """Aplicaciones de 'apps' que abren archivos con esa extensión (".py"), primero las más adecuadas."""
    if is_windows():
        return start_menu.apps_for_extension(extension, apps)
    return _desktop_apps_for_extension(extension, apps) if is_linux() else []


# Líneas útiles de un archivo de la base de datos MIME del sistema (shared-mime-info), en todas las carpetas de datos.
def _mime_lines(name: str) -> List[str]:
    lines: List[str] = []
    for base in data_dirs():
        try:
            with open(os.path.join(base, "mime", name), "r", encoding="utf-8", errors="replace") as f:
                lines += [line.strip() for line in f if line.strip() and not line.startswith("#")]
        except OSError:
            continue
    return lines


# Código que la base de datos MIME no conoce o confunde: .ts figura como vídeo MPEG y .tsx como mapa de Tiled.
_CODE_EXTS = {".ts", ".tsx", ".jsx", ".vue", ".svelte", ".ipynb", ".razor", ".cshtml"}

# Categorías del menú de los programas para escribir código o texto, de más a menos adecuada.
_EDITOR_CATEGORIES = ("IDE", "TextEditor")


def mime_types_for(extension: str) -> Tuple[List[str], bool]:
    """(tipos MIME de la extensión, si es texto que se abre con un editor). Ejemplo, .py: (["text/x-python"], True)."""
    if extension in _CODE_EXTS:
        return [], True
    types: List[str] = []
    for line in _mime_lines("globs2"):                   # "50:text/x-python:*.py"
        parts = line.split(":")
        if len(parts) >= 3 and parts[2] == "*" + extension and parts[1] not in types:
            types.append(parts[1])

    # Un tipo es texto si alguno de los tipos de los que deriva lo es: text/x-java -> text/x-csrc -> text/plain.
    parents: Dict[str, List[str]] = {}
    for line in _mime_lines("subclasses"):               # "text/x-python text/plain"
        child, _, parent = line.partition(" ")
        parents.setdefault(child, []).append(parent)
    pending, seen = list(types), set()
    while pending:
        mime = pending.pop()
        if mime == "text/plain":
            return types, True
        if mime not in seen:
            seen.add(mime)
            pending += parents.get(mime, [])
    return types, False


# Primero las que declaran ese tipo de archivo. Si es código o texto, después los entornos de desarrollo y los editores:
# muchos (VS Code, por ejemplo) no enumeran todos los lenguajes que abren.
def _desktop_apps_for_extension(extension: str, apps: List[CatalogApp]) -> List[CatalogApp]:
    types, is_text = mime_types_for(extension)
    aliases = dict(line.split(" ", 1) for line in _mime_lines("aliases") if " " in line)      # "nombre-antiguo nombre"
    found = [app for app in apps
             if set(types).intersection(app.mime_types + [aliases.get(m, m) for m in app.mime_types])]
    if is_text:
        for category in _EDITOR_CATEGORIES:
            found += [app for app in apps if category in app.categories and app not in found]
    return found


# =================================================
# ORDEN PARA ABRIR (EXEC)
# =================================================

# Códigos de campo que reciben archivos; si la línea no tiene ninguno, la ruta se añade al final.
_FILE_CODES = ("%f", "%F", "%u", "%U")
# Códigos obsoletos: la especificación pide eliminarlos.
_DEPRECATED_CODES = ("%d", "%D", "%n", "%N", "%v", "%m")


def build_command(app: CatalogApp, path: str) -> List[str]:
    """Lista de argumentos para abrir 'path' con la aplicación (en Linux, siguiendo la línea Exec)."""
    if isinstance(app, WindowsApp):
        return start_menu.build_command(app, path)
    try:
        tokens = shlex.split(app.exec_line)
    except ValueError:
        tokens = app.exec_line.split()

    argv: List[str] = []
    used_file = False
    for token in tokens:
        if token in ("%f", "%F", "%u", "%U"):
            argv.append(path)
            used_file = True
        elif token == "%i":
            if app.icon:
                argv += ["--icon", app.icon]
        elif token in _DEPRECATED_CODES:
            continue
        else:
            # Códigos dentro de un argumento ("--file=%f") y "%%" -> "%".
            for code in _FILE_CODES:
                if code in token:
                    token = token.replace(code, path)
                    used_file = True
            token = (token.replace("%c", app.name).replace("%k", app.file_path)
                     .replace("%i", "").replace("%%", "%"))
            for code in _DEPRECATED_CODES:
                token = token.replace(code, "")
            if token:
                argv.append(token)

    if not used_file:
        argv.append(path)
    return argv


# =================================================
# ICONOS
# =================================================

def icon_file(icon: str) -> str:
    """Ruta del archivo del icono (tema 'hicolor' o 'pixmaps'); "" si no se encuentra.
    Un nombre sin ruta suele estar en el tema del escritorio, que Qt no siempre puede leer."""
    if not icon:
        return ""
    if os.path.isabs(icon):
        return icon if os.path.isfile(icon) else ""
    for base in data_dirs():
        for size in _ICON_SIZES:
            folder = os.path.join(base, "icons", "hicolor", size, "apps")
            for ext in (".png", ".svg"):
                candidate = os.path.join(folder, icon + ext)
                if os.path.isfile(candidate):
                    return candidate
        for ext in (".png", ".svg", ".xpm"):
            candidate = os.path.join(base, "pixmaps", icon + ext)
            if os.path.isfile(candidate):
                return candidate
    return ""


# =================================================
# APLICACIÓN DEL EQUIPO PARA UN ARCHIVO (LINUX)
# =================================================

@dataclass
class SystemDefault:
    name: str           # Nombre en el menú ("Okular"); "" si el equipo no tiene ninguna asignada.
    terminal: bool      # True si funciona dentro de una terminal (vim): abierta desde el Reproductor no se vería.
    runs_file: bool = False     # Windows: el archivo se ejecuta en lugar de mostrarse (.bat, .py con Python...).


def system_default_app(path: str, language: str = "") -> Optional[SystemDefault]:
    """Aplicación con la que el equipo abre 'path' (en Linux, la que usa xdg-open). None si no se puede saber
    (por ejemplo, si falta xdg-mime)."""
    if is_windows():
        app = start_menu.default_app_for(os.path.splitext(path)[1].lower())
        return SystemDefault(app.name, app.is_console, app.runs_file) if app else SystemDefault("", False)
    if not is_linux():
        return None
    xdg_mime = shutil.which("xdg-mime")
    if not xdg_mime:
        return None
    extension = os.path.splitext(path)[1].lower()
    types, is_text = mime_types_for(extension) if extension else ([], False)
    if is_text and "text/plain" not in types:
        types = types + ["text/plain"]  # Como xdg-open: un .py sin aplicación propia se abre como texto.

    files = _desktop_files()
    for mime in types:
        try:
            result = subprocess.run([xdg_mime, "query", "default", mime], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError) as e:
            log.debug("xdg-mime no respondió para %s: %s", mime, e)
            return None
        desktop_id = result.stdout.strip().split(";")[0].strip()
        if desktop_id in files:
            entries = parse_desktop_file(files[desktop_id])
            return SystemDefault(name=_localized(entries, "Name", _locale_candidates(language)),
                                 terminal=_is_true(entries.get("Terminal", "")))
    return SystemDefault(name="", terminal=False)
