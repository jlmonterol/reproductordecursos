"""
Función: Copia de seguridad y traslado de los datos del usuario a otro equipo.

Una copia es un archivo .rcbackup (un ZIP) con:
- user_data.db: la base de datos completa (progreso, apuntes, cuestionarios, tiempo de estudio,
  metas, biblioteca, configuración...).
- manifest.json: fecha, sistema de origen, carpetas donde estaban los cursos y un resumen.

Al importar en otro equipo los cursos pueden estar en otra carpeta o unidad (o incluso en
otro sistema: Windows <-> Linux). Por eso, antes de cargar la copia, se reasignan las rutas:
cada carpeta de origen se sustituye por la nueva elegida por el usuario y los separadores
de las rutas relativas se adaptan al sistema actual.

Este módulo no tiene interfaz (se prueba solo); las ventanas están en gui/dialogs/backup_dialog.py.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import sys
import json
import shutil
import sqlite3
import zipfile
import datetime
import tempfile
from typing import Dict, List, Optional, Tuple

from app.config import APP_NAME, APP_VERSION

BACKUP_EXTENSION = ".rcbackup"
BACKUP_FORMAT = 1
DB_ENTRY = "user_data.db"
MANIFEST_ENTRY = "manifest.json"

# Columnas con rutas relativas dentro de cada curso (sus separadores se adaptan al sistema).
_REL_PATH_COLUMNS = (("completed", "rel_path"), ("notes", "rel_path"), ("study_log", "rel_path"),
                     ("media_positions", "rel_path"), ("notes_history", "rel_path"),
                     ("test_attempts", "test_key"))


class BackupError(Exception):
    pass


# =================================================
# EXPORTAR
# =================================================

# Carpetas que contienen los cursos (la carpeta "padre" de cada curso), sin repetir y ordenadas.
def course_folders(course_paths: List[str]) -> List[str]:
    folders = {}
    for path in course_paths:
        parent = _parent(path)
        if parent:
            folders.setdefault(_norm(parent), parent)
    return sorted(folders.values(), key=str.lower)


# Crea la copia en 'dest_path' a partir de una instantánea consistente de la base de datos ('snapshot' la escribe).
def export_backup(snapshot, dest_path: str) -> dict:
    tmp_dir = tempfile.mkdtemp(prefix="rc_backup_")
    try:
        db_path = os.path.join(tmp_dir, DB_ENTRY)
        snapshot(db_path)
        manifest = _build_manifest(db_path)
        tmp_zip = dest_path + ".tmp"
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(db_path, DB_ENTRY)
            zf.writestr(MANIFEST_ENTRY, json.dumps(manifest, ensure_ascii=False, indent=2))
        os.replace(tmp_zip, dest_path)   # Si algo falla a mitad, no queda una copia rota con el nombre final.
        return manifest
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def _build_manifest(db_path: str) -> dict:
    conn = sqlite3.connect(db_path)
    try:
        paths = [r[0] for r in conn.execute("SELECT path FROM courses")]
        count = lambda sql: conn.execute(sql).fetchone()[0]  # noqa: E731
        summary = {
            "courses": count("SELECT COUNT(*) FROM courses WHERE in_library = 1"),
            "completed": count("SELECT COUNT(*) FROM completed"),
            "notes": count("SELECT COUNT(*) FROM notes"),
            "tests": count("SELECT COUNT(*) FROM test_attempts"),
            "study_seconds": (count("SELECT COALESCE(SUM(seconds), 0) FROM study_log")
                              + count("SELECT COALESCE(SUM(seconds), 0) FROM study_manual")),
        }
    finally:
        conn.close()
    return {
        "format": BACKUP_FORMAT, "app": APP_NAME, "version": APP_VERSION,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "platform": sys.platform, "sep": os.sep,
        "folders": course_folders(paths), "summary": summary,
    }


# Nombre sugerido para una copia nueva: "Copia Reproductor de Cursos 2026-12-10.rcbackup".
def default_backup_name() -> str:
    return f"Copia Reproductor de Cursos {datetime.date.today().isoformat()}{BACKUP_EXTENSION}"


# =================================================
# LEER UNA COPIA
# =================================================

def read_manifest(backup_path: str) -> dict:
    try:
        with zipfile.ZipFile(backup_path) as zf:
            names = zf.namelist()
            if DB_ENTRY not in names or MANIFEST_ENTRY not in names:
                raise BackupError("missing")
            manifest = json.loads(zf.read(MANIFEST_ENTRY).decode("utf-8"))
    except (zipfile.BadZipFile, OSError, ValueError, KeyError) as e:
        raise BackupError(str(e)) from e
    if not isinstance(manifest, dict) or manifest.get("format", 0) > BACKUP_FORMAT:
        raise BackupError("format")
    return manifest


# Extrae la base de datos de la copia a una carpeta temporal y comprueba que es válida. Devuelve su ruta.
def extract_database(backup_path: str) -> str:
    tmp_dir = tempfile.mkdtemp(prefix="rc_import_")
    try:
        with zipfile.ZipFile(backup_path) as zf:
            zf.extract(DB_ENTRY, tmp_dir)
        db_path = os.path.join(tmp_dir, DB_ENTRY)
        conn = sqlite3.connect(db_path)
        try:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise BackupError("corrupt")
            conn.execute("SELECT COUNT(*) FROM courses").fetchone()
        finally:
            conn.close()
        return db_path
    except (zipfile.BadZipFile, KeyError, OSError, sqlite3.DatabaseError) as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise BackupError(str(e)) from e


# =================================================
# REASIGNAR RUTAS
# =================================================

def _norm(path: str) -> str:
    return path.replace("\\", "/").rstrip("/").lower()


def _parent(path: str) -> str:
    cut = max(path.rstrip("\\/").rfind("\\"), path.rstrip("\\/").rfind("/"))
    return path[:cut] if cut > 0 else ""


# Cambia el principio de una ruta absoluta según 'mapping' [(carpeta_origen, carpeta_nueva)] y adapta los separadores.
# Las rutas que no empiezan por ninguna carpeta de origen se dejan igual.
def remap_path(path: str, mapping: List[Tuple[str, str]], src_sep: str = os.sep) -> str:
    if not isinstance(path, str) or not path:
        return path
    normalized = _norm(path)
    for old, new in sorted(mapping, key=lambda m: -len(m[0])):   # La carpeta más concreta primero.
        old_norm = _norm(old)
        if normalized == old_norm or normalized.startswith(old_norm + "/"):
            rest = path[len(old.rstrip("\\/")):].lstrip("\\/")
            if not rest:
                return new
            return os.path.join(new, rest.replace(src_sep, os.sep) if src_sep != os.sep else rest)
    return path


def _remap_value(value, mapping, src_sep):
    if isinstance(value, str):
        return remap_path(value, mapping, src_sep)
    if isinstance(value, list):
        return [_remap_value(v, mapping, src_sep) for v in value]
    if isinstance(value, dict):
        return {remap_path(k, mapping, src_sep): _remap_value(v, mapping, src_sep) for k, v in value.items()}
    return value


# Aplica la reasignación sobre la base de datos extraída (antes de cargarla).
# 'mapping': [(carpeta_origen, carpeta_nueva)] solo con las carpetas que cambian; 'src_sep': separador del equipo de origen.
def apply_mapping(db_path: str, mapping: List[Tuple[str, str]], src_sep: str) -> None:
    mapping = [(old, new) for old, new in mapping if old and new and _norm(old) != _norm(new)]
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            # 1. Rutas de los cursos (sin chocar con otra ya existente).
            for cid, path in conn.execute("SELECT id, path FROM courses").fetchall():
                new_path = remap_path(path, mapping, src_sep)
                if new_path != path:
                    conn.execute("UPDATE courses SET path = ? WHERE id = ?", (new_path, cid))

            # 2. Rutas guardadas en la configuración (biblioteca, último curso, fechas objetivo...).
            for key, value in conn.execute("SELECT key, value FROM settings").fetchall():
                try:
                    data = json.loads(value)
                except ValueError:
                    continue
                new_data = _remap_value(data, mapping, src_sep)
                if new_data != data:
                    conn.execute("UPDATE settings SET value = ? WHERE key = ?", (json.dumps(new_data, ensure_ascii=False), key))

            # 3. Rutas relativas dentro de cada curso: separadores del sistema actual.
            if src_sep != os.sep:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                for table, column in _REL_PATH_COLUMNS:
                    if table in tables:
                        conn.execute(f"UPDATE {table} SET {column} = replace({column}, ?, ?)", (src_sep, os.sep))
    except sqlite3.IntegrityError as e:
        raise BackupError("duplicate") from e
    finally:
        conn.close()


# Para cada carpeta de origen: la carpeta que se usará en este equipo (la misma si existe, o None si no se encuentra).
def suggest_folders(folders: List[str]) -> Dict[str, Optional[str]]:
    return {f: (f if os.path.isdir(f) else None) for f in folders}
