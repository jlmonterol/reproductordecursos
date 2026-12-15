"""
Función: Ventanas de la copia de seguridad (exportar e importar los datos del usuario).

- export_user_data(): pregunta dónde guardar el archivo .rcbackup y lo crea.
- ImportDialog: muestra qué contiene una copia y en qué carpetas estaban los cursos; si en
  este equipo están en otro sitio, permite elegir la nueva carpeta antes de importar.
  Importar REEMPLAZA los datos actuales, así que antes se guarda una copia automática.

La lógica (crear, leer y reasignar rutas) está en app/logic/backup.py.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import shutil
import datetime

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QFileDialog
)
from PyQt6.QtCore import Qt, QStandardPaths
from PyQt6.QtGui import QBrush, QColor

from app.data.data_manager import DataManager
from app.logic import backup
from app.logic.study_stats import format_duration
from app.gui.dialogs.message_dialogs import show_info, ask_confirmation
from app.gui.styles import COMPLETED_GREEN
from app.utils.i18n import tr

# Carpeta (dentro de los datos de la aplicación) donde se guarda la copia automática antes de importar.
AUTO_BACKUP_FOLDER = "copias"

COL_SOURCE, COL_TARGET, COL_STATUS = range(3)


def _documents_dir() -> str:
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or os.path.expanduser("~")


def _summary_text(manifest: dict) -> str:
    s = manifest.get("summary", {})
    return tr("{courses} cursos · {done} vistos · {notes} apuntes · {tests} cuestionarios · {time} de estudio",
              courses=s.get("courses", 0), done=s.get("completed", 0), notes=s.get("notes", 0),
              tests=s.get("tests", 0), time=format_duration(s.get("study_seconds", 0)))


# =================================================
# EXPORTAR
# =================================================

# Pregunta dónde guardar la copia y la crea. Devuelve la ruta del archivo o "" si se cancela o falla.
def export_user_data(parent, data_manager: DataManager) -> str:
    suggested = os.path.join(_documents_dir(), backup.default_backup_name())
    path, _ = QFileDialog.getSaveFileName(parent, tr("Guardar copia de seguridad"), suggested,
                                          tr("Copia del Reproductor de Cursos (*{ext})", ext=backup.BACKUP_EXTENSION))
    if not path:
        return ""
    if not path.lower().endswith(backup.BACKUP_EXTENSION):
        path += backup.BACKUP_EXTENSION
    try:
        manifest = backup.export_backup(data_manager.snapshot_to, path)
    except (OSError, backup.BackupError) as e:
        show_info(parent, tr("Copia de seguridad"), tr("No se pudo crear la copia:\n{error}", error=e))
        return ""
    show_info(parent, tr("Copia de seguridad"),
              tr("Copia guardada en:\n{path}\n\nContiene: {summary}.\n\n"
                 "Para llevar tus datos a otro equipo, copia este archivo y usa «Importar datos...» en Opciones.",
                 path=path, summary=_summary_text(manifest)))
    return path


# Copia automática de los datos actuales antes de importar (por si hay que volver atrás). Devuelve su ruta.
def auto_backup(data_manager: DataManager) -> str:
    folder = os.path.join(data_manager.app_data_dir, AUTO_BACKUP_FOLDER)
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(folder, f"antes_de_importar_{stamp}{backup.BACKUP_EXTENSION}")
    backup.export_backup(data_manager.snapshot_to, path)
    return path


# =================================================
# IMPORTAR
# =================================================

class ImportDialog(QDialog):

    def __init__(self, parent, data_manager: DataManager, backup_path: str, manifest: dict):
        super().__init__(parent)
        self.data_manager = data_manager
        self.backup_path = backup_path
        self.manifest = manifest
        self.folders = backup.suggest_folders(manifest.get("folders", []))
        # Ruta de la copia automática hecha antes de importar (para informar al usuario).
        self.safety_copy = ""

        self.setWindowTitle(tr("Importar datos"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(820, 420)
        self._setup_ui()
        self._fill_table()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        created = str(self.manifest.get("created", "")).replace("T", " ")
        origin = {"win32": "Windows", "linux": "Linux", "darwin": "macOS"}.get(self.manifest.get("platform"), "?")
        info = QLabel(tr("<b>Copia del {date}</b> (equipo {system})<br>{summary}",
                         date=created, system=origin, summary=_summary_text(self.manifest)))
        info.setWordWrap(True)
        layout.addWidget(info)

        hint = QLabel(tr("Carpetas donde estaban tus cursos. Si en este equipo están en otro sitio, "
                         "pulsa «Cambiar carpeta...» y elige dónde están ahora."))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Carpeta en la copia"), tr("Carpeta en este equipo"), tr("Estado")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_SOURCE, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_TARGET, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda *_: self._change_folder())
        layout.addWidget(self.table, 1)

        warning = QLabel(tr("⚠ Importar <b>reemplaza</b> tus datos actuales de este equipo (progreso, apuntes, cuestionarios, "
                            "tiempo de estudio y configuración). Antes se guarda automáticamente una copia de ellos."))
        warning.setWordWrap(True)
        warning.setStyleSheet("color: #cc7700;")
        layout.addWidget(warning)

        buttons = QHBoxLayout()
        self.btn_change = QPushButton(tr("Cambiar carpeta..."))
        self.btn_change.clicked.connect(self._change_folder)
        buttons.addWidget(self.btn_change)
        buttons.addStretch()
        self.btn_import = QPushButton(tr("Importar"))
        self.btn_import.setDefault(True)
        self.btn_import.clicked.connect(self._import)
        btn_cancel = QPushButton(tr("Cancelar"))
        btn_cancel.clicked.connect(self.reject)
        for b in (self.btn_change, self.btn_import, btn_cancel):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        buttons.addWidget(self.btn_import)
        buttons.addWidget(btn_cancel)
        layout.addLayout(buttons)

    def _fill_table(self):
        row_selected = max(0, self.table.currentRow())
        self.table.setRowCount(0)
        for source, target in self.folders.items():
            row = self.table.rowCount()
            self.table.insertRow(row)
            item = QTableWidgetItem(source)
            item.setData(Qt.ItemDataRole.UserRole, source)
            self.table.setItem(row, COL_SOURCE, item)
            self.table.setItem(row, COL_TARGET, QTableWidgetItem(target or "—"))
            status = QTableWidgetItem(tr("✔ Encontrada") if target else tr("✘ No encontrada"))
            status.setForeground(QBrush(QColor(COMPLETED_GREEN if target else "#d64545")))
            self.table.setItem(row, COL_STATUS, status)
        if self.table.rowCount():
            self.table.selectRow(min(row_selected, self.table.rowCount() - 1))
        self.btn_change.setEnabled(self.table.rowCount() > 0)

    def _change_folder(self):
        row = self.table.currentRow()
        if row < 0:
            return
        source = self.table.item(row, COL_SOURCE).data(Qt.ItemDataRole.UserRole)
        start = self.folders.get(source) or _documents_dir()
        folder = QFileDialog.getExistingDirectory(self, tr("¿Dónde están ahora los cursos de «{folder}»?", folder=source), start)
        if folder:
            self.set_folder(source, os.path.normpath(folder))

    def set_folder(self, source: str, target: str):
        self.folders[source] = target
        self._fill_table()

    # Reasignación final: solo las carpetas elegidas o encontradas.
    def mapping(self):
        return [(source, target) for source, target in self.folders.items() if target]

    def _import(self):
        missing = [s for s, t in self.folders.items() if not t]
        text = tr("¿Importar la copia y reemplazar tus datos actuales?")
        if missing:
            text += "\n\n" + tr("Hay {n} carpeta(s) sin encontrar: esos cursos aparecerán en la Biblioteca como no "
                                "disponibles hasta que vuelvas a importar indicando dónde están.", n=len(missing))
        if not ask_confirmation(self, tr("Importar datos"), text):
            return
        if self.run_import():
            self.accept()

    # Importa sin preguntar (lo usan el botón y las pruebas). Devuelve True si todo fue bien.
    def run_import(self) -> bool:
        db_path = ""
        try:
            self.safety_copy = auto_backup(self.data_manager)
            db_path = backup.extract_database(self.backup_path)
            backup.apply_mapping(db_path, self.mapping(), self.manifest.get("sep", os.sep))
            self.data_manager.restore_from(db_path)
            return True
        except backup.BackupError as e:
            reason = (tr("dos carpetas de la copia apuntan al mismo curso en este equipo") if str(e) == "duplicate"
                      else tr("el archivo no es una copia válida o está dañado"))
            show_info(self, tr("Importar datos"), tr("No se pudo importar: {reason}.\n\nTus datos no han cambiado.", reason=reason))
        except OSError as e:
            show_info(self, tr("Importar datos"), tr("No se pudo importar:\n{error}\n\nTus datos no han cambiado.", error=e))
        finally:
            if db_path:
                shutil.rmtree(os.path.dirname(db_path), ignore_errors=True)
        return False


# Pide el archivo de copia y abre la ventana de importación. Devuelve el diálogo aceptado (o None si no se importó).
def import_user_data(parent, data_manager: DataManager):
    path, _ = QFileDialog.getOpenFileName(parent, tr("Abrir copia de seguridad"), _documents_dir(),
                                          tr("Copia del Reproductor de Cursos (*{ext})", ext=backup.BACKUP_EXTENSION))
    if not path:
        return None
    try:
        manifest = backup.read_manifest(path)
    except backup.BackupError:
        show_info(parent, tr("Importar datos"), tr("El archivo elegido no es una copia válida del Reproductor de Cursos."))
        return None
    dlg = ImportDialog(parent, data_manager, path, manifest)
    return dlg if dlg.exec() == QDialog.DialogCode.Accepted else None
