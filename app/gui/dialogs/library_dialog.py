"""
Función: Biblioteca de cursos.

Muestra todos los cursos conocidos (los encontrados al escanear las carpetas raíz y los
abiertos alguna vez) con su progreso, y permite abrir uno con doble clic. Los cursos se
recuerdan en la base de datos, así que no hay que volver a buscarlos cada vez.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QTreeWidget,
    QTreeWidgetItem, QHeaderView, QFileDialog, QProgressDialog, QApplication, QLabel,
    QAbstractItemView
)
from PyQt6.QtCore import Qt

from app.data.data_manager import DataManager
from app.logic.library import scan_library, summarize_course
from app.gui.widgets.progress_delegate import ProgressDelegate, PROGRESS_ROLE
from app.gui.dialogs.message_dialogs import show_info, ask_confirmation
from app.gui.dialogs.course_settings_dialog import CourseSettingsDialog
from app.utils.helpers import natural_sort_key
from app.utils.i18n import tr

# Ajuste donde se guardan las carpetas raíz escaneadas (para "Reescanear").
LIBRARY_ROOTS_SETTING = "library_roots"

COL_NAME, COL_PROGRESS, COL_SUBJECT, COL_TYPE, COL_PATH = range(5)
COLUMN_COUNT = 5


class _ScanCancelled(Exception):
    pass


# Ítem que ordena por número (progreso) o por orden natural (nombre) al pulsar la cabecera.
class _CourseItem(QTreeWidgetItem):
    def __lt__(self, other):
        col = self.treeWidget().sortColumn() if self.treeWidget() else COL_NAME
        if col == COL_PROGRESS:
            return (self.data(COL_PROGRESS, Qt.ItemDataRole.UserRole) or 0) < \
                   (other.data(COL_PROGRESS, Qt.ItemDataRole.UserRole) or 0)
        return natural_sort_key(self.text(col)) < natural_sort_key(other.text(col))


# =================================================
# CLASE LIBRARYDIALOG
# =================================================

class LibraryDialog(QDialog):

    def __init__(self, parent, data_manager: DataManager, current_course: str = ""):
        super().__init__(parent)
        self.data_manager = data_manager
        self.current_course = os.path.abspath(current_course) if current_course else ""
        # Ruta del curso elegido (y si es de audio) cuando el diálogo se acepta.
        self.selected_path = ""
        self.selected_is_audio = False
        # True si se eligió "Continuar" (abrir el curso y seguir con el último vídeo/audio).
        self.continue_requested = False
        # True si se reescaneó: la ventana principal actualiza entonces el curso abierto.
        self.rescanned = False

        self.setWindowTitle(tr("Biblioteca de cursos"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(860, 520)
        self._setup_ui()
        self._reload()

    # =================================================
    # INTERFAZ
    # =================================================

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        self.txt_filter = QLineEdit()
        self.txt_filter.setPlaceholderText(tr("Buscar curso por nombre, temática o ubicación..."))
        self.txt_filter.setClearButtonEnabled(True)
        self.txt_filter.textChanged.connect(self._apply_filter)
        layout.addWidget(self.txt_filter)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(COLUMN_COUNT)
        self.tree.setHeaderLabels([tr("Curso"), tr("Progreso"), tr("Temática"), tr("Tipo"), tr("Ubicación")])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setItemDelegate(ProgressDelegate(self.tree))
        self.tree.setSortingEnabled(True)
        header = self.tree.header()
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_PATH, QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(COL_NAME, 280)
        self.tree.setColumnWidth(COL_PROGRESS, 170)
        self.tree.setColumnWidth(COL_SUBJECT, 110)
        self.tree.setColumnWidth(COL_TYPE, 60)
        self.tree.itemDoubleClicked.connect(lambda *_: self._open_selected())
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.tree, 1)

        self.lbl_summary = QLabel("")
        self.lbl_summary.setStyleSheet("color: gray;")
        layout.addWidget(self.lbl_summary)

        buttons = QHBoxLayout()
        btn_add_root = QPushButton(tr("Añadir carpeta de cursos..."))
        btn_add_root.setToolTip(tr("Elige una carpeta que contenga varios cursos; se buscarán todos los que haya dentro."))
        btn_add_root.clicked.connect(self._add_root)
        btn_add_course = QPushButton(tr("Añadir curso..."))
        btn_add_course.setToolTip(tr("Elige directamente la carpeta raíz de un curso."))
        btn_add_course.clicked.connect(self._add_course)
        self.btn_rescan = QPushButton(tr("Reescanear"))
        self.btn_rescan.setToolTip(tr("Actualiza todos los cursos de la biblioteca (capítulos, vídeos y audios añadidos o quitados)\n"
                                      "y busca cursos nuevos en las carpetas de cursos añadidas."))
        self.btn_rescan.clicked.connect(self._rescan)
        self.btn_settings = QPushButton(tr("Configurar..."))
        self.btn_settings.setToolTip(tr("Temática, aplicación para prácticas y carpetas propias del curso seleccionado."))
        self.btn_settings.clicked.connect(self._configure_selected)
        self.btn_remove = QPushButton(tr("Quitar"))
        self.btn_remove.setToolTip(tr("Quita el curso de la biblioteca. No borra archivos ni tu progreso."))
        self.btn_remove.clicked.connect(self._remove_selected)
        self.btn_continue = QPushButton(tr("Continuar"))
        self.btn_continue.setToolTip(tr("Abre el curso y sigue con el último vídeo/audio que reprodujiste."))
        self.btn_continue.clicked.connect(self._continue_selected)
        self.btn_open = QPushButton(tr("Abrir"))
        self.btn_open.setDefault(True)
        self.btn_open.clicked.connect(self._open_selected)
        btn_close = QPushButton(tr("Cerrar"))
        btn_close.clicked.connect(self.reject)

        for b in (btn_add_root, btn_add_course, self.btn_rescan, self.btn_settings, self.btn_remove):
            buttons.addWidget(b)
        buttons.addStretch()
        buttons.addWidget(self.btn_continue)
        buttons.addWidget(self.btn_open)
        buttons.addWidget(btn_close)
        for b in (btn_add_root, btn_add_course, self.btn_rescan, self.btn_settings, self.btn_remove, self.btn_continue, self.btn_open, btn_close):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addLayout(buttons)

    # =================================================
    # CARGA DE LA LISTA
    # =================================================

    def _reload(self, select_path: str = ""):
        select_path = select_path or self.current_course
        self.tree.setSortingEnabled(False)
        self.tree.clear()
        courses = self.data_manager.get_library_courses()
        to_select = None

        for c in courses:
            item = _CourseItem(self.tree)
            item.setText(COL_NAME, c["name"])
            item.setText(COL_TYPE, tr("Audio") if c["is_audio"] else tr("Vídeo"))
            item.setText(COL_SUBJECT, c.get("subject", ""))
            item.setText(COL_PATH, c["path"])
            item.setToolTip(COL_PATH, c["path"])
            item.setData(COL_NAME, Qt.ItemDataRole.UserRole, c)

            total, done = c["total_media"], min(c["done"], c["total_media"])
            if total:
                pct = round(100 * done / total)
                item.setText(COL_PROGRESS, f"{done}/{total}  ({pct} %)")  # Solo números: no necesita traducción.
                item.setData(COL_PROGRESS, PROGRESS_ROLE, (done, total))
                item.setData(COL_PROGRESS, Qt.ItemDataRole.UserRole, done / total)
                item.setToolTip(COL_PROGRESS, ProgressDelegate.tooltip_for(done, total))
            chapters = c["structure"].get("chapters", [])
            if chapters:
                item.setToolTip(COL_NAME, tr("{n} capítulos", n=len(chapters)) + "\n" +
                                "\n".join(f"• {ch['name']} ({ch['media']})" for ch in chapters[:25]) +
                                ("\n..." if len(chapters) > 25 else ""))

            if not c["exists"]:
                # La carpeta ya no está (disco desconectado, movida...): se muestra en gris.
                font = item.font(COL_NAME)
                font.setItalic(True)
                for col in range(COLUMN_COUNT):
                    item.setForeground(col, Qt.GlobalColor.gray)
                    item.setFont(col, font)
                item.setToolTip(COL_NAME, tr("No se encuentra la carpeta (¿disco desconectado o curso movido?)"))

            if select_path and os.path.normcase(c["path"]) == os.path.normcase(select_path):
                to_select = item

        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(COL_NAME, Qt.SortOrder.AscendingOrder)
        if to_select:
            self.tree.setCurrentItem(to_select)
            self.tree.scrollToItem(to_select)
        elif self.tree.topLevelItemCount():
            self.tree.setCurrentItem(self.tree.topLevelItem(0))

        n = len(courses)
        self.lbl_summary.setText(
            (tr("1 curso en la biblioteca.") if n == 1 else tr("{n} cursos en la biblioteca.", n=n)) if n else
            tr("La biblioteca está vacía. Usa «Añadir carpeta de cursos...» para buscar todos los cursos de una carpeta."))
        self.btn_rescan.setEnabled(any(c["exists"] for c in courses)
                                   or bool(self.data_manager.get_setting(LIBRARY_ROOTS_SETTING, [])))
        self._apply_filter(self.txt_filter.text())
        self._update_buttons()

    def _apply_filter(self, text: str):
        text = text.strip().casefold()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            visible = not text or any(text in item.text(col).casefold() for col in (COL_NAME, COL_SUBJECT, COL_PATH))
            item.setHidden(not visible)

    def _selected_course(self):
        item = self.tree.currentItem()
        if not item or item.isHidden():
            return None
        return item.data(COL_NAME, Qt.ItemDataRole.UserRole)

    def _update_buttons(self):
        course = self._selected_course()
        self.btn_open.setEnabled(bool(course and course["exists"]))
        last = self.data_manager.get_last_media(course["path"]) if course and course["exists"] else None
        self.btn_continue.setEnabled(bool(last))
        self.btn_continue.setToolTip(
            tr("Sigue con: {name}", name=os.path.splitext(os.path.basename(last["rel_path"]))[0]) if last
            else tr("Abre el curso y sigue con el último vídeo/audio que reprodujiste."))
        self.btn_remove.setEnabled(course is not None)
        self.btn_settings.setEnabled(bool(course and course["exists"]))

    # =================================================
    # ACCIONES
    # =================================================

    def _open_selected(self):
        course = self._selected_course()
        if not course or not course["exists"]:
            return
        self.selected_path = course["path"]
        self.selected_is_audio = course["is_audio"]
        self.accept()

    def _continue_selected(self):
        self.continue_requested = True
        self._open_selected()

    def _configure_selected(self):
        course = self._selected_course()
        if course and course["exists"]:
            if CourseSettingsDialog(self, self.data_manager, course["path"], course["name"]).exec():
                self._reload(course["path"])

    def _remove_selected(self):
        course = self._selected_course()
        if not course:
            return
        if ask_confirmation(self, tr("Quitar de la biblioteca"),
                            tr("¿Quitar «{name}» de la biblioteca?\n\n"
                               "No se borra ningún archivo ni tu progreso; podrás volver a añadirlo.", name=course['name'])):
            self.data_manager.remove_library_course(course["path"])
            self._reload()

    def _add_course(self):
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar la carpeta raíz del curso"),
                                                self.data_manager.get_last_open_dir())
        if not path:
            return
        summary = summarize_course(path)
        if not summary:
            show_info(self, tr("Sin vídeos ni audios"),
                      tr("No se encontraron vídeos ni audios en esa carpeta ni en sus subcarpetas inmediatas."))
            return
        self._store(summary)
        self._reload(summary["path"])

    def _add_root(self):
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar la carpeta que contiene tus cursos"),
                                                self.data_manager.get_last_open_dir())
        if not path:
            return
        roots = self.data_manager.get_setting(LIBRARY_ROOTS_SETTING, [])
        path = os.path.abspath(path)
        if path not in roots:
            roots.append(path)
            self.data_manager.set_setting(LIBRARY_ROOTS_SETTING, roots)
        found = self._scan([path])
        if found is not None:
            show_info(self, tr("Biblioteca actualizada"),
                      tr("Se encontraron {n} cursos en:\n{path}", n=len(found), path=path))
            self._reload(found[0]["path"] if found else "")

    # Busca en las carpetas de cursos y, además, actualiza los cursos añadidos o abiertos sueltos.
    def _rescan(self):
        selected = self._selected_course()
        roots = [r for r in self.data_manager.get_setting(LIBRARY_ROOTS_SETTING, []) if os.path.isdir(r)]
        courses = [c["path"] for c in self.data_manager.get_library_courses() if c["exists"]]
        found = self._scan(roots, courses)
        if found is None:
            return
        self.rescanned = True
        self._reload(selected["path"] if selected else "")
        self.lbl_summary.setText(self.lbl_summary.text() + "  " + tr("Reescaneo terminado. Cursos actualizados: {n}.", n=len(found)))

    # Escanea las raíces y los cursos sueltos ('courses') que no estén en ellas, mostrando una ventana de progreso que
    # permite cancelar. Devuelve los cursos o None si se canceló.
    def _scan(self, roots, courses=()):
        progress = QProgressDialog(tr("Buscando cursos..."), tr("Cancelar"), 0, 0, self)
        progress.setWindowTitle(tr("Biblioteca de cursos"))
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(300)

        def on_progress(folder):
            progress.setLabelText(tr("Buscando cursos...") + "\n" + folder)
            QApplication.processEvents()
            if progress.wasCanceled():
                raise _ScanCancelled()

        found = []
        try:
            for root in roots:
                found.extend(scan_library(root, on_progress=on_progress))
            done = {os.path.normcase(c["path"]) for c in found}
            for path in courses:
                if os.path.normcase(path) not in done:
                    on_progress(path)
                    summary = summarize_course(path)
                    if summary:
                        found.append(summary)
        except _ScanCancelled:
            progress.close()
            return None
        progress.close()

        for summary in found:
            self._store(summary)
        return found

    def _store(self, summary):
        self.data_manager.upsert_library_course(summary["path"], summary["name"], summary["is_audio"],
                                                summary["total_media"], summary["structure"])
