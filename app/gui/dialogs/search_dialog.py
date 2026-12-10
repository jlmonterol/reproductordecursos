"""
Función: Ventana "Buscar": busca en el vídeo/audio actual, en el curso abierto o en toda la biblioteca.

- Qué buscar: nombres de vídeos/audios, secciones, apuntes y descripciones (incluida la del curso, info.txt).
- Condición: contiene, no contiene, igual a, diferente de, empieza por.
- Filtros: visto / no visto, con / sin apuntes y fechas (visto o apunte modificado después / antes de un día).
  Sin texto, la búsqueda lista los vídeos/audios que cumplen los filtros.
- "Solo este vídeo/audio" busca únicamente en el que se está reproduciendo (su nombre aparece en la opción).
- Doble clic (o Intro) en un resultado: la ventana principal abre el curso y el vídeo/audio; si el
  resultado está en un apunte con marca de tiempo, el vídeo empieza en ese minuto.

No es modal: puede quedarse abierta mientras se reproduce. La lógica está en app/logic/search.py.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import html
import datetime
from typing import Callable, List

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QComboBox, QLineEdit, QCheckBox,
    QDateEdit, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView, QStyledItemDelegate,
    QStyleOptionViewItem, QStyle, QApplication
)
from PyQt6.QtCore import Qt, pyqtSignal, QSize
from PyQt6.QtGui import QBrush, QColor, QTextDocument, QPalette, QAbstractTextDocumentLayout

from app.data.data_manager import DataManager
from app.logic import search as S
from app.gui.widgets.study_charts import qdate
from app.gui.styles import COMPLETED_GREEN
from app.utils.helpers import format_ms_to_time
from app.utils.i18n import tr

# Caracteres como máximo del nombre del vídeo/audio actual en la opción "Solo este vídeo/audio: ...".
SCOPE_NAME_MAX = 45

# Ajuste donde se recuerdan las últimas opciones de búsqueda.
SEARCH_OPTIONS_SETTING = "search_options"

COL_COURSE, COL_SECTION, COL_MEDIA, COL_KIND, COL_TEXT, COL_DONE = range(6)
RESULT_ROLE = Qt.ItemDataRole.UserRole
MATCH_ROLE = Qt.ItemDataRole.UserRole + 1


# =================================================
# DELEGADO: FRAGMENTO CON LA COINCIDENCIA EN NEGRITA
# =================================================

class SnippetDelegate(QStyledItemDelegate):

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        text, opt.text = opt.text, ""
        style = opt.widget.style() if opt.widget else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        start, length = index.data(MATCH_ROLE) or (-1, 0)
        if start >= 0 and length > 0:
            body = (html.escape(text[:start]) + "<b>" + html.escape(text[start:start + length]) + "</b>"
                    + html.escape(text[start + length:]))
        else:
            body = html.escape(text)
        doc = QTextDocument()
        doc.setDefaultFont(opt.font)
        doc.setDocumentMargin(2)
        doc.setHtml(f"<span style='white-space: pre'>{body}</span>")

        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget)
        ctx = QAbstractTextDocumentLayout.PaintContext()
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        role = QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text
        ctx.palette.setColor(QPalette.ColorRole.Text, opt.palette.color(role))
        painter.save()
        painter.translate(rect.left(), rect.top() + max(0, (rect.height() - doc.size().height()) / 2))
        painter.setClipRect(0, 0, rect.width(), rect.height())
        doc.documentLayout().draw(painter, ctx)
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(size.height(), 22))


# =================================================
# VENTANA BUSCAR
# =================================================

class SearchDialog(QDialog):
    # Se emite con el SearchResult elegido (la ventana principal lo abre).
    result_activated = pyqtSignal(object)

    # 'context()' devuelve el estado actual de la ventana principal:
    # {"course_path", "course_name", "is_audio", "media_rel"} (cadenas vacías si no hay curso o medio).
    def __init__(self, parent, data_manager: DataManager, context: Callable[[], dict]):
        super().__init__(parent)
        self.data_manager = data_manager
        self.context = context
        self.results: List[S.SearchResult] = []

        self.setWindowTitle(tr("Búsqueda"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(1050, 600)
        self._setup_ui()
        self._load_options()
        self.refresh_context()

    # -------------------------------------------------
    # Interfaz
    # -------------------------------------------------

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)

        # Fila 1: texto, condición y botón.
        grid.addWidget(QLabel(tr("Buscar:")), 0, 0)
        self.cmb_operator = QComboBox()
        for op, label in ((S.OP_CONTAINS, tr("Contiene")), (S.OP_NOT_CONTAINS, tr("No contiene")),
                          (S.OP_EQUALS, tr("Igual a")), (S.OP_NOT_EQUALS, tr("Diferente de")),
                          (S.OP_STARTS, tr("Empieza por"))):
            self.cmb_operator.addItem(label, op)
        grid.addWidget(self.cmb_operator, 0, 1)
        self.txt_query = QLineEdit()
        self.txt_query.setPlaceholderText(tr("Texto a buscar (sin texto, se listan los vídeos/audios que cumplen los filtros)"))
        self.txt_query.setClearButtonEnabled(True)
        self.txt_query.returnPressed.connect(self.run_search)
        self.btn_search = QPushButton(tr("Buscar"))
        self.btn_search.setDefault(True)
        self.btn_search.clicked.connect(self.run_search)
        query_row = QHBoxLayout()
        query_row.addWidget(self.txt_query, 1)
        query_row.addWidget(self.btn_search)
        grid.addLayout(query_row, 0, 2)

        # Fila 2: dónde y en qué.
        grid.addWidget(QLabel(tr("Dónde:")), 1, 0)
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem(tr("Solo este vídeo/audio"), S.SCOPE_MEDIA)
        self.cmb_scope.addItem(tr("Curso actual"), S.SCOPE_COURSE)
        self.cmb_scope.addItem(tr("Todos los cursos de la biblioteca"), S.SCOPE_LIBRARY)
        grid.addWidget(self.cmb_scope, 1, 1)
        fields_row = QHBoxLayout()
        fields_row.setSpacing(22)
        fields_row.addWidget(QLabel(tr("En:")))
        self.chk_fields = {}
        for field, label in ((S.FIELD_NAME, tr("Nombres de vídeos/audios")), (S.FIELD_SECTION, tr("Secciones")),
                             (S.FIELD_NOTES, tr("Apuntes")), (S.FIELD_DESCRIPTION, tr("Descripciones"))):
            chk = QCheckBox(label)
            chk.setStyleSheet("QCheckBox { spacing: 7px; }")
            chk.setChecked(True)
            self.chk_fields[field] = chk
            fields_row.addWidget(chk)
        self.chk_fields[S.FIELD_DESCRIPTION].setToolTip(
            tr("La descripción de cada vídeo/audio (su .txt) y la información del curso (info.txt)."))
        fields_row.addStretch()
        grid.addLayout(fields_row, 1, 2)

        # Fila 3: filtros.
        grid.addWidget(QLabel(tr("Filtros:")), 2, 0)
        self.cmb_status = QComboBox()
        self.cmb_status.addItem(tr("Vistos y no vistos"), S.STATUS_ANY)
        self.cmb_status.addItem(tr("Solo vistos"), S.STATUS_DONE)
        self.cmb_status.addItem(tr("Solo no vistos"), S.STATUS_PENDING)
        grid.addWidget(self.cmb_status, 2, 1)
        self.cmb_notes = QComboBox()
        self.cmb_notes.addItem(tr("Con o sin apuntes"), S.NOTES_ANY)
        self.cmb_notes.addItem(tr("Con apuntes"), S.NOTES_WITH)
        self.cmb_notes.addItem(tr("Sin apuntes"), S.NOTES_WITHOUT)
        filters_row = QHBoxLayout()
        filters_row.addWidget(self.cmb_notes)
        self.cmb_date = QComboBox()
        self.cmb_date.addItem(tr("Cualquier fecha"), S.DATE_ANY)
        self.cmb_date.addItem(tr("Visto después del"), S.DATE_DONE_AFTER)
        self.cmb_date.addItem(tr("Visto antes del"), S.DATE_DONE_BEFORE)
        self.cmb_date.addItem(tr("Apunte modificado después del"), S.DATE_NOTE_AFTER)
        self.cmb_date.addItem(tr("Apunte modificado antes del"), S.DATE_NOTE_BEFORE)
        self.cmb_date.currentIndexChanged.connect(self._update_date_enabled)
        filters_row.addWidget(self.cmb_date)
        self.date_edit = QDateEdit(qdate(datetime.date.today()))
        self.date_edit.setCalendarPopup(True)
        filters_row.addWidget(self.date_edit)
        self.btn_clear = QPushButton(tr("Quitar filtros"))
        self.btn_clear.clicked.connect(self.clear_filters)
        filters_row.addStretch()
        filters_row.addWidget(self.btn_clear)
        grid.addLayout(filters_row, 2, 2)
        grid.setColumnStretch(2, 1)
        layout.addLayout(grid)

        # Resultados.
        self.lbl_count = QLabel()
        layout.addWidget(self.lbl_count)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([tr("Curso"), tr("Sección"), tr("Vídeo/audio"), tr("Encontrado en"),
                                              tr("Texto"), tr("Visto")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setWordWrap(False)
        self.table.setItemDelegateForColumn(COL_TEXT, SnippetDelegate(self.table))
        header = self.table.horizontalHeader()
        for col in (COL_COURSE, COL_SECTION, COL_MEDIA):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_KIND, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_TEXT, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_DONE, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setColumnWidth(COL_COURSE, 170)
        self.table.setColumnWidth(COL_SECTION, 170)
        self.table.setColumnWidth(COL_MEDIA, 220)
        self.table.itemActivated.connect(lambda *_: self.open_selected())
        self.table.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        hint = QLabel(tr("Doble clic en un resultado para abrirlo. Si está en un apunte con marca de tiempo, "
                         "el vídeo empieza en ese minuto."))
        hint.setStyleSheet("color: gray;")
        buttons.addWidget(hint, 1)
        self.btn_open = QPushButton(tr("Abrir"))
        self.btn_open.clicked.connect(self.open_selected)
        btn_close = QPushButton(tr("Cerrar"))
        btn_close.clicked.connect(self.close)
        buttons.addWidget(self.btn_open)
        buttons.addWidget(btn_close)
        layout.addLayout(buttons)

        for w in (self.btn_search, self.btn_clear, self.btn_open, btn_close):
            w.setCursor(Qt.CursorShape.PointingHandCursor)
        self._update_date_enabled()
        self._update_buttons()

    def _update_date_enabled(self):
        self.date_edit.setEnabled(self.cmb_date.currentData() != S.DATE_ANY)

    def _update_buttons(self):
        self.btn_open.setEnabled(self._selected_result() is not None)

    def clear_filters(self):
        for combo in (self.cmb_status, self.cmb_notes, self.cmb_date):
            combo.setCurrentIndex(0)

    # Activa o desactiva los ámbitos según haya curso y medio abiertos (se llama al mostrar la ventana).
    def refresh_context(self):
        ctx = self.context()
        model = self.cmb_scope.model()
        model.item(0).setEnabled(bool(ctx.get("media_rel")))
        # La opción muestra el nombre del vídeo/audio actual para que quede claro que solo busca en él.
        name = ctx.get("media_name", "")
        if len(name) > SCOPE_NAME_MAX:
            name = name[:SCOPE_NAME_MAX - 1] + "…"
        self.cmb_scope.setItemText(0, tr("Solo este vídeo/audio: {name}", name=name) if name else tr("Solo este vídeo/audio"))
        self.cmb_scope.setItemData(0, ctx.get("media_name", ""), Qt.ItemDataRole.ToolTipRole)
        model.item(1).setEnabled(bool(ctx.get("course_path")))
        if not model.item(self.cmb_scope.currentIndex()).isEnabled():
            self.cmb_scope.setCurrentIndex(1 if ctx.get("course_path") else 2)

    # -------------------------------------------------
    # Opciones recordadas
    # -------------------------------------------------

    def _set_combo(self, combo: QComboBox, value):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _load_options(self):
        saved = self.data_manager.get_setting(SEARCH_OPTIONS_SETTING, {}) or {}
        self._set_combo(self.cmb_operator, saved.get("operator", S.OP_CONTAINS))
        self._set_combo(self.cmb_scope, saved.get("scope", S.SCOPE_COURSE))
        fields = set(saved.get("fields", S.FIELDS))
        for field, chk in self.chk_fields.items():
            chk.setChecked(field in fields)

    def _save_options(self, query: S.SearchQuery):
        self.data_manager.set_setting(SEARCH_OPTIONS_SETTING, {
            "operator": query.operator, "scope": query.scope, "fields": sorted(query.fields)})

    # -------------------------------------------------
    # Búsqueda
    # -------------------------------------------------

    def build_query(self) -> S.SearchQuery:
        date_mode = self.cmb_date.currentData()
        return S.SearchQuery(
            text=self.txt_query.text(), operator=self.cmb_operator.currentData(),
            fields={f for f, chk in self.chk_fields.items() if chk.isChecked()},
            scope=self.cmb_scope.currentData(), status=self.cmb_status.currentData(),
            notes=self.cmb_notes.currentData(), date_mode=date_mode,
            date=self.date_edit.date().toString("yyyy-MM-dd") if date_mode != S.DATE_ANY else "")

    def _targets(self, query: S.SearchQuery) -> List[S.CourseTarget]:
        ctx = self.context()
        if query.scope == S.SCOPE_LIBRARY:
            return [S.CourseTarget(c["path"], c["name"], c["is_audio"]) for c in self.data_manager.get_library_courses()]
        if not ctx.get("course_path"):
            return []
        target = S.CourseTarget(ctx["course_path"], ctx.get("course_name", ""), bool(ctx.get("is_audio")))
        if query.scope == S.SCOPE_MEDIA:
            if not ctx.get("media_rel"):
                return []
            target.only_media = ctx["media_rel"]
        return [target]

    def run_search(self):
        self.refresh_context()
        query = self.build_query()
        if not query.fields and query.text.strip():
            self.lbl_count.setText(tr("Elige al menos dónde buscar: nombres, secciones, apuntes o descripciones."))
            return
        self._save_options(query)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.results, cut = S.search(query, self._targets(query), self.data_manager.get_search_data)
        finally:
            QApplication.restoreOverrideCursor()
        self._fill_table(query)
        if cut:
            self.lbl_count.setText(tr("Se muestran los primeros {n} resultados. Afina la búsqueda para ver el resto.",
                                      n=S.MAX_RESULTS))
        else:
            if self.results:
                self.lbl_count.setText(tr("{n} resultado(s).", n=len(self.results)))
            elif query.scope == S.SCOPE_MEDIA:
                self.lbl_count.setText(tr("No se encontró nada en el vídeo/audio actual. Para buscar en todos los "
                                          "vídeos/audios del curso, elige «Curso actual» en «Dónde»."))
            else:
                self.lbl_count.setText(tr("No se encontró nada con esas condiciones."))

    def _kind_label(self, result: S.SearchResult) -> str:
        if result.kind == S.KIND_NOTES and result.time_ms is not None:
            return tr("Apunte (en {time})", time=format_ms_to_time(result.time_ms))
        return {
            S.KIND_MEDIA: tr("Vídeo/audio"), S.KIND_NAME: tr("Nombre"), S.KIND_SECTION: tr("Sección"),
            S.KIND_NOTES: tr("Apunte"), S.KIND_DESCRIPTION: tr("Descripción"),
            S.KIND_COURSE_INFO: tr("Información del curso"),
        }.get(result.kind, "")

    def _fill_table(self, query: S.SearchQuery):
        self.table.setRowCount(0)
        self.table.setColumnHidden(COL_COURSE, query.scope != S.SCOPE_LIBRARY)
        self.table.setColumnHidden(COL_TEXT, not query.text.strip())
        missing = QColor("#888888")
        for r in self.results:
            row = self.table.rowCount()
            self.table.insertRow(row)
            media = r.name if r.kind not in (S.KIND_SECTION, S.KIND_COURSE_INFO) else ""
            values = {COL_COURSE: r.course_name, COL_SECTION: r.section, COL_MEDIA: media,
                      COL_KIND: self._kind_label(r), COL_TEXT: r.snippet,
                      COL_DONE: "✔" if r.done and media else ""}
            for col, value in values.items():
                item = QTableWidgetItem(value)
                if col == COL_DONE:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    item.setForeground(QBrush(QColor(COMPLETED_GREEN)))
                elif not r.available:
                    item.setForeground(QBrush(missing))
                    item.setToolTip(tr("No disponible en este equipo"))
                elif col in (COL_TEXT, COL_MEDIA, COL_SECTION):
                    item.setToolTip(value)
                self.table.setItem(row, col, item)
            self.table.item(row, 0).setData(RESULT_ROLE, row)
            self.table.item(row, COL_TEXT).setData(MATCH_ROLE, (r.match_start, r.match_length))
        if self.results:
            self.table.selectRow(0)
        self._update_buttons()

    def _selected_result(self):
        row = self.table.currentRow()
        if row < 0 or not self.table.selectedItems():
            return None
        index = self.table.item(row, 0).data(RESULT_ROLE)
        return self.results[index] if index is not None and index < len(self.results) else None

    def open_selected(self):
        result = self._selected_result()
        if result is not None:
            self.result_activated.emit(result)

    def show_and_focus(self):
        self.refresh_context()
        self.show()
        self.raise_()
        self.activateWindow()
        self.txt_query.setFocus()
        self.txt_query.selectAll()
