"""
Función: Configuración propia de cada curso.

Permite que el reproductor sirva para cualquier temática (programación, animación,
diseño gráfico...). Cada curso puede indicar su temática, la aplicación con la que se
abren sus ejercicios/prácticas (VS Code, Blender, Photoshop...), cómo se llaman sus
carpetas de ejercicios, dónde están sus recursos y su propio directorio de trabajo.
Se guarda en la base de datos (DataManager.get/set_course_config).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
from dataclasses import dataclass, field, asdict
from typing import List, Tuple

from app.data.data_manager import DataManager

# Prefijo por defecto de las carpetas de ejercicios ("ejercicio" cubre también "ejercicios").
DEFAULT_EXERCISE_PREFIXES = ["ejercicio"]


# =================================================
# CLASE COURSECONFIG
# =================================================

# Nombre corto de una aplicación a partir de su ruta ("C:/.../blender.exe" -> "Blender"); "" si no hay.
def app_display_name(app_path: str) -> str:
    if not app_path:
        return ""
    name = os.path.splitext(os.path.basename(app_path))[0]
    return name[:1].upper() + name[1:] if name else ""


@dataclass
class CourseConfig:
    subject: str = ""                 # Temática (texto libre: "Programación", "Animación 3D"...)
    app_path: str = ""                # Aplicación para abrir ejercicios/prácticas ("" = IDE global)
    exercise_prefixes: List[str] = field(default_factory=lambda: list(DEFAULT_EXERCISE_PREFIXES))
    resources_dir: str = ""           # Carpeta de recursos (absoluta o relativa al curso)
    work_dir: str = ""                # Directorio de trabajo propio ("" = el global de Opciones)

    # --- Carga y guardado --- #

    @classmethod
    def load(cls, data_manager: DataManager, course_path: str) -> "CourseConfig":
        raw = data_manager.get_course_config(course_path) if course_path else {}
        cfg = cls()
        for key in ("subject", "app_path", "resources_dir", "work_dir"):
            if isinstance(raw.get(key), str):
                setattr(cfg, key, raw[key].strip())
        prefixes = raw.get("exercise_prefixes")
        if isinstance(prefixes, list):
            cleaned = [str(p).strip().lower() for p in prefixes if str(p).strip()]
            cfg.exercise_prefixes = cleaned or list(DEFAULT_EXERCISE_PREFIXES)
        return cfg

    def save(self, data_manager: DataManager, course_path: str) -> None:
        data_manager.set_course_config(course_path, asdict(self))

    # --- Valores derivados --- #

    # Prefijos listos para str.startswith().
    @property
    def prefixes(self) -> Tuple[str, ...]:
        return tuple(self.exercise_prefixes) or tuple(DEFAULT_EXERCISE_PREFIXES)

    # Nombre corto de la aplicación externa para los botones ("Abrir en Blender"); "" si no hay.
    @property
    def app_name(self) -> str:
        return app_display_name(self.app_path)

    # Ruta absoluta de la carpeta de recursos (o "" si no existe).
    def resources_path(self, course_path: str) -> str:
        if not self.resources_dir:
            return ""
        path = self.resources_dir
        if not os.path.isabs(path):
            path = os.path.join(course_path, path)
        return path if os.path.isdir(path) else ""

    # Convierte "practica, proyecto" en ["practica", "proyecto"].
    @staticmethod
    def parse_prefixes(text: str) -> List[str]:
        return [p.strip().lower() for p in text.replace(";", ",").split(",") if p.strip()]
