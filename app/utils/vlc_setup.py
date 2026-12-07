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
from app.utils.paths import resource_path

# Ubicaciones habituales de los plugins de VLC en Linux (Debian/Ubuntu/Mint/Zorin x64 y ARM, Fedora/openSUSE, Arch).
LINUX_PLUGIN_DIRS = (
    "/usr/lib/x86_64-linux-gnu/vlc/plugins",
    "/usr/lib/aarch64-linux-gnu/vlc/plugins",
    "/usr/lib64/vlc/plugins",
    "/usr/lib/vlc/plugins",
)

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
    
    # Lógica para Linux (Zorin/Mint/Ubuntu)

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
                    os.environ["VLC_PLUGIN_PATH"] = candidate
                    break

        return True

    # Lógica para Windows

    vlc_local_path = resource_path("vlc")

    if os.path.exists(vlc_local_path):
        os.environ['PYTHON_VLC_MODULE_PATH'] = vlc_local_path
        current_path = os.environ.get('PATH', '')
        os.environ['PATH'] = f"{vlc_local_path};{current_path}"
        return True
    
    return False