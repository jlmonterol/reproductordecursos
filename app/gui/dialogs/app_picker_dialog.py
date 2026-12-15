"""
Función: Ventana "Buscar aplicación".

Muestra las aplicaciones instaladas (las mismas del menú Inicio de Windows o del menú del escritorio
en Linux, con su nombre e icono) para elegir con cuál se abren los ejercicios/prácticas, sin tener
que buscar el ejecutable. En Linux incluye las de Flatpak y Snap. La lógica está en
app/logic/app_catalog.py.

Si se abre desde un curso, las aplicaciones adecuadas para sus ejercicios aparecen arriba, como
"Sugeridas" (ver app/logic/app_suggestions.py).

Devuelve la referencia de la aplicación elegida (selected_reference): "lnk:<ruta>" o "desktop:<id>".

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QStyle,
    QApplication, QFileIconProvider
)
from PyQt6.QtCore import Qt, QSize, QFileInfo
from PyQt6.QtGui import QIcon

from app.logic import app_catalog
from app.logic.app_suggestions import exercise_extensions, suggest_apps
from app.logic.course_layout import name_key
from app.logic.start_menu import WindowsApp
from app.utils.i18n import tr, current_language

REFERENCE_ROLE = Qt.ItemDataRole.UserRole
SEARCH_ROLE = Qt.ItemDataRole.UserRole + 1
HEADER_ROLE = Qt.ItemDataRole.UserRole + 2     # True en los títulos de sección, que no se pueden elegir.
ICON_SIZE = 32


# Icono de una aplicación. En Windows, el del propio ejecutable; en Linux, el archivo del tema 'hicolor'
# o el icono del tema del escritorio. Si no hay ninguno, uno genérico.
def _app_icon(app, provider: QFileIconProvider, fallback: QIcon) -> QIcon:
    if isinstance(app, WindowsApp):
        icon = provider.icon(QFileInfo(app.target))
        return fallback if icon.isNull() else icon
    icon_name = app.icon
    path = app_catalog.icon_file(icon_name)
    if path:
        return QIcon(path)
    if icon_name and QIcon.hasThemeIcon(icon_name):
        return QIcon.fromTheme(icon_name)
    return fallback


class AppPickerDialog(QDialog):

    # 'course_path' y 'prefixes' (carpetas de ejercicios) solo se indican al elegir la aplicación de un curso.
    def __init__(self, parent=None, current_reference: str = "", course_path: str = "", prefixes=()):
        super().__init__(parent)
        self.course_path = course_path
        self.prefixes = tuple(prefixes)
        self.selected_reference = ""
        self.setWindowTitle(tr("Buscar aplicación"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(520, 560)
        self._setup_ui()
        self._load_apps(current_reference)

    # =================================================
    # INTERFAZ
    # =================================================

    def _setup_ui(self):
        layout = QVBoxLayout(self)

        if app_catalog.is_windows():
            intro = QLabel(tr("Elige la aplicación con la que se abrirán los ejercicios/prácticas.\n"
                              "Son las aplicaciones del menú Inicio. Si falta alguna, usa «Seleccionar...» en la ventana anterior."))
        else:
            intro = QLabel(tr("Elige la aplicación con la que se abrirán los ejercicios/prácticas.\n"
                              "Son las mismas aplicaciones del menú de tu escritorio."))
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText(tr("Buscar por nombre o descripción. Ej.: código, imagen, hoja de cálculo"))
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.textChanged.connect(self._filter)
        layout.addWidget(self.txt_search)

        self.list_apps = QListWidget()
        self.list_apps.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.list_apps.setUniformItemSizes(True)
        self.list_apps.itemDoubleClicked.connect(lambda _item: self._accept())
        self.list_apps.currentItemChanged.connect(self._on_current_changed)
        layout.addWidget(self.list_apps, 1)

        self.lbl_info = QLabel()
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color: gray;")
        layout.addWidget(self.lbl_info)

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.btn_ok = QPushButton(tr("Elegir"))
        self.btn_ok.setDefault(True)
        self.btn_ok.clicked.connect(self._accept)
        btn_cancel = QPushButton(tr("Cancelar"))
        btn_cancel.clicked.connect(self.reject)
        for b in (self.btn_ok, btn_cancel):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        layout.addLayout(buttons)

        self.txt_search.setFocus()

    # Al abrirse, la aplicación ya elegida queda centrada en la lista.
    def showEvent(self, event):
        super().showEvent(event)
        if self.list_apps.currentItem() is not None:
            self.list_apps.scrollToItem(self.list_apps.currentItem(), QListWidget.ScrollHint.PositionAtCenter)

    # =================================================
    # DATOS
    # =================================================

    # Leer el menú y los iconos puede tardar unos segundos la primera vez: mientras tanto, cursor de espera.
    def _load_apps(self, current_reference: str):
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._fill_list(current_reference)
        finally:
            QApplication.restoreOverrideCursor()

    def _fill_list(self, current_reference: str):
        provider = QFileIconProvider()
        fallback = self.style().standardIcon(QStyle.StandardPixmap.SP_DesktopIcon)
        apps = app_catalog.list_installed_apps(current_language())
        extensions = exercise_extensions(self.course_path, self.prefixes) if self.course_path else {}
        suggested = suggest_apps(apps, extensions)
        if suggested:
            self._add_header(tr("Sugeridas para este curso ({types})", types=", ".join(extensions)))
            # Las sugeridas no se repiten debajo.
            references = {app.reference for app in suggested}
            others = [app for app in apps if app.reference not in references]
        else:
            others = apps

        for index, app in enumerate(suggested + others):
            if suggested and index == len(suggested):
                self._add_header(tr("Otras aplicaciones"))
            item = QListWidgetItem(_app_icon(app, provider, fallback), app.name)
            item.setData(REFERENCE_ROLE, app.reference)
            item.setData(SEARCH_ROLE, name_key(" ".join((app.name, app.comment, app.search_id))))
            item.setToolTip(app.comment or app.name)
            self.list_apps.addItem(item)
            if app.reference == current_reference:
                self.list_apps.setCurrentItem(item)

        if not apps:
            self.lbl_info.setText(tr("No se encontraron aplicaciones instaladas. Usa «Seleccionar...» para elegir el ejecutable."))
        elif self.list_apps.currentItem() is None:
            self.list_apps.setCurrentRow(1 if suggested else 0)     # La fila 0 es el título "Sugeridas".
        self._update_buttons()

    # Título de sección: no se puede seleccionar, ni con el ratón ni con las flechas.
    def _add_header(self, text: str):
        item = QListWidgetItem(text)
        item.setData(HEADER_ROLE, True)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setBold(True)
        item.setFont(font)
        self.list_apps.addItem(item)

    def _filter(self, text: str):
        words = name_key(text).split()
        first_visible = None
        header = None
        for i in range(self.list_apps.count()):
            item = self.list_apps.item(i)
            # Un título solo se ve si queda alguna aplicación en su sección.
            if item.data(HEADER_ROLE):
                header = item
                header.setHidden(True)
                continue
            haystack = item.data(SEARCH_ROLE)
            visible = all(w in haystack for w in words)
            item.setHidden(not visible)
            if visible and header is not None:
                header.setHidden(False)
            if visible and first_visible is None:
                first_visible = item
        # Si la seleccionada quedó oculta, se pasa a la primera visible (Intro la elige directamente).
        current = self.list_apps.currentItem()
        if current is None or current.isHidden():
            self.list_apps.setCurrentItem(first_visible)
        self._update_buttons()

    def _on_current_changed(self, current, _previous):
        if current is not None and not current.isHidden():
            self.lbl_info.setText(current.toolTip())
        self._update_buttons()

    def _update_buttons(self):
        item = self.list_apps.currentItem()
        self.btn_ok.setEnabled(item is not None and not item.isHidden())

    def _accept(self):
        item = self.list_apps.currentItem()
        if item is None or item.isHidden():
            return
        self.selected_reference = item.data(REFERENCE_ROLE)
        self.accept()
