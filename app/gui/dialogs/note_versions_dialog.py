"""
Función: Ventana "Versiones anteriores" del apunte abierto.

Lista las versiones guardadas (de la más reciente a la más antigua) con su fecha y el comienzo
del texto; al elegir una se ve completa a la derecha y se puede restaurar. Restaurar no pierde
nada: el apunte actual se guarda antes como otra versión (lo hace la ventana principal).

Las versiones las guarda DataManager.set_notes(): el primer guardado tras abrir el vídeo/audio,
los borrados grandes y, mientras se escribe, como mucho una cada 10 minutos (se conservan 10).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import datetime
from typing import List, Dict, Any, Optional

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem, QTextBrowser, QSplitter
)
from PyQt6.QtCore import Qt

from app.gui.dialogs.message_dialogs import ask_confirmation
from app.gui.widgets.study_charts import locale
from app.utils.notes_format import note_to_html, note_to_plain_text
from app.utils.i18n import tr


def _date_text(iso: str) -> str:
    try:
        moment = datetime.datetime.fromisoformat(iso)
    except ValueError:
        return iso
    return locale().toString(moment.date(), "d MMM yyyy") + moment.strftime("  %H:%M")


class NoteVersionsDialog(QDialog):

    def __init__(self, parent, versions: List[Dict[str, Any]], dark_mode: bool = False):
        super().__init__(parent)
        self.versions = versions
        # Contenido elegido para restaurar (None si se cierra sin restaurar).
        self.selected_content: Optional[str] = None

        self.setWindowTitle(tr("Versiones anteriores del apunte"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(820, 480)

        layout = QVBoxLayout(self)
        hint = QLabel(tr("Se guarda una versión al empezar a cambiar el apunte de un vídeo/audio, al borrar gran parte "
                         "de él y, mientras escribes, como mucho una cada 10 minutos. Se conservan las 10 últimas."))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setSpacing(2)
        for version in versions:
            preview = " ".join(note_to_plain_text(version["content"]).split())
            preview = preview[:60] + ("…" if len(preview) > 60 else "")
            item = QListWidgetItem(f"{_date_text(version['saved_at'])}\n{preview or tr('(vacío)')}")
            item.setData(Qt.ItemDataRole.UserRole, version["content"])
            self.list.addItem(item)
        self.list.currentItemChanged.connect(self._show_selected)
        self.list.itemDoubleClicked.connect(lambda *_: self._restore())
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        splitter.addWidget(self.list)
        splitter.addWidget(self.preview)
        splitter.setSizes([300, 520])
        layout.addWidget(splitter, 1)

        if not versions:
            self.preview.setPlainText(tr("Este apunte todavía no tiene versiones anteriores."))

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.btn_restore = QPushButton(tr("Restaurar esta versión"))
        self.btn_restore.clicked.connect(self._restore)
        self.btn_restore.setEnabled(False)
        btn_close = QPushButton(tr("Cerrar"))
        btn_close.clicked.connect(self.reject)
        for b in (self.btn_restore, btn_close):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        layout.addLayout(buttons)

        if versions:
            self.list.setCurrentRow(0)

    def _show_selected(self, item, _previous=None):
        self.btn_restore.setEnabled(item is not None)
        self.preview.setHtml(note_to_html(item.data(Qt.ItemDataRole.UserRole)) if item else "")

    def _restore(self):
        item = self.list.currentItem()
        if item is None:
            return
        if ask_confirmation(self, tr("Restaurar versión"),
                            tr("¿Sustituir el apunte actual por esta versión?\n\n"
                               "El apunte actual se guardará antes como otra versión, así que podrás recuperarlo.")):
            self.selected_content = item.data(Qt.ItemDataRole.UserRole)
            self.accept()
