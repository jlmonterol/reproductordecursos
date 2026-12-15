"""
Función: El "cerebro" de la memoria. Gestiona el guardado y carga de datos.

Guarda en una base de datos SQLite (user_data.db, en la carpeta del usuario) qué
vídeos has visto, tus apuntes, la configuración (tema, rutas, volumen...), los
historiales de exámenes, la biblioteca de cursos, la configuración propia de cada
curso y el tiempo de estudio (para el calendario).

Si existe el archivo JSON de versiones anteriores (user_data.data) y todavía no hay
base de datos, se migra automáticamente y el JSON se conserva renombrado como copia.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import json
import logging
import datetime
import sqlite3

from typing import Dict, List, Any, Optional, Set, Tuple
from app.config import DATA_FILE_NAME, DB_FILE_NAME, DEFAULT_THEME
from app.utils.paths import get_app_data_dir

log = logging.getLogger(__name__)

# Versión del esquema. Si en el futuro cambia la estructura, _migrate_schema() la actualiza.
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL                      -- valor en JSON
);

CREATE TABLE IF NOT EXISTS courses (
    id             INTEGER PRIMARY KEY,
    path           TEXT NOT NULL UNIQUE,     -- ruta absoluta (clave del curso)
    name           TEXT NOT NULL DEFAULT '',
    is_audio       INTEGER NOT NULL DEFAULT 0,
    in_library     INTEGER NOT NULL DEFAULT 0,  -- 1 = aparece en la biblioteca
    total_media    INTEGER NOT NULL DEFAULT 0,  -- nº de vídeos/audios (para el % de progreso)
    structure      TEXT NOT NULL DEFAULT '{}',  -- capítulos y nº de medios (JSON)
    config         TEXT NOT NULL DEFAULT '{}',  -- configuración propia del curso (JSON)
    added_at       TEXT,
    last_opened_at TEXT
);

CREATE TABLE IF NOT EXISTS completed (
    course_id    INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rel_path     TEXT NOT NULL,
    completed_at TEXT,
    PRIMARY KEY (course_id, rel_path)
);

CREATE TABLE IF NOT EXISTS notes (
    course_id  INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rel_path   TEXT NOT NULL,
    content    TEXT NOT NULL,
    updated_at TEXT,
    PRIMARY KEY (course_id, rel_path)
);

CREATE TABLE IF NOT EXISTS test_attempts (
    id        INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    test_key  TEXT NOT NULL,
    data      TEXT NOT NULL                  -- intento completo en JSON (fecha, puntaje, máx, %)
);
CREATE INDEX IF NOT EXISTS idx_attempts ON test_attempts(course_id, test_key);

-- Segundos de reproducción por día y medio (base del calendario de estudio).
CREATE TABLE IF NOT EXISTS study_log (
    day       TEXT NOT NULL,                 -- AAAA-MM-DD
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rel_path  TEXT NOT NULL,
    seconds   REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (day, course_id, rel_path)
);

-- Tiempo de estudio añadido a mano (lo estudiado fuera del reproductor: prácticas, lecturas...).
CREATE TABLE IF NOT EXISTS study_manual (
    id         INTEGER PRIMARY KEY,
    day        TEXT NOT NULL,                -- AAAA-MM-DD
    course_id  INTEGER REFERENCES courses(id) ON DELETE SET NULL,  -- NULL = sin curso concreto
    seconds    REAL NOT NULL,
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_manual_day ON study_manual(day);

-- Dónde se dejó cada vídeo/audio ("continuar donde lo dejé"). position_ms = 0: desde el principio (o ya terminado).
-- updated_at sirve también para saber cuál fue el último medio reproducido de cada curso.
CREATE TABLE IF NOT EXISTS media_positions (
    course_id   INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rel_path    TEXT NOT NULL,
    position_ms INTEGER NOT NULL DEFAULT 0,
    length_ms   INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT,
    PRIMARY KEY (course_id, rel_path)
);

-- Versiones anteriores de cada apunte (para recuperar uno borrado o estropeado sin querer).
CREATE TABLE IF NOT EXISTS notes_history (
    id        INTEGER PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    rel_path  TEXT NOT NULL,
    content   TEXT NOT NULL,
    saved_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_history ON notes_history(course_id, rel_path);
"""

# Ajustes de reproducción: qué hacer con un medio empezado ("ask", "always", "never") y marcado automático como visto.
RESUME_MODE_SETTING = "resume_mode"
AUTO_COMPLETE_SETTING = "auto_complete"   # {"enabled": bool, "percent": int}

