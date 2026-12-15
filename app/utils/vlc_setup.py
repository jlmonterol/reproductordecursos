"""
Función: Configurador de entorno VLC.

Le dice al sistema operativo dónde están las DLLs de VLC incluidas
en el proyecto para que no sea necesario tener VLC instalado en la
computadora del usuario.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import sys
from contextlib import contextmanager
from app.utils.paths import resource_path

# Ubicaciones habituales de los plugins de VLC en Linux (Debian/Ubuntu/Mint/Zorin x64 y ARM, Fedora/openSUSE, Arch).
LINUX_PLUGIN_DIRS = (
    "/usr/lib/x86_64-linux-gnu/vlc/plugins",
    "/usr/lib/aarch64-linux-gnu/vlc/plugins",
    "/usr/lib64/vlc/plugins",
    "/usr/lib/vlc/plugins",
)

# Variables y carpetas que el propio programa añade a su entorno. No deben llegar a las aplicaciones
# que abre (ver external_app_environment).
_ADDED_VARS = set()
_ADDED_DIRS = []


def _set_env(name: str, value: str) -> None:
    if name not in os.environ:
        _ADDED_VARS.add(name)
    os.environ[name] = value

# =================================================
# FUNCIÓN SETUP_VLC_ENVIRONMENT (CONFIGURACIÓN VLC)
# =================================================

# Configura las variables de entorno del sistema operativo (PATH) para obligar a Python a usar los archivos binarios (DLLs) de VLC que están incluidos dentro de la carpeta del proyecto, en lugar de buscar una instalación global.
# Debe ejecutarse ANTES de importar el módulo 'vlc'.

def setup_vlc_environment() -> bool:
    """
    Returns:
        bool: True si se configuró correctamente, False en caso contrario.
    """
    
    # Lógica para Linux (Zorin/Mint/Ubuntu, CachyOS/Arch, Fedora, openSUSE)

    if sys.platform.startswith("linux"):
        if "LD_LIBRARY_PATH_ORIG" in os.environ:
            os.environ["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)
        
        # La ruta de los plugins cambia según la distribución y la arquitectura: se usa la primera que exista.
        # Si ninguna existe no se toca la variable y libVLC usa su ruta por defecto.
        if "VLC_PLUGIN_PATH" not in os.environ:
            for candidate in LINUX_PLUGIN_DIRS:
                if os.path.isdir(candidate):
                    _set_env("VLC_PLUGIN_PATH", candidate)
                    break

        _force_x11_on_wayland()
        _warn_missing_linux_libs()
        return True

    # Lógica para Windows

    vlc_local_path = resource_path("vlc")

    if os.path.exists(vlc_local_path):
        _set_env('PYTHON_VLC_MODULE_PATH', vlc_local_path)
        current_path = os.environ.get('PATH', '')
        os.environ['PATH'] = f"{vlc_local_path}{os.pathsep}{current_path}"
        _ADDED_DIRS.append(vlc_local_path)
        return True

    return False

# =================================================
# AUXILIARES PARA LINUX
# =================================================

# Zorin 18 (y Ubuntu 24.04+, Fedora, etc.) usan Wayland por defecto. En Wayland, el winId() de un widget
# NO es una ventana X11, por lo que VLC no puede "pintar" dentro del reproductor (set_xwindow falla:
# pantalla negra, ventana aparte o cierre inesperado). La solución estándar es que Qt use X11 a través
# de XWayland ("xcb"), que viene instalado en todas estas distribuciones.
# Debe ejecutarse ANTES de crear la QApplication. Si el usuario ya fijó QT_QPA_PLATFORM, se respeta.

def _force_x11_on_wayland():
    if "QT_QPA_PLATFORM" in os.environ:
        return
    is_wayland = (os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
                  or "WAYLAND_DISPLAY" in os.environ)
    if is_wayland and os.environ.get("DISPLAY"):
        _set_env("QT_QPA_PLATFORM", "xcb")

# =================================================
# ÓRDENES DE INSTALACIÓN SEGÚN LA DISTRIBUCIÓN
# =================================================

# Cada familia de distribuciones usa otro gestor de paquetes y otros nombres de paquete.
# En Arch/CachyOS/Manjaro el paquete 'vlc' ya no trae todos los plugins (decodificador FFmpeg,
# salida de vídeo X11...): sin 'vlc-plugins-all' el vídeo se queda en negro o no se oye.
_INSTALLERS = {
    "apt":    ("sudo apt install",          {"vlc": "vlc", "xcb-cursor": "libxcb-cursor0"}),
    "pacman": ("sudo pacman -S --needed",   {"vlc": "vlc vlc-plugins-all", "xcb-cursor": "xcb-util-cursor"}),
    "dnf":    ("sudo dnf install",          {"vlc": "vlc", "xcb-cursor": "xcb-util-cursor"}),
    "zypper": ("sudo zypper install",       {"vlc": "vlc vlc-codecs", "xcb-cursor": "libxcb-cursor0"}),
}

_FAMILY_BY_ID = {
    "debian": "apt", "ubuntu": "apt",
    "arch": "pacman", "cachyos": "pacman", "manjaro": "pacman", "endeavouros": "pacman",
    "fedora": "dnf", "rhel": "dnf", "centos": "dnf",
    "opensuse": "zypper", "suse": "zypper",
}

def _package_manager() -> str:
    ids = []
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for line in f:
                key, _, value = line.strip().partition("=")
                if key in ("ID", "ID_LIKE"):
                    ids += value.strip('"').lower().split()
    except OSError:
        pass
    for distro_id in ids:
        for prefix, manager in _FAMILY_BY_ID.items():
            if distro_id.startswith(prefix):
                return manager
    import shutil
    for manager in _INSTALLERS:
        if shutil.which(manager):
            return manager
    return "apt"

# Devuelve la orden para instalar los paquetes pedidos ("vlc", "xcb-cursor") en esta distribución.
def install_hint(*packages: str) -> str:
    if not sys.platform.startswith("linux"):
        return "Instala VLC (64 bits) desde https://www.videolan.org/vlc/"
    command, names = _INSTALLERS[_package_manager()]
    return command + " " + " ".join(names[p] for p in packages)

# Comprueba las bibliotecas del sistema sin las que la aplicación no arranca en Linux y muestra en la
# consola cómo instalarlas (Qt no puede abrir ni siquiera un cuadro de diálogo si falta 'xcb-cursor').
# También avisa si VLC está instalado pero le faltan los plugins para decodificar o mostrar el vídeo.

def _warn_missing_linux_libs():
    import ctypes.util
    missing = []
    if not ctypes.util.find_library("vlc"):
        missing.append("vlc")
    else:
        plugin_dir = os.environ.get("VLC_PLUGIN_PATH", "")
        needed = (os.path.join("codec", "libavcodec_plugin.so"),
                  os.path.join("video_output", "libxcb_window_plugin.so"))
        if plugin_dir and any(not os.path.exists(os.path.join(plugin_dir, n)) for n in needed):
            missing.append("vlc")
    if not ctypes.util.find_library("xcb-cursor"):
        missing.append("xcb-cursor")
    if missing:
        sys.stderr.write(
            "\n[Reproductor de Cursos] Faltan bibliotecas o plugins del sistema (" + ", ".join(missing) + ").\n"
            "Instálalos con:\n    " + install_hint(*missing) + "\n\n"
        )


# =================================================
# ENTORNO PARA LAS APLICACIONES QUE SE ABREN
# =================================================

# Entorno con el que se abren las aplicaciones de prácticas (VS Code, GIMP, Blender...): el de la sesión
# del usuario, sin lo que añadió el Reproductor. Por ejemplo, el ejecutable de PyInstaller define
# QT_PLUGIN_PATH con sus plugins de Qt (en una carpeta temporal que se borra al cerrarlo): una aplicación
# hecha en Qt los cargaría y podría fallar. Y QT_QPA_PLATFORM=xcb, que necesita VLC, obligaría a usar X11.

def _inside(path: str, folder: str) -> bool:
    path, folder = os.path.normcase(os.path.normpath(path)), os.path.normcase(os.path.normpath(folder))
    return path == folder or path.startswith(folder + os.sep)


def external_app_environment() -> dict:
    env = dict(os.environ)
    for name in _ADDED_VARS:
        env.pop(name, None)
    # Variables internas de PyInstaller: el propio Reproductor, abierto desde la terminal de VS Code, se creería
    # un proceso hijo de este y no arrancaría (comprobado en Linux: "_PYI_APPLICATION_HOME_DIR ... is not defined").
    for name in [n for n in env if n.startswith("_PYI_")]:
        env.pop(name)

    bundle = getattr(sys, "_MEIPASS", None)  # Carpeta temporal del ejecutable (None con python main.py).
    added_dirs = _ADDED_DIRS + ([bundle] if bundle else [])
    if not added_dirs:
        return env
    for name, value in list(env.items()):
        if name.endswith("_ORIG") or not any(os.path.normcase(d) in os.path.normcase(value) for d in added_dirs):
            continue
        # Listas de rutas (PATH, QT_PLUGIN_PATH...): se quitan solo las carpetas del Reproductor.
        kept = [p for p in value.split(os.pathsep) if p and not any(_inside(p, d) for d in added_dirs)]
        if kept:
            env[name] = os.pathsep.join(kept)
        elif env.get(name + "_ORIG"):   # PyInstaller guarda así el valor que había antes de cambiarlo.
            env[name] = env[name + "_ORIG"]
        else:
            env.pop(name)
    return env


# En Windows hay dos cosas que una aplicación hereda aunque se le pase un entorno limpio:
# - La carpeta de búsqueda de DLL: el ejecutable de PyInstaller la fija en su carpeta temporal, y la aplicación
#   abierta podría cargar de ahí las DLL del Reproductor (Qt, Visual C++) en lugar de las suyas.
# - El entorno, si la abre Windows por la asociación de archivos (QDesktopServices), que no admite indicar otro.
# Mientras dura el 'with' se retiran las dos. En Linux no hace nada: allí basta con external_app_environment().
@contextmanager
def external_launch():
    if sys.platform != "win32":
        yield
        return

    import ctypes
    kernel32 = ctypes.WinDLL("kernel32")
    buffer = ctypes.create_unicode_buffer(32768)
    kernel32.GetDllDirectoryW(len(buffer), buffer)
    dll_directory = buffer.value

    original = dict(os.environ)
    clean = external_app_environment()
    changed = [name for name in original if clean.get(name) != original[name]]
    try:
        if dll_directory:
            kernel32.SetDllDirectoryW(None)
        for name in changed:
            if name in clean:
                os.environ[name] = clean[name]
            else:
                del os.environ[name]
        yield
    finally:
        for name in changed:
            os.environ[name] = original[name]
        if dll_directory:
            kernel32.SetDllDirectoryW(ctypes.c_wchar_p(dll_directory))
