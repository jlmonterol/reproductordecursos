"""
Función: Aplicaciones del menú Inicio de Windows.

Es la parte de Windows del catálogo de aplicaciones (ver app/logic/app_catalog.py). Lee los accesos
directos (.lnk) del menú Inicio para que el usuario elija la aplicación de prácticas de una lista.

La elección se guarda como "lnk:<ruta del acceso directo>" y se resuelve al abrir: así se conserva el
nombre del menú y sigue funcionando aunque la aplicación se actualice y cambie de carpeta.

No depende de Qt ni de paquetes externos: los .lnk se leen con la API de Windows mediante ctypes, solo
en read_shortcut(), display_name(), programs_for() y default_app_for(). El resto (filtros, duplicados, referencias) se prueba en cualquier sistema.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import re
import sys
import ctypes
import logging
import ntpath
import struct
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Tuple

from app.logic.course_layout import name_key

log = logging.getLogger(__name__)

# Prefijo con el que se guarda un acceso directo en la configuración.
SHORTCUT_PREFIX = "lnk:"

# Parte fija de la ruta del menú Inicio, igual para todos los usuarios y equipos.
_MENU_SUBPATH = ("Microsoft", "Windows", "Start Menu", "Programs")
_MENU_MARKER = "\\start menu\\programs\\"

# Carpetas del menú que no contienen aplicaciones para elegir: programas de arranque y administración del equipo.
_SKIPPED_FOLDERS = {"startup", "administrative tools"}

# Instaladores y desinstaladores: por el nombre del acceso, por el ejecutable o por los argumentos.
_UNINSTALL_NAME = re.compile(r"desinstala|uninstall", re.IGNORECASE)
_UNINSTALL_EXE = re.compile(r"^(unins|msiexec\.exe$)|uninstall", re.IGNORECASE)
_INSTALL_ARGS = re.compile(r"(^|\s)(/|--?)(uninstall|install|repair)\b", re.IGNORECASE)

# Accesos que abren un documento o una carpeta con un programa ("notepad.exe licencia.txt", "explorer.exe C:\...").
_DOCUMENT_ARGS = re.compile(r"\.(txt|html?|pdf|chm|rtf|url|msc)\"?$", re.IGNORECASE)


# =================================================
# CLASES SHORTCUT Y WINDOWSAPP
# =================================================

# Contenido de un acceso directo.
@dataclass
class Shortcut:
    target: str = ""                # Ejecutable (o documento, carpeta...) al que apunta; "" si no tiene archivo.
    arguments: str = ""             # Argumentos tal como están escritos en el acceso.
    description: str = ""           # Comentario del acceso.


@dataclass
class WindowsApp:
    name: str                       # Nombre del menú Inicio ("Visual Studio Code").
    lnk_path: str                   # Ruta del acceso directo.
    target: str                     # Ejecutable.
    arguments: str = ""
    comment: str = ""               # Descripción corta.

    @property
    def reference(self) -> str:
        return SHORTCUT_PREFIX + self.lnk_path

    # Texto adicional por el que se puede buscar ("winword" encuentra Word).
    @property
    def search_id(self) -> str:
        return f"{shortcut_name(self.lnk_path)} {ntpath.basename(self.target)}"


def is_shortcut_reference(value: str) -> bool:
    return bool(value) and value.startswith(SHORTCUT_PREFIX)


# Nombre del acceso sin ".lnk". Con ntpath para que también funcione en Linux, donde "\" no separa carpetas.
def shortcut_name(path: str) -> str:
    name = ntpath.basename(path)
    return name[:-4] if name.lower().endswith(".lnk") else name


# =================================================
# LECTURA DE UN ACCESO DIRECTO (API DE WINDOWS)
# =================================================

class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _SHFILEINFOW(ctypes.Structure):
    _fields_ = [("hIcon", ctypes.c_void_p), ("iIcon", ctypes.c_int), ("dwAttributes", ctypes.c_uint32),
                ("szDisplayName", ctypes.c_wchar * 260), ("szTypeName", ctypes.c_wchar * 80)]


# Todos los identificadores COM que se usan terminan igual: {xxxxxxxx-0000-0000-C000-000000000046}.
def _com_guid(first: int) -> _GUID:
    return _GUID(first, 0, 0, (ctypes.c_ubyte * 8)(0xC0, 0, 0, 0, 0, 0, 0, 0x46))


_CLSID_SHELL_LINK = _com_guid(0x00021401)
_IID_SHELL_LINK_W = _com_guid(0x000214F9)
_IID_PERSIST_FILE = _com_guid(0x0000010B)

_TEXT_SIZE = 4096
_SHGFI_DISPLAYNAME = 0x200
_INSTALLED_STATES = (3, 4)          # INSTALLSTATE_LOCAL, INSTALLSTATE_SOURCE


# Prepara COM en el hilo actual y lo libera al terminar.
@contextmanager
def _com_session() -> Iterator["ctypes.WinDLL"]:
    ole32 = ctypes.WinDLL("ole32")
    initialized = ole32.CoInitializeEx(None, 2) >= 0     # 2 = COINIT_APARTMENTTHREADED, el mismo modo que usa Qt.
    try:
        yield ole32
    finally:
        if initialized:
            ole32.CoUninitialize()


def _com_release(*objects) -> None:
    for obj in objects:
        if obj:
            _com_call(obj, 2, ())                        # IUnknown.Release


# Llama al método número 'index' de una interfaz COM (posición en su tabla de funciones virtuales).
def _com_call(obj, index: int, argtypes: tuple, *args) -> int:
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)
    return prototype(vtable[index])(obj, *args)


# Accesos "anunciados" (instaladores MSI): el .lnk no guarda el programa, sino un componente de Windows Installer,
# y su destino aparente es un archivo de icono de C:\Windows\Installer. Aquí se pregunta por el ejecutable real.
# Devuelve None si no es un acceso anunciado y "" si lo es pero el programa no está instalado.
def _msi_target(path: str) -> Optional[str]:
    msi = ctypes.WinDLL("msi")
    product, feature, component = (ctypes.create_unicode_buffer(39) for _ in range(3))
    if msi.MsiGetShortcutTargetW(ctypes.c_wchar_p(path), product, feature, component) != 0:
        return None
    size = ctypes.c_uint32(_TEXT_SIZE)
    buffer = ctypes.create_unicode_buffer(_TEXT_SIZE)
    state = msi.MsiGetComponentPathW(product, component, buffer, ctypes.byref(size))
    return buffer.value if state in _INSTALLED_STATES else ""


# Nombre que muestra Windows en el menú, en su idioma ("Bloc de notas" para Notepad.lnk).
def display_name(path: str) -> str:
    if sys.platform != "win32":
        return shortcut_name(path)
    info = _SHFILEINFOW()
    get_info = ctypes.WinDLL("shell32").SHGetFileInfoW
    get_info.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
    get_info.restype = ctypes.c_size_t
    ok = get_info(path, 0, ctypes.byref(info), ctypes.sizeof(info), _SHGFI_DISPLAYNAME)
    return shortcut_name(info.szDisplayName if ok and info.szDisplayName else path)


def read_shortcut(path: str) -> Optional[Shortcut]:
    """Lee un .lnk sin abrir el programa ni mostrar ventanas; None si no existe o no se puede leer."""
    if sys.platform != "win32" or not os.path.isfile(path):
        return None

    try:
        with _com_session() as ole32:
            return _load_shortcut(ole32, path)
    except OSError as e:
        log.debug("No se pudo leer el acceso directo %s: %s", path, e)
        return None


def _load_shortcut(ole32, path: str) -> Optional[Shortcut]:
    link, persist = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        if ole32.CoCreateInstance(ctypes.byref(_CLSID_SHELL_LINK), None, 1, ctypes.byref(_IID_SHELL_LINK_W),
                                  ctypes.byref(link)) < 0:
            return None
        # IUnknown.QueryInterface (0) -> IPersistFile.Load (5), en modo de solo lectura.
        if _com_call(link, 0, (ctypes.c_void_p, ctypes.c_void_p),
                     ctypes.byref(_IID_PERSIST_FILE), ctypes.byref(persist)) < 0:
            return None
        if _com_call(persist, 5, (ctypes.c_wchar_p, ctypes.c_uint32), path, 0) < 0:
            return None

        text = ctypes.create_unicode_buffer(_TEXT_SIZE)

        # Un método sin datos deja el texto vacío (por ejemplo, GetPath en los accesos a páginas web).
        def read(index, argtypes, *args) -> str:
            text.value = ""
            return text.value if _com_call(link, index, argtypes, text, *args) >= 0 else ""

        simple = (ctypes.c_wchar_p, ctypes.c_int)
        target = read(3, (ctypes.c_wchar_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32), _TEXT_SIZE, None, 0)
        description = read(6, simple, _TEXT_SIZE)
        arguments = read(10, simple, _TEXT_SIZE)

        msi_target = _msi_target(path)
        return Shortcut(
            target=os.path.expandvars(target if msi_target is None else msi_target),
            arguments=arguments.strip(),
            description=description.strip(),
        )
    finally:
        _com_release(persist, link)


# =================================================
# PROGRAMAS QUE ABREN UN TIPO DE ARCHIVO
# =================================================

_ASSOC_FILTER_RECOMMENDED = 1


def programs_for(extension: str) -> List[str]:
    """Ejecutables que Windows recomienda en "Abrir con" para una extensión (".py"), en su orden de preferencia.
    Windows reúne las asociaciones del registro (las del equipo, las del usuario y las aplicaciones registradas)."""
    if sys.platform != "win32":
        return []
    try:
        with _com_session() as ole32:
            return _open_with_programs(ole32, extension)
    except OSError as e:
        log.debug("No se pudieron leer las asociaciones de %s: %s", extension, e)
        return []


def _open_with_programs(ole32, extension: str) -> List[str]:
    programs = []
    handlers = ctypes.c_void_p()
    if ctypes.WinDLL("shell32").SHAssocEnumHandlers(ctypes.c_wchar_p(extension), _ASSOC_FILTER_RECOMMENDED,
                                                    ctypes.byref(handlers)) < 0:
        return []
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    try:
        while True:
            handler, fetched, name = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.c_void_p()
            # IEnumAssocHandlers.Next (3); devuelve un valor distinto de 0 cuando no quedan más.
            if _com_call(handlers, 3, (ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p),
                         1, ctypes.byref(handler), ctypes.byref(fetched)) != 0 or not handler:
                return programs
            try:
                if _com_call(handler, 3, (ctypes.c_void_p,), ctypes.byref(name)) >= 0 and name:    # IAssocHandler.GetName
                    programs.append(ctypes.wstring_at(name.value))
                    ole32.CoTaskMemFree(name)
            finally:
                _com_release(handler)
    finally:
        _com_release(handlers)


# =================================================
# APLICACIÓN PREDETERMINADA DE UN TIPO DE ARCHIVO
# =================================================

_ASSOCSTR_EXECUTABLE = 2
_ASSOCSTR_FRIENDLYAPPNAME = 4

# Selector "¿Cómo quieres abrir este archivo?": es lo que responde Windows si no hay ninguna aplicación asignada.
_CHOOSER_EXE = "openwith.exe"

# Programas sin consola que ejecutan el archivo en lugar de mostrarlo (un .js, un .pyw, un .jar, un .msi...).
_RUNNER_EXES = {"wscript.exe", "mshta.exe", "pythonw.exe", "pyw.exe", "javaw.exe", "msiexec.exe"}


# Aplicación con la que Windows abre un tipo de archivo.
@dataclass
class DefaultApp:
    name: str = ""                  # "Adobe Acrobat", "Bloc de notas"...; "" si no se sabe o no hay ninguna.
    executable: str = ""            # "" en las aplicaciones de la Tienda; "%1" si el archivo es el propio programa.

    @property
    def is_console(self) -> bool:
        return is_console_program(self.executable)

    # Indica si al abrir el archivo se ejecuta (.bat, .py con el intérprete de Python...) en lugar de mostrarse.
    @property
    def runs_file(self) -> bool:
        return (self.executable.startswith("%") or ntpath.basename(self.executable).lower() in _RUNNER_EXES
                or self.is_console)


def _association(extension: str, what: int) -> str:
    size = ctypes.c_uint32(_TEXT_SIZE)
    buffer = ctypes.create_unicode_buffer(_TEXT_SIZE)
    result = ctypes.WinDLL("shlwapi").AssocQueryStringW(0, what, ctypes.c_wchar_p(extension), None, buffer,
                                                        ctypes.byref(size))
    return buffer.value if result == 0 else ""


def default_app_for(extension: str) -> Optional[DefaultApp]:
    """Aplicación que Windows usa para una extensión (".pdf"); None si no tiene ninguna asignada."""
    if sys.platform != "win32" or not extension:
        return None
    executable = _association(extension, _ASSOCSTR_EXECUTABLE)
    name = _association(extension, _ASSOCSTR_FRIENDLYAPPNAME)
    if ntpath.basename(executable).lower() == _CHOOSER_EXE or not (executable or name):
        return None
    if not name and not executable.startswith("%"):
        name = ntpath.splitext(ntpath.basename(executable))[0]
    return DefaultApp(name, executable)


def apps_for_extension(extension: str, apps: List[WindowsApp]) -> List[WindowsApp]:
    """Aplicaciones de la lista que abren ese tipo de archivo, en el orden de preferencia de Windows."""
    by_target: Dict[str, WindowsApp] = {}
    for app in apps:
        by_target.setdefault(ntpath.normpath(app.target).lower(), app)
    found = [by_target.get(ntpath.normpath(program).lower()) for program in programs_for(extension)]
    return [app for app in found if app]


# =================================================
# FILTROS
# =================================================

# Indica si un .exe es de consola (cmd, PowerShell, Python...), según la cabecera del propio archivo.
def is_console_program(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            if f.read(2) != b"MZ":
                return False
            f.seek(0x3C)
            f.seek(struct.unpack("<I", f.read(4))[0])
            if f.read(4) != b"PE\0\0":
                return False
            f.seek(20 + 68, os.SEEK_CUR)                 # Cabecera COFF + posición del campo Subsystem.
            return struct.unpack("<H", f.read(2))[0] == 3
    except (OSError, struct.error):
        return False


# Solo programas con ventana que existan: fuera documentos, webs, carpetas, accesos rotos e instaladores.
def is_application(name: str, shortcut: Shortcut) -> bool:
    exe = ntpath.basename(shortcut.target)
    if not exe.lower().endswith(".exe"):
        return False
    if _UNINSTALL_NAME.search(name) or _UNINSTALL_EXE.search(exe) or _INSTALL_ARGS.search(shortcut.arguments):
        return False
    if exe.lower() == "explorer.exe" or _DOCUMENT_ARGS.search(shortcut.arguments):
        return False
    return os.path.isfile(shortcut.target) and not is_console_program(shortcut.target)


# Varios accesos al mismo programa: se queda el que lo abre sin argumentos ("GoldWave" y no "Configuración de GoldWave").
# Si todos llevan argumentos son funciones distintas (aplicaciones web de Chrome, MobaDiff...) y solo se quitan los repetidos.
def remove_duplicates(apps: List[WindowsApp]) -> List[WindowsApp]:
    plain = {a.target.lower() for a in apps if not a.arguments}
    unique, seen = [], set()
    for app in apps:
        target = app.target.lower()
        if app.arguments and target in plain:
            continue
        key = (target, app.arguments)
        if key not in seen:
            seen.add(key)
            unique.append(app)
    return unique


# =================================================
# CATÁLOGO
# =================================================

def menu_dirs() -> List[str]:
    """Carpetas del menú Inicio: primero la del usuario, después la de todos los usuarios."""
    bases = (os.environ.get("APPDATA"), os.environ.get("ProgramData"))
    return [os.path.join(base, *_MENU_SUBPATH) for base in bases if base]


def _shortcut_files(base: str) -> List[str]:
    found = []
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIPPED_FOLDERS)
        found += [os.path.join(root, f) for f in sorted(files, key=shortcut_name) if f.lower().endswith(".lnk")]
    return found


def _to_app(path: str, shortcut: Shortcut) -> WindowsApp:
    # Las descripciones "@archivo.dll,-123" son referencias internas de Windows, no texto para mostrar.
    comment = "" if shortcut.description.startswith("@") else " ".join(shortcut.description.split())
    return WindowsApp(name=display_name(path), lnk_path=path, target=shortcut.target,
                      arguments=shortcut.arguments, comment=comment)


def list_apps() -> List[WindowsApp]:
    """Aplicaciones del menú Inicio, ordenadas por nombre."""
    apps: List[WindowsApp] = []
    user_names: Dict[str, bool] = {}
    for base in menu_dirs():
        names = {}
        for path in _shortcut_files(base):
            shortcut = read_shortcut(path)
            if shortcut is None or not is_application(shortcut_name(path), shortcut):
                continue
            app = _to_app(path, shortcut)
            key = name_key(app.name)
            if key not in user_names:                    # El acceso del usuario tiene prioridad sobre el común.
                names[key] = True
                apps.append(app)
        user_names.update(names)
    return sorted(remove_duplicates(apps), key=lambda a: name_key(a.name))


# Rutas donde puede estar el acceso: la guardada y, si ya no existe, el mismo acceso en el menú de este equipo
# (los datos pueden venir de otro equipo con otro nombre de usuario, o la aplicación haberse reinstalado para todos).
def _candidate_paths(path: str) -> Tuple[str, ...]:
    position = path.lower().find(_MENU_MARKER)
    if position < 0:
        return (path,)
    relative = path[position + len(_MENU_MARKER):]
    return (path, *(os.path.join(base, relative) for base in menu_dirs()))


def find(reference: str) -> Optional[WindowsApp]:
    """Aplicación de una referencia "lnk:<ruta>" (None si el acceso o el programa ya no existen)."""
    if not is_shortcut_reference(reference):
        return None
    for path in _candidate_paths(reference[len(SHORTCUT_PREFIX):]):
        shortcut = read_shortcut(path)
        if shortcut and shortcut.target.lower().endswith(".exe") and os.path.isfile(shortcut.target):
            return _to_app(path, shortcut)
    return None


# =================================================
# ORDEN PARA ABRIR
# =================================================

# Separa los argumentos del acceso. La barra "\" es literal (son rutas) y las comillas agrupan.
def split_arguments(text: str) -> List[str]:
    tokens = re.findall(r'(?:[^\s"]|"[^"]*"?)+', text)
    return [os.path.expandvars(t.replace('"', "")) for t in tokens]


def build_command(app: WindowsApp, path: str) -> List[str]:
    """Lista de argumentos para abrir 'path' con la aplicación: destino, argumentos del acceso y la ruta."""
    return [app.target, *split_arguments(app.arguments), path]