# Apuntes: cada cuánto se guardan solos (milisegundos tras dejar de escribir; 0 = solo a mano) y versiones que se conservan.
NOTES_AUTOSAVE_SETTING = "notes_autosave_ms"
NOTES_AUTOSAVE_CHOICES = (2000, 30000, 60000, 300000, 0)
NOTE_VERSIONS_KEPT = 10
NOTE_VERSION_MINUTES = 10   # Durante una misma sesión de escritura, como mucho una versión cada 10 minutos.

# Ajustes del calendario de estudio: metas en minutos por día de la semana (lunes..domingo) y fechas objetivo por curso.
STUDY_GOALS_SETTING = "study_goals"
COURSE_TARGETS_SETTING = "course_targets"


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


_last_instant = datetime.datetime.min


# Fecha y hora con microsegundos, siempre posterior a la devuelta antes. Al cambiar de vídeo se guardan casi a la vez el
# anterior y el nuevo: con milisegundos podían empatar y "Continuar" recordaba el que no era.
def _now_unique() -> str:
    global _last_instant
    now = datetime.datetime.now()
    if 0 <= (_last_instant - now).total_seconds() < 1:
        now = _last_instant + datetime.timedelta(microseconds=1)
    _last_instant = now
    return now.isoformat(timespec="microseconds")


# =================================================
# CLASE DATAMANAGER (GESTIÓN DE DATOS)
# =================================================

# Se encarga de la persistencia (progreso, notas, configuración...). Cada operación de escritura es una transacción: si la app se cierra a mitad, la base de datos queda en el estado anterior.

