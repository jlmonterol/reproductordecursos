"""
Función: El "cerebro" de la memoria. Gestiona el guardado y carga de datos.

Crea y lee un archivo JSON (user_data.data) en la carpeta del usuario.
Guarda qué videos has visto, tus apuntes, la configuración del tema
(oscuro/claro), historiales de exámenes y rutas preferidas.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import json
import logging
import datetime

from typing import Dict, List, Any, Optional
from app.config import DATA_FILE_NAME, DEFAULT_THEME
from app.utils.paths import get_app_data_dir

log = logging.getLogger(__name__)


# =================================================
# CLASE DATAMANAGER (GESTIÓN DE DATOS)
# =================================================

# Se encarga de manejar la persistencia de datos (progreso, notas, configuración) guardando y leyendo la información en un archivo JSON local (user_data.data).

class DataManager:
# Busca el archivo de datos en la carpeta AppData del usuario. Si no existe, crea uno nuevo.

    # =================================================
    # CONSTRUCTOR DE LA CLASE
    # =================================================
    
    # Inicializa las rutas donde se guardará el archivo de datos (AppData) y carga los datos existentes al instanciar la clase.
    
    def __init__(self):
        # %UserProfile%\AppData\Local\JLMLSoft\user_data.data
        self.app_data_dir = get_app_data_dir()
        self.data_file_path = os.path.join(self.app_data_dir, DATA_FILE_NAME)
        
        self.data: Dict[str, Any] = {}
        # Ruta de la copia del archivo dañado (si se detectó corrupción al cargar). La UI la usa para avisar al usuario.
        self.recovered_backup_path: Optional[str] = None
        self._load_data()
    
    # =================================================
    # FUNCIÓN CARGAR DATOS (_LOAD_DATA)
    # =================================================
    
    # Lee el archivo JSON del disco. Si no existe o está corrupto, inicializa una estructura de diccionario vacía con valores por defecto.

    def _load_data(self) -> None:
        """Carga los datos del archivo JSON o inicializa la estructura base."""
        if not os.path.exists(self.app_data_dir):
            try:
                os.makedirs(self.app_data_dir)
            except OSError:
                pass 

        if os.path.exists(self.data_file_path):
            try:
                with open(self.data_file_path, 'r', encoding='utf-8') as f:
                    self.data = json.load(f)
                if not isinstance(self.data, dict):
                    raise ValueError("La raíz del archivo de datos no es un objeto JSON.")
            except (json.JSONDecodeError, ValueError, UnicodeDecodeError, OSError) as e:
                # El archivo está dañado: se aparta una copia antes de que el próximo guardado lo sobrescriba, para que el usuario pueda recuperar su progreso.
                self.recovered_backup_path = self._backup_corrupted_file()
                log.warning("Archivo de datos dañado (%s). Copia guardada en: %s", e, self.recovered_backup_path)
                self.data = {}
        else:
            self.data = {}

    # Asegurar estructura base
        if "config" not in self.data:
            self.data["config"] = {"theme": DEFAULT_THEME, "ide_path": ""}
        if "courses" not in self.data:
            self.data["courses"] = {}

    # =================================================
    # FUNCIÓN GUARDAR DATOS (SAVE_DATA)
    # =================================================
    
    # Escribe el estado actual del diccionario 'self.data' en el archivo físico JSON.
    # Se debe llamar cada vez que se modifica algún dato importante.

    # La escritura es atómica: primero se escribe un archivo temporal y luego se reemplaza el original con os.replace. Si la app se cierra a mitad del guardado, el archivo anterior queda intacto.

    def save_data(self) -> None:
        """Escribe el estado actual en el disco de forma atómica."""
        tmp_path = self.data_file_path + ".tmp"
        try:
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=4)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.data_file_path)
        except OSError as e:
            log.error("Error crítico guardando datos: %s", e)

    # =================================================
    # COPIA DE ARCHIVO DAÑADO (_BACKUP_CORRUPTED_FILE)
    # =================================================

    # Renombra el archivo de datos ilegible a 'user_data.corrupto_AAAAMMDD_HHMMSS.data' y devuelve la nueva ruta (o None si no se pudo).

    def _backup_corrupted_file(self) -> Optional[str]:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base, ext = os.path.splitext(self.data_file_path)
        backup_path = f"{base}.corrupto_{timestamp}{ext}"
        try:
            os.replace(self.data_file_path, backup_path)
            return backup_path
        except OSError:
            return None

    # =================================================
    # GESTIÓN DEL TEMA (GET/SET THEME)
    # =================================================
    
    # Recupera o actualiza la preferencia visual (Oscuro/Claro).

    def get_theme(self) -> str:
        return self.data["config"].get("theme", DEFAULT_THEME)

    def set_theme(self, theme_mode: str) -> None:
        self.data["config"]["theme"] = theme_mode
        self.save_data()

    # =================================================
    # GESTIÓN RUTA IDE (GET/SET IDE PATH)
    # =================================================
    
    # Gestiona la ruta del ejecutable del editor de código (ej. VS Code) para abrir los ejercicios.

    def get_ide_path(self) -> str:
        return self.data["config"].get("ide_path", "")

    def set_ide_path(self, path: str) -> None:
        self.data["config"]["ide_path"] = path
        self.save_data()
        
    # =================================================
    # GESTIÓN ÚLTIMO DIRECTORIO (LAST OPEN DIR)
    # =================================================
    
    # Recuerda la última carpeta que el usuario abrió para que, al reiniciar la app, el diálogo de "Abrir" comience allí.

    def get_last_open_dir(self) -> str:
        """Devuelve la última ruta abierta o el directorio home si no existe."""
        path = self.data["config"].get("last_open_dir", "")
        if path and os.path.exists(path):
            return path
        return os.path.expanduser("~")

    def set_last_open_dir(self, path: str) -> None:
        """Guarda la ruta del directorio para futuras sesiones."""
    # Guardamos el directorio padre si es un archivo, o el mismo si es carpeta.
        if os.path.isfile(path):
            path = os.path.dirname(path)
        self.data["config"]["last_open_dir"] = path
        self.save_data()
        
    # =================================================
    # CONFIGURACIÓN GENÉRICA (GET/SET SETTING)
    # =================================================
    
    # Métodos auxiliares para guardar cualquier par clave-valor en la configuración.

    def get_setting(self, key: str, default: Any = None) -> Any:
        """Recupera un valor arbitrario de la configuración."""
        return self.data["config"].get(key, default)

    def set_setting(self, key: str, value: Any) -> None:
        """Guarda un valor arbitrario en la configuración."""
        self.data["config"][key] = value
        self.save_data()

    # =================================================
    # GESTIÓN DIRECTORIO DE TRABAJO (WORK DIR)
    # =================================================
    
    # Gestiona la carpeta donde el usuario quiere copiar y realizar sus ejercicios.
    
    def get_work_dir(self) -> str:
        """Devuelve la ruta del directorio de trabajo del usuario."""
        return self.data["config"].get("work_dir", "")

    def set_work_dir(self, path: str) -> None:
        """Guarda la ruta del directorio de trabajo."""
        self.data["config"]["work_dir"] = path
        self.save_data()

    # =================================================
    # PERSISTENCIA DE VENTANA (GEOMETRÍA)
    # =================================================
    
    # Guarda y recupera el tamaño y posición de la ventana principal.
    
    def set_window_geometry(self, geometry_hex: str) -> None:
        self.data["config"]["window_geometry"] = geometry_hex
        self.save_data()

    def get_window_geometry(self) -> str:
        return self.data["config"].get("window_geometry", "")

    # =================================================
    # PERSISTENCIA DE PANELES (SPLITTERS)
    # =================================================
    
    # Guarda y recupera la posición de las barras divisorias (paneles ajustables).
    
    def set_splitter_state(self, splitter_name: str, state_hex: str) -> None:
        if "ui_states" not in self.data["config"]:
            self.data["config"]["ui_states"] = {}
        self.data["config"]["ui_states"][splitter_name] = state_hex
        self.save_data()

    def get_splitter_state(self, splitter_name: str) -> str:
        if "ui_states" not in self.data["config"]:
            return ""
        return self.data["config"]["ui_states"].get(splitter_name, "")

    # =================================================
    # LÓGICA DE CURSOS (MÉTODOS PRIVADOS)
    # =================================================
    
    # Genera claves únicas para identificar cada curso y asegura que existan en la BD (.JSON).

    def _get_course_key(self, course_path: str) -> str:
        return os.path.abspath(course_path)

    def _ensure_course_exists(self, course_path: str) -> str:
        key = self._get_course_key(course_path)
        if key not in self.data["courses"]:
            self.data["courses"][key] = {
                "history": [], 
                "notes": {},
                "tests": {}
            }
        return key

    # =================================================
    # GESTIÓN DE VIDEO COMPLETADO
    # =================================================
    
    # Verifica o marca si un video específico ha sido visto (check verde).
    
    def is_video_completed(self, course_path: str, rel_video_path: str) -> bool:
        key = self._get_course_key(course_path)
        if key not in self.data["courses"]:
            return False
        return rel_video_path in self.data["courses"][key]["history"]

    def set_video_completed(self, course_path: str, rel_video_path: str, completed: bool) -> None:
        key = self._ensure_course_exists(course_path)
        history_list = self.data["courses"][key]["history"]
        
        if completed:
            if rel_video_path not in history_list:
                history_list.append(rel_video_path)
        else:
            if rel_video_path in history_list:
                history_list.remove(rel_video_path)
        self.save_data()

    # =================================================
    # GESTIÓN DE APUNTES (NOTES)
    # =================================================
    
    # Guarda o recupera el texto de los apuntes para un video específico.

    def get_notes(self, course_path: str, rel_video_path: str) -> str:
        key = self._get_course_key(course_path)
        if key not in self.data["courses"]:
            return ""
        return self.data["courses"][key]["notes"].get(rel_video_path, "")

    # Un apunte vacío elimina la entrada en lugar de guardar una cadena vacía.
    def set_notes(self, course_path: str, rel_video_path: str, text: str) -> None:
        key = self._ensure_course_exists(course_path)
        notes = self.data["courses"][key]["notes"]
        if text:
            notes[rel_video_path] = text
        else:
            notes.pop(rel_video_path, None)
        self.save_data()

    # Devuelve {ruta_relativa: apunte} de un curso (para exportar).
    def get_course_notes(self, course_path: str) -> Dict[str, str]:
        key = self._get_course_key(course_path)
        return dict(self.data["courses"].get(key, {}).get("notes", {}))

    # Devuelve {ruta_curso: {ruta_relativa: apunte}} de todos los cursos (para exportar).
    def get_all_notes(self) -> Dict[str, Dict[str, str]]:
        return {course: dict(info.get("notes", {})) for course, info in self.data["courses"].items()}

    # =================================================
    # GESTIÓN DE TEST Y EVALUACIONES
    # =================================================
    
    # Recupera el historial de exámenes y añade nuevos intentos.

    # 'test_key' es la ruta relativa del archivo .test dentro del curso, así dos capítulos con un test del mismo nombre no comparten historial.
    # 'legacy_key' es el nombre usado por versiones anteriores (solo el nombre del archivo); se consulta si aún no hay historial con la clave nueva.

    def get_test_history(self, course_path: str, test_key: str, legacy_key: Optional[str] = None) -> List[Dict[str, Any]]:
        key = self._get_course_key(course_path)
        if key not in self.data["courses"]:
            return []
        tests = self.data["courses"][key]["tests"]
        if test_key in tests:
            return tests[test_key]
        if legacy_key:
            return tests.get(legacy_key, [])
        return []

    # Registra el resultado de una evaluación realizada por el usuario.
    # En el primer intento con la clave nueva se copia el historial antiguo para no perderlo (la entrada antigua se conserva, pues podría pertenecer a otro capítulo).

    def add_test_attempt(self, course_path: str, test_key: str, attempt_data: Dict[str, Any],
                         legacy_key: Optional[str] = None) -> None:
        key = self._ensure_course_exists(course_path)
        tests = self.data["courses"][key]["tests"]
        if test_key not in tests:
            tests[test_key] = list(tests.get(legacy_key, [])) if legacy_key else []

        tests[test_key].append(attempt_data)
        self.save_data()

    # =================================================
    # GESTIÓN DE DATOS (RESET Y LIMPIEZA)
    # =================================================
    
    # Funciones para borrar apuntes, historial o reiniciar la app de fábrica.

    # Borra/limpia todos los apuntes que ha realizado el usuario.
    def clear_all_notes(self) -> None:
        for course_key in self.data["courses"]:
            self.data["courses"][course_key]["notes"] = {}
        self.save_data()

    # Borra/limpia todo el historial de vídeos/audios completados que ha realizado el usuario.
    def clear_all_history(self) -> None:
        for course_key in self.data["courses"]:
            self.data["courses"][course_key]["history"] = []
        self.save_data()

    # Borra/limpia todo el historial de puntajes de evaluaciones que ha realizado el usuario.
    def clear_all_tests(self) -> None:
        for course_key in self.data["courses"]:
            self.data["courses"][course_key]["tests"] = {}
        self.save_data()

    # Borra/limpia todo los datos almacenados en USER_DATA.DATA.
    def reset_all_data(self) -> None:
        current_theme = self.get_theme()
        self.data = {
            "config": {"theme": current_theme, "ide_path": ""},
            "courses": {}
        }
        self.save_data()
    
    