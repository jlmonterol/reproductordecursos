"""
Función: Operaciones de archivos del sistema.

Se encarga de copiar carpetas (para los ejercicios), crear copias
de seguridad (backups) y lanzar el editor de código (IDE, etc.).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import shutil
import datetime
import subprocess
import sys
import logging

from app.logic import app_catalog
from app.utils.vlc_setup import external_app_environment, external_launch

log = logging.getLogger(__name__)

# =================================================
# CLASE FILEMANAGER (GESTOR DE ARCHIVOS)
# =================================================

# Clase estática (sin estado) que agrupa utilidades para manipular archivos y carpetas.
# Se encarga de copiar ejercicios, crear backups seguros y abrir el IDE.

class FileManager:
    
    # =================================================
    # CALCULAR RUTA DESTINO (GET_WORK_TARGET_PATH)
    # =================================================
    
    # Genera la ruta completa donde se deben copiar los ejercicios, basada en la configuración del usuario y el capítulo actual.
    # Calcula la ruta de destino: WorkDir / NombreCurso / NombreCapítulo
    
    @staticmethod
    def get_work_target_path(work_dir_root: str, course_path: str, chapter_dir_path: str) -> str:
        if not work_dir_root or not os.path.exists(work_dir_root):
            return None

        course_name = os.path.basename(course_path)
        chapter_name = os.path.basename(chapter_dir_path)
        return os.path.join(work_dir_root, course_name, chapter_name)

    # =================================================
    # VERIFICAR SI DESTINO EXISTE (TARGET_EXISTS...)
    # =================================================
    
    # Comprueba si una carpeta ya existe y si tiene archivos dentro, para evitar sobrescribir trabajo del usuario accidentalmente.

    @staticmethod
    def target_exists_and_not_empty(target_path: str) -> bool:
        return os.path.exists(target_path) and len(os.listdir(target_path)) > 0

    # =================================================
    # CREAR RESPALDO (CREATE_BACKUP)
    # =================================================
    
    # Renombra una carpeta existente agregándole una fecha y hora (timestamp) para guardarla como copia de seguridad antes de una nueva copia.

    @staticmethod
    def create_backup(target_path: str) -> str:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{os.path.basename(target_path)}_BACKUP_{timestamp}"
        backup_path = os.path.join(os.path.dirname(target_path), backup_name)
        os.rename(target_path, backup_path)
        return backup_name

    # =================================================
    # COPIAR CONTENIDO (COPY_DIRECTORY_CONTENT)
    # =================================================
    
    # Realiza la copia física de archivos y subcarpetas desde el curso original hacia la carpeta de trabajo del usuario.

    @staticmethod
    def copy_directory_content(source: str, destination: str):
        # Aseguramos que el destino exista (os.rename pudo haberlo movido antes)
        os.makedirs(destination, exist_ok=True)
        
        for item in os.listdir(source):
            s = os.path.join(source, item)
            d = os.path.join(destination, item)
            if os.path.isdir(s):
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
                
    # =================================================
    # ABRIR EN IDE (OPEN_IN_IDE)
    # =================================================
    
    # Intenta abrir una carpeta con la aplicación configurada (editor de código, Blender, Photoshop...).
    # Orden de búsqueda: 1) las rutas indicadas (aplicación del curso, IDE de Opciones), 2) comando 'code' (VS Code) del PATH.
    # Solo se intenta lanzar un ejecutable que realmente exista; así, si no se encuentra ninguno, se devuelve False y la ventana principal puede avisar al usuario.
    # No se usa shell=True: con él, Windows "lanzaba" siempre la consola aunque el programa no existiera, y el aviso de error nunca aparecía.

    @staticmethod
    def resolve_executable(cmd: str) -> str:
        """Devuelve la ruta real del ejecutable o "" si no existe."""
        if not cmd:
            return ""
        if os.path.isfile(cmd):
            return cmd
        return shutil.which(cmd) or ""

    @staticmethod
    def open_in_ide(path: str, *preferred: str) -> bool:
        candidates = [c for c in (*preferred, "code") if c]

        for cmd in candidates:
            argv = FileManager.build_open_command(cmd, path)
            if not argv:
                continue

            try:
                kwargs = {}
                if sys.platform == "win32":
                    # Evita que aparezca una ventana de consola al lanzar 'code.cmd'.
                    kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
                # Con el entorno de la sesión del usuario, sin las variables propias del Reproductor.
                with external_launch():
                    subprocess.Popen(argv, env=external_app_environment(), **kwargs)
                return True
            except OSError as e:
                log.error("Error intentando abrir la aplicación '%s': %s", cmd, e)

        return False

    # Abre un archivo con la aplicación que el equipo tiene asignada a su tipo. En Linux se usa xdg-open con el
    # entorno de la sesión (ver vlc_setup.external_app_environment). Devuelve False si este sistema no lo
    # resuelve aquí: la interfaz usa entonces QDesktopServices (Windows: la asociación de archivos del sistema).
    @staticmethod
    def open_with_system(path: str) -> bool:
        if not sys.platform.startswith("linux"):
            return False
        opener = shutil.which("xdg-open")
        if not opener:
            return False
        try:
            subprocess.Popen([opener, path], env=external_app_environment(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError as e:
            log.error("No se pudo abrir '%s' con xdg-open: %s", path, e)
            return False

    # Orden para abrir 'path' con 'cmd' ([] si la aplicación no existe).
    # 'cmd' puede ser una ruta o nombre de ejecutable, o una aplicación elegida de la lista: en Linux "desktop:<id>",
    # que se abre con la línea Exec de su .desktop (así funcionan también las de Flatpak y Snap), y en Windows "lnk:<ruta>",
    # que se abre con el destino y los argumentos del acceso directo del menú Inicio.
    @staticmethod
    def build_open_command(cmd: str, path: str) -> list:
        if app_catalog.is_catalog_reference(cmd):
            app = app_catalog.find_app(cmd)
            return app_catalog.build_command(app, path) if app else []
        executable = FileManager.resolve_executable(cmd)
        return [executable, path] if executable else []