class DataManager:

    # =================================================
    # CONSTRUCTOR DE LA CLASE
    # =================================================

    # Abre (o crea) la base de datos. 'app_data_dir' permite usar otra carpeta (pruebas).

    def __init__(self, app_data_dir: Optional[str] = None):
        # %LOCALAPPDATA%\JLMLSoft\user_data.db
        self.app_data_dir = app_data_dir or get_app_data_dir()
        self.db_path = os.path.join(self.app_data_dir, DB_FILE_NAME)
        self.legacy_file_path = os.path.join(self.app_data_dir, DATA_FILE_NAME)

        # Ruta de la copia del archivo dañado (si se detectó corrupción al cargar). La UI la usa para avisar al usuario.
        self.recovered_backup_path: Optional[str] = None
        # Ruta del JSON antiguo ya migrado (informativo).
        self.migrated_from: Optional[str] = None

        os.makedirs(self.app_data_dir, exist_ok=True)
        is_new = not os.path.exists(self.db_path)
        self.conn = self._open_database()

        if is_new and os.path.exists(self.legacy_file_path):
            self._migrate_from_json()

    # =================================================
    # APERTURA DE LA BASE DE DATOS
    # =================================================

    # Si el archivo está dañado se aparta una copia y se empieza con una base vacía.

    def _open_database(self) -> sqlite3.Connection:
        try:
            return self._connect()
        except sqlite3.DatabaseError as e:
            self.recovered_backup_path = self._backup_corrupted_file(self.db_path)
            log.warning("Base de datos dañada (%s). Copia guardada en: %s", e, self.recovered_backup_path)
            return self._connect()

    # Abre la conexión, comprueba que el archivo es una base de datos válida y crea las tablas que falten.
    # Si algo falla se cierra la conexión (en Windows, un archivo abierto no se puede renombrar).
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            check = conn.execute("PRAGMA quick_check").fetchone()
            if check and check[0] != "ok":
                raise sqlite3.DatabaseError(f"quick_check: {check[0]}")
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            with conn:
                conn.executescript(_SCHEMA)
                conn.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
            return conn
        except sqlite3.DatabaseError:
            conn.close()
            raise

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    # =================================================
    # COPIA DE ARCHIVO DAÑADO (_BACKUP_CORRUPTED_FILE)
    # =================================================

    # Renombra el archivo ilegible a 'nombre.corrupto_AAAAMMDD_HHMMSS.ext' y devuelve la nueva ruta (o None si no se pudo).

    @staticmethod
    def _backup_corrupted_file(path: str) -> Optional[str]:
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base, ext = os.path.splitext(path)
        backup_path = f"{base}.corrupto_{timestamp}{ext}"
        try:
            os.replace(path, backup_path)
            for suffix in ("-wal", "-shm"):  # archivos auxiliares de SQLite
                if os.path.exists(path + suffix):
                    os.remove(path + suffix)
            return backup_path
        except OSError:
            return None

    # =================================================
    # MIGRACIÓN DESDE EL JSON ANTIGUO (USER_DATA.DATA)
    # =================================================

    # Copia configuración, vistos, apuntes y tests a SQLite. El JSON se renombra a 'user_data.migrado.data' (no se borra).

    def _migrate_from_json(self) -> None:
        try:
            with open(self.legacy_file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("La raíz del archivo de datos no es un objeto JSON.")
        except (json.JSONDecodeError, ValueError, UnicodeDecodeError, OSError) as e:
            self.recovered_backup_path = self._backup_corrupted_file(self.legacy_file_path)
            log.warning("Archivo de datos antiguo dañado (%s). Copia guardada en: %s", e, self.recovered_backup_path)
            return

        with self.conn:
            config = dict(data.get("config", {}))
            # Los estados de los paneles se guardaban anidados; ahora cada uno es un ajuste.
            for name, state in (config.pop("ui_states", None) or {}).items():
                self._put_setting(f"ui_states/{name}", state)
            for key, value in config.items():
                self._put_setting(key, value)

            for course_path, info in (data.get("courses") or {}).items():
                if not isinstance(info, dict):
                    continue
                cid = self._course_id(course_path, create=True)
                for rel in info.get("history", []):
                    self.conn.execute("INSERT OR IGNORE INTO completed VALUES (?, ?, NULL)", (cid, rel))
                for rel, content in (info.get("notes") or {}).items():
                    if content:
                        self.conn.execute("INSERT OR REPLACE INTO notes VALUES (?, ?, ?, NULL)", (cid, rel, content))
                for test_key, attempts in (info.get("tests") or {}).items():
                    for attempt in attempts or []:
                        self.conn.execute("INSERT INTO test_attempts (course_id, test_key, data) VALUES (?, ?, ?)",
                                          (cid, test_key, json.dumps(attempt, ensure_ascii=False)))

        migrated = os.path.splitext(self.legacy_file_path)[0] + ".migrado.data"
        try:
            os.replace(self.legacy_file_path, migrated)
            self.migrated_from = migrated
        except OSError as e:
            log.warning("No se pudo renombrar el archivo antiguo tras migrarlo: %s", e)
        log.info("Datos migrados de %s a %s", self.legacy_file_path, self.db_path)

    # =================================================
    # CONFIGURACIÓN GENÉRICA (GET/SET SETTING)
    # =================================================

    # Cualquier par clave-valor (los valores se guardan como JSON).

    def _put_setting(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                          (key, json.dumps(value, ensure_ascii=False)))

    def get_setting(self, key: str, default: Any = None) -> Any:
        """Recupera un valor arbitrario de la configuración."""
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value: Any) -> None:
        """Guarda un valor arbitrario en la configuración."""
        with self.conn:
            self._put_setting(key, value)

    # =================================================
    # ATAJOS DE CONFIGURACIÓN (TEMA, IDE, RUTAS, VENTANA)
    # =================================================

    def get_theme(self) -> str:
        return self.get_setting("theme", DEFAULT_THEME)

    def set_theme(self, theme_mode: str) -> None:
        self.set_setting("theme", theme_mode)

    # Ruta de la aplicación predeterminada para abrir los ejercicios/prácticas (editor de código, Blender...).
    def get_ide_path(self) -> str:
        return self.get_setting("ide_path", "")

    def set_ide_path(self, path: str) -> None:
        self.set_setting("ide_path", path)

    # Última carpeta abierta (el diálogo "Abrir" comienza allí). Si ya no existe, la carpeta personal.
    def get_last_open_dir(self) -> str:
        path = self.get_setting("last_open_dir", "")
        if path and os.path.exists(path):
            return path
        return os.path.expanduser("~")

    def set_last_open_dir(self, path: str) -> None:
        if os.path.isfile(path):
            path = os.path.dirname(path)
        self.set_setting("last_open_dir", path)

    # Carpeta donde el usuario copia y realiza sus ejercicios.
    def get_work_dir(self) -> str:
        return self.get_setting("work_dir", "")

    def set_work_dir(self, path: str) -> None:
        self.set_setting("work_dir", path)

    # Tamaño y posición de la ventana principal.
    def set_window_geometry(self, geometry_hex: str) -> None:
        self.set_setting("window_geometry", geometry_hex)

    def get_window_geometry(self) -> str:
        return self.get_setting("window_geometry", "")

    # Posición de las barras divisorias (paneles ajustables).
    def set_splitter_state(self, splitter_name: str, state_hex: str) -> None:
        self.set_setting(f"ui_states/{splitter_name}", state_hex)

    def get_splitter_state(self, splitter_name: str) -> str:
        return self.get_setting(f"ui_states/{splitter_name}", "")

    # =================================================
    # CURSOS (CLAVES Y BIBLIOTECA)
    # =================================================

    @staticmethod
    def _get_course_key(course_path: str) -> str:
        return os.path.abspath(course_path)

    # Devuelve el id del curso; con create=True lo da de alta si no existe.
    def _course_id(self, course_path: str, create: bool = False) -> Optional[int]:
        key = self._get_course_key(course_path)
        row = self.conn.execute("SELECT id FROM courses WHERE path = ?", (key,)).fetchone()
        if row:
            return row["id"]
        if not create:
            return None
        cur = self.conn.execute("INSERT INTO courses (path, name, added_at) VALUES (?, ?, ?)",
                                (key, os.path.basename(os.path.normpath(key)), _now()))
        return cur.lastrowid

    # Registra (o actualiza) un curso en la biblioteca con su resumen de estructura.
    # structure = {"chapters": [{"name": str, "media": int}, ...]}
    def upsert_library_course(self, course_path: str, name: str, is_audio: bool,
                              total_media: int, structure: Dict[str, Any]) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            self.conn.execute(
                "UPDATE courses SET name = ?, is_audio = ?, in_library = 1, total_media = ?, structure = ? WHERE id = ?",
                (name, int(is_audio), int(total_media), json.dumps(structure, ensure_ascii=False), cid))

    def mark_course_opened(self, course_path: str) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            self.conn.execute("UPDATE courses SET last_opened_at = ?, in_library = 1 WHERE id = ?", (_now(), cid))

    # Quita un curso de la biblioteca (conserva su progreso y apuntes por si se vuelve a añadir).
    def remove_library_course(self, course_path: str) -> None:
        with self.conn:
            self.conn.execute("UPDATE courses SET in_library = 0 WHERE path = ?", (self._get_course_key(course_path),))

    # Lista de cursos de la biblioteca con su progreso.
    def get_library_courses(self) -> List[Dict[str, Any]]:
        rows = self.conn.execute("""
            SELECT c.*, (SELECT COUNT(*) FROM completed WHERE course_id = c.id) AS done
            FROM courses c WHERE c.in_library = 1
            ORDER BY c.name COLLATE NOCASE
        """).fetchall()
        courses = []
        for r in rows:
            try:
                structure = json.loads(r["structure"] or "{}")
            except ValueError:
                structure = {}
            try:
                config = json.loads(r["config"] or "{}")
            except ValueError:
                config = {}
            courses.append({
                "path": r["path"], "name": r["name"], "is_audio": bool(r["is_audio"]),
                "total_media": r["total_media"], "done": r["done"], "structure": structure,
                "last_opened_at": r["last_opened_at"], "exists": os.path.isdir(r["path"]),
                "subject": config.get("subject", "") if isinstance(config, dict) else "",
            })
        return courses

    # =================================================
    # CONFIGURACIÓN PROPIA DE CADA CURSO
    # =================================================

    # Diccionario libre: aplicación externa, prefijos de carpetas de ejercicios/prácticas/recursos, etc.

    def get_course_config(self, course_path: str) -> Dict[str, Any]:
        row = self.conn.execute("SELECT config FROM courses WHERE path = ?",
                                (self._get_course_key(course_path),)).fetchone()
        if not row:
            return {}
        try:
            value = json.loads(row["config"] or "{}")
            return value if isinstance(value, dict) else {}
        except ValueError:
            return {}

    def set_course_config(self, course_path: str, config: Dict[str, Any]) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            self.conn.execute("UPDATE courses SET config = ? WHERE id = ?",
                              (json.dumps(config, ensure_ascii=False), cid))

    # =================================================
    # GESTIÓN DE VIDEO COMPLETADO
    # =================================================

    def is_video_completed(self, course_path: str, rel_video_path: str) -> bool:
        cid = self._course_id(course_path)
        if cid is None:
            return False
        return self.conn.execute("SELECT 1 FROM completed WHERE course_id = ? AND rel_path = ?",
                                 (cid, rel_video_path)).fetchone() is not None

    def set_video_completed(self, course_path: str, rel_video_path: str, completed: bool) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            if completed:
                self.conn.execute("INSERT OR IGNORE INTO completed VALUES (?, ?, ?)", (cid, rel_video_path, _now()))
            else:
                self.conn.execute("DELETE FROM completed WHERE course_id = ? AND rel_path = ?", (cid, rel_video_path))

    # Conjunto de rutas relativas vistas de un curso (para las barras de progreso).
    def get_completed_set(self, course_path: str) -> Set[str]:
        cid = self._course_id(course_path)
        if cid is None:
            return set()
        return {r["rel_path"] for r in self.conn.execute("SELECT rel_path FROM completed WHERE course_id = ?", (cid,))}

    # =================================================
    # POSICIÓN DE REPRODUCCIÓN (CONTINUAR DONDE LO DEJÉ)
    # =================================================

    def set_media_position(self, course_path: str, rel_path: str, position_ms: int, length_ms: int = 0) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            self.conn.execute("""
                INSERT INTO media_positions (course_id, rel_path, position_ms, length_ms, updated_at) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(course_id, rel_path) DO UPDATE SET
                    position_ms = excluded.position_ms,
                    length_ms = CASE WHEN excluded.length_ms > 0 THEN excluded.length_ms ELSE length_ms END,
                    updated_at = excluded.updated_at
            """, (cid, rel_path, int(position_ms), int(length_ms or 0), _now_unique()))

    # Milisegundos donde se dejó un medio (0 si no hay nada que continuar).
    def get_media_position(self, course_path: str, rel_path: str) -> int:
        cid = self._course_id(course_path)
        if cid is None:
            return 0
        row = self.conn.execute("SELECT position_ms FROM media_positions WHERE course_id = ? AND rel_path = ?",
                                (cid, rel_path)).fetchone()
        return int(row["position_ms"]) if row else 0

    # Último medio reproducido de un curso: {rel_path, position_ms, length_ms, updated_at} o None.
    def get_last_media(self, course_path: str) -> Optional[Dict[str, Any]]:
        cid = self._course_id(course_path)
        if cid is None:
            return None
        row = self.conn.execute("SELECT rel_path, position_ms, length_ms, updated_at FROM media_positions "
                                "WHERE course_id = ? ORDER BY updated_at DESC LIMIT 1", (cid,)).fetchone()
        return dict(row) if row else None

    def get_resume_mode(self) -> str:
        mode = self.get_setting(RESUME_MODE_SETTING, "ask")
        return mode if mode in ("ask", "always", "never") else "ask"

    def set_resume_mode(self, mode: str) -> None:
        self.set_setting(RESUME_MODE_SETTING, mode)

    # (activado, porcentaje). Por defecto: activado al 90 %.
    def get_auto_complete(self) -> tuple:
        value = self.get_setting(AUTO_COMPLETE_SETTING, {})
        if not isinstance(value, dict):
            value = {}
        percent = value.get("percent", 90)
        try:
            percent = max(50, min(100, int(percent)))
        except (TypeError, ValueError):
            percent = 90
        return bool(value.get("enabled", True)), percent

    def set_auto_complete(self, enabled: bool, percent: int) -> None:
        self.set_setting(AUTO_COMPLETE_SETTING, {"enabled": bool(enabled), "percent": int(percent)})

    # =================================================
    # GESTIÓN DE APUNTES (NOTES)
    # =================================================

    def get_notes(self, course_path: str, rel_video_path: str) -> str:
        cid = self._course_id(course_path)
        if cid is None:
            return ""
        row = self.conn.execute("SELECT content FROM notes WHERE course_id = ? AND rel_path = ?",
                                (cid, rel_video_path)).fetchone()
        return row["content"] if row else ""

    # Un apunte vacío elimina la entrada en lugar de guardar una cadena vacía.
    # Antes de sustituir un apunte, el contenido anterior se guarda como versión si 'force_version' es True
    # (primer guardado tras abrir el medio, o un borrado grande) o si la última versión tiene más de NOTE_VERSION_MINUTES.
    def set_notes(self, course_path: str, rel_video_path: str, text: str, force_version: bool = False) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            row = self.conn.execute("SELECT content FROM notes WHERE course_id = ? AND rel_path = ?",
                                    (cid, rel_video_path)).fetchone()
            previous = row["content"] if row else ""
            if previous and previous != text:
                self._keep_note_version(cid, rel_video_path, previous, force_version)
            if text:
                self.conn.execute("INSERT OR REPLACE INTO notes VALUES (?, ?, ?, ?)", (cid, rel_video_path, text, _now()))
            else:
                self.conn.execute("DELETE FROM notes WHERE course_id = ? AND rel_path = ?", (cid, rel_video_path))

    def _keep_note_version(self, cid: int, rel_path: str, content: str, force: bool) -> None:
        last = self.conn.execute("SELECT content, saved_at FROM notes_history WHERE course_id = ? AND rel_path = ? "
                                 "ORDER BY id DESC LIMIT 1", (cid, rel_path)).fetchone()
        if last and last["content"] == content:
            return
        if not force and last:
            try:
                age = datetime.datetime.now() - datetime.datetime.fromisoformat(last["saved_at"])
            except ValueError:
                age = datetime.timedelta.max
            if age < datetime.timedelta(minutes=NOTE_VERSION_MINUTES):
                return
        self.conn.execute("INSERT INTO notes_history (course_id, rel_path, content, saved_at) VALUES (?, ?, ?, ?)",
                          (cid, rel_path, content, _now()))
        self.conn.execute("""DELETE FROM notes_history WHERE course_id = ? AND rel_path = ? AND id NOT IN
                             (SELECT id FROM notes_history WHERE course_id = ? AND rel_path = ? ORDER BY id DESC LIMIT ?)""",
                          (cid, rel_path, cid, rel_path, NOTE_VERSIONS_KEPT))

    # Versiones anteriores de un apunte, de la más reciente a la más antigua: [{"id", "content", "saved_at"}].
    def get_note_versions(self, course_path: str, rel_video_path: str) -> List[Dict[str, Any]]:
        cid = self._course_id(course_path)
        if cid is None:
            return []
        return [dict(r) for r in self.conn.execute(
            "SELECT id, content, saved_at FROM notes_history WHERE course_id = ? AND rel_path = ? ORDER BY id DESC",
            (cid, rel_video_path))]

    def get_notes_autosave_ms(self) -> int:
        value = self.get_setting(NOTES_AUTOSAVE_SETTING, NOTES_AUTOSAVE_CHOICES[0])
        return value if value in NOTES_AUTOSAVE_CHOICES else NOTES_AUTOSAVE_CHOICES[0]

    def set_notes_autosave_ms(self, value: int) -> None:
        self.set_setting(NOTES_AUTOSAVE_SETTING, int(value))

    # Devuelve {ruta_relativa: apunte} de un curso (para exportar).
    def get_course_notes(self, course_path: str) -> Dict[str, str]:
        cid = self._course_id(course_path)
        if cid is None:
            return {}
        return {r["rel_path"]: r["content"]
                for r in self.conn.execute("SELECT rel_path, content FROM notes WHERE course_id = ?", (cid,))}

    # Datos de un curso para la búsqueda: ({ruta_relativa: fecha_visto}, {ruta_relativa: (apunte, fecha_modificación)}).
    # Las fechas son ISO ("AAAA-MM-DDTHH:MM:SS") o "" si no se conocen (datos migrados de versiones anteriores).
    def get_search_data(self, course_path: str) -> Tuple[Dict[str, str], Dict[str, Tuple[str, str]]]:
        cid = self._course_id(course_path)
        if cid is None:
            return {}, {}
        completed = {r["rel_path"]: r["completed_at"] or ""
                     for r in self.conn.execute("SELECT rel_path, completed_at FROM completed WHERE course_id = ?", (cid,))}
        notes = {r["rel_path"]: (r["content"], r["updated_at"] or "")
                 for r in self.conn.execute("SELECT rel_path, content, updated_at FROM notes WHERE course_id = ?", (cid,))}
        return completed, notes

    # Devuelve {ruta_curso: {ruta_relativa: apunte}} de todos los cursos (para exportar).
    def get_all_notes(self) -> Dict[str, Dict[str, str]]:
        result: Dict[str, Dict[str, str]] = {}
        for r in self.conn.execute("SELECT c.path, n.rel_path, n.content FROM notes n JOIN courses c ON c.id = n.course_id"):
            result.setdefault(r["path"], {})[r["rel_path"]] = r["content"]
        return result

    # =================================================
    # GESTIÓN DE TEST Y EVALUACIONES
    # =================================================

    # 'test_key' es la ruta relativa del archivo .test dentro del curso, así dos capítulos con un test del mismo nombre no comparten historial.
    # 'legacy_key' es el nombre usado por versiones anteriores (solo el nombre del archivo); se consulta si aún no hay historial con la clave nueva.

    def _attempts(self, cid: int, test_key: str) -> List[Dict[str, Any]]:
        rows = self.conn.execute("SELECT data FROM test_attempts WHERE course_id = ? AND test_key = ? ORDER BY id",
                                 (cid, test_key)).fetchall()
        return [json.loads(r["data"]) for r in rows]

    def get_test_history(self, course_path: str, test_key: str, legacy_key: Optional[str] = None) -> List[Dict[str, Any]]:
        cid = self._course_id(course_path)
        if cid is None:
            return []
        attempts = self._attempts(cid, test_key)
        if not attempts and legacy_key:
            attempts = self._attempts(cid, legacy_key)
        return attempts

    # En el primer intento con la clave nueva se copia el historial antiguo para no perderlo (la entrada antigua se conserva, pues podría pertenecer a otro capítulo).
    def add_test_attempt(self, course_path: str, test_key: str, attempt_data: Dict[str, Any],
                         legacy_key: Optional[str] = None) -> None:
        with self.conn:
            cid = self._course_id(course_path, create=True)
            if legacy_key and legacy_key != test_key and not self._attempts(cid, test_key):
                for old in self._attempts(cid, legacy_key):
                    self.conn.execute("INSERT INTO test_attempts (course_id, test_key, data) VALUES (?, ?, ?)",
                                      (cid, test_key, json.dumps(old, ensure_ascii=False)))
            self.conn.execute("INSERT INTO test_attempts (course_id, test_key, data) VALUES (?, ?, ?)",
                              (cid, test_key, json.dumps(attempt_data, ensure_ascii=False)))

    # =================================================
    # TIEMPO DE ESTUDIO (BASE DEL CALENDARIO)
    # =================================================

    # Suma segundos de reproducción al día indicado (hoy por defecto).
    def add_study_time(self, course_path: str, rel_path: str, seconds: float, day: Optional[str] = None) -> None:
        if seconds <= 0:
            return
        day = day or datetime.date.today().isoformat()
        with self.conn:
            cid = self._course_id(course_path, create=True)
            self.conn.execute("""
                INSERT INTO study_log (day, course_id, rel_path, seconds) VALUES (?, ?, ?, ?)
                ON CONFLICT(day, course_id, rel_path) DO UPDATE SET seconds = seconds + excluded.seconds
            """, (day, cid, rel_path, float(seconds)))

    # Segundos estudiados por día entre dos fechas (incluidas), opcionalmente de un solo curso (incluye el tiempo manual).
    def get_study_time_by_day(self, start_day: str, end_day: str, course_path: Optional[str] = None) -> Dict[str, float]:
        totals: Dict[str, float] = {}
        for e in self.get_study_entries(start_day, end_day, course_path):
            totals[e["day"]] = totals.get(e["day"], 0.0) + e["seconds"]
        return totals

    # Detalle del tiempo estudiado entre dos fechas: reproducción (por medio) y tiempo manual.
    # Cada entrada: {day, course_path, course_name, rel_path, seconds, manual, id, note}.
    def get_study_entries(self, start_day: str, end_day: str, course_path: Optional[str] = None) -> List[Dict[str, Any]]:
        cid = None
        if course_path:
            cid = self._course_id(course_path)
            if cid is None:
                return []
        course_filter = " AND c.id = ?" if cid is not None else ""
        params: list = [start_day, end_day] + ([cid] if cid is not None else [])
        entries = [{
            "day": r["day"], "course_path": r["path"], "course_name": r["name"], "rel_path": r["rel_path"],
            "seconds": r["seconds"], "manual": False, "id": None, "note": "",
        } for r in self.conn.execute(
            "SELECT s.day, s.rel_path, s.seconds, c.path, c.name FROM study_log s JOIN courses c ON c.id = s.course_id "
            "WHERE s.day BETWEEN ? AND ?" + course_filter, params)]
        entries += [{
            "day": r["day"], "course_path": r["path"] or "", "course_name": r["name"] or "", "rel_path": "",
            "seconds": r["seconds"], "manual": True, "id": r["id"], "note": r["note"],
        } for r in self.conn.execute(
            "SELECT m.id, m.day, m.seconds, m.note, c.path, c.name FROM study_manual m LEFT JOIN courses c ON c.id = m.course_id "
            "WHERE m.day BETWEEN ? AND ?" + course_filter, params)]
        return entries

    # Añade tiempo de estudio a mano. Sin curso ('course_path' vacío) cuenta como estudio general.
    def add_manual_study(self, day: str, seconds: float, course_path: str = "", note: str = "") -> None:
        if seconds <= 0:
            return
        with self.conn:
            cid = self._course_id(course_path, create=True) if course_path else None
            self.conn.execute("INSERT INTO study_manual (day, course_id, seconds, note, created_at) VALUES (?, ?, ?, ?, ?)",
                              (day, cid, float(seconds), note, _now()))

    def delete_manual_study(self, entry_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM study_manual WHERE id = ?", (entry_id,))

    # Vídeos/audios marcados como vistos entre dos fechas: [{day, course_path, course_name, rel_path}].
    def get_completed_entries(self, start_day: str, end_day: str, course_path: Optional[str] = None) -> List[Dict[str, Any]]:
        sql = ("SELECT substr(k.completed_at, 1, 10) AS day, k.rel_path, c.path, c.name FROM completed k "
               "JOIN courses c ON c.id = k.course_id WHERE substr(k.completed_at, 1, 10) BETWEEN ? AND ?")
        params: list = [start_day, end_day]
        if course_path:
            sql += " AND c.path = ?"
            params.append(self._get_course_key(course_path))
        return [{"day": r["day"], "course_path": r["path"], "course_name": r["name"], "rel_path": r["rel_path"]}
                for r in self.conn.execute(sql, params)]

    # Intentos de test entre dos fechas: [{day, course_path, course_name, test_key, percent}].
    def get_test_entries(self, start_day: str, end_day: str, course_path: Optional[str] = None) -> List[Dict[str, Any]]:
        key = self._get_course_key(course_path) if course_path else None
        entries = []
        for r in self.conn.execute("SELECT t.test_key, t.data, c.path, c.name FROM test_attempts t "
                                   "JOIN courses c ON c.id = t.course_id"):
            if key and r["path"] != key:
                continue
            try:
                data = json.loads(r["data"])
            except ValueError:
                continue
            day = str(data.get("date", ""))[:10]
            if start_day <= day <= end_day:
                entries.append({"day": day, "course_path": r["path"], "course_name": r["name"],
                                "test_key": r["test_key"], "percent": float(data.get("percent", 0) or 0)})
        return entries

    # Meta de estudio en minutos para cada día de la semana (lunes..domingo). Por defecto, sin metas.
    def get_study_goals(self) -> List[int]:
        goals = self.get_setting(STUDY_GOALS_SETTING, [])
        if not isinstance(goals, list) or len(goals) != 7:
            return [0] * 7
        return [max(0, int(g or 0)) for g in goals]

    def set_study_goals(self, minutes_by_weekday: List[int]) -> None:
        self.set_setting(STUDY_GOALS_SETTING, [max(0, int(m)) for m in minutes_by_weekday][:7])

    # Fechas objetivo para terminar cada curso: {ruta_del_curso: "AAAA-MM-DD"}.
    def get_course_targets(self) -> Dict[str, str]:
        targets = self.get_setting(COURSE_TARGETS_SETTING, {})
        return targets if isinstance(targets, dict) else {}

    # Fija (o quita, con day vacío) la fecha objetivo de un curso.
    def set_course_target(self, course_path: str, day: str) -> None:
        targets = self.get_course_targets()
        key = self._get_course_key(course_path)
        if day:
            targets[key] = day
        else:
            targets.pop(key, None)
        self.set_setting(COURSE_TARGETS_SETTING, targets)

    # =================================================
    # COPIA DE SEGURIDAD (INSTANTÁNEA Y RESTAURACIÓN)
    # =================================================

    # Escribe en 'dest_path' una copia consistente de la base de datos (aunque la aplicación la esté usando).
    def snapshot_to(self, dest_path: str) -> None:
        dest = sqlite3.connect(dest_path)
        try:
            self.conn.backup(dest)
        finally:
            dest.close()

    # Sustituye TODOS los datos actuales por los de otra base de datos (una copia ya extraída y reasignada).
    # Antes se completan las tablas que falten (copias de versiones anteriores).
    def restore_from(self, source_db: str) -> None:
        src = sqlite3.connect(source_db)
        try:
            with src:
                src.executescript(_SCHEMA)
                src.execute("PRAGMA user_version = %d" % SCHEMA_VERSION)
            src.backup(self.conn)
        finally:
            src.close()

    # =================================================
    # GESTIÓN DE DATOS (RESET Y LIMPIEZA)
    # =================================================

    # Borra/limpia todos los apuntes que ha realizado el usuario.
    def clear_all_notes(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM notes")
            self.conn.execute("DELETE FROM notes_history")

    # Borra/limpia todo el historial de vídeos/audios completados.
    def clear_all_history(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM completed")
            self.conn.execute("DELETE FROM media_positions")

    # Borra/limpia todo el historial de puntajes de evaluaciones.
    def clear_all_tests(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM test_attempts")

    # Borra todos los datos (se conservan el tema y el idioma).
    def reset_all_data(self) -> None:
        theme = self.get_theme()
        language = self.get_setting("language")
        with self.conn:
            for table in ("notes_history", "media_positions", "study_manual", "study_log", "test_attempts", "notes", "completed", "courses", "settings"):
                self.conn.execute(f"DELETE FROM {table}")
            self._put_setting("theme", theme)
            if language:
                self._put_setting("language", language)
