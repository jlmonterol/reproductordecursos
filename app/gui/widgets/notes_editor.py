"""
Función: Editor de apuntes con texto enriquecido.

Barra de formato (negrita, cursiva, subrayado, color, resaltado, listas, enlaces y
quitar formato) sobre un QTextEdit. Las URLs se convierten en enlaces al escribirlas
o pegarlas y se abren con Ctrl + clic, de modo que un clic normal sigue sirviendo
para editar el texto del enlace.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import re

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QToolButton, QMenu, QFrame,
    QColorDialog, QDialog, QFormLayout, QLineEdit, QDialogButtonBox, QApplication
)
from PyQt6.QtCore import Qt, QUrl, pyqtSignal, QMimeData
from PyQt6.QtGui import (
    QTextCharFormat, QTextCursor, QTextListFormat, QTextFormat, QFont, QColor, QPixmap, QIcon,
    QDesktopServices, QKeySequence, QShortcut, QPalette, QAction
)

from app.utils.helpers import (
    URL_TRAILING_PUNCTUATION, url_to_href, plain_text_to_html_fragment
)
from app.utils.notes_format import note_to_html, is_note_empty, time_href, parse_time_href, time_label
from app.utils.i18n import tr

# Colores predefinidos para el texto y el resaltado (nombre visible, color). El nombre se traduce al crear el menú.
TEXT_COLORS = [
    ("Rojo", "#d32f2f"), ("Naranja", "#ef6c00"), ("Verde", "#2e7d32"),
    ("Azul", "#1565c0"), ("Morado", "#6a1b9a"), ("Gris", "#757575"),
]
HIGHLIGHT_COLORS = [
    ("Amarillo", "#fff176"), ("Verde", "#a5d6a7"), ("Celeste", "#81d4fa"),
    ("Rosa", "#f48fb1"), ("Naranja", "#ffcc80"),
]

# Propiedades de estilo que se eliminan al pegar HTML de páginas web, para que el apunte no herede tamaños, tipos de letra o fondos que no encajan con el tema de la aplicación.
_PASTE_STYLE_RE = re.compile(
    r"(font-size|font-family|line-height|background(-color)?|color)\s*:[^;\"']*;?",
    re.IGNORECASE
)

# =================================================
# FUNCIÓN AUXILIAR: ICONO DE COLOR (_COLOR_ICON)
# =================================================

def _color_icon(color: str) -> QIcon:
    pix = QPixmap(14, 14)
    pix.fill(QColor(color))
    return QIcon(pix)

# =================================================
# CLASE LINKDIALOG (INSERTAR / EDITAR ENLACE)
# =================================================

class LinkDialog(QDialog):

    def __init__(self, parent=None, text: str = "", url: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("Insertar enlace"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setMinimumWidth(420)

        form = QFormLayout(self)
        self.txt_text = QLineEdit(text)
        self.txt_url = QLineEdit(url)
        self.txt_url.setPlaceholderText("https://...")
        form.addRow(tr("Texto a mostrar:"), self.txt_text)
        form.addRow(tr("Dirección (URL):"), self.txt_url)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        form.addRow(btns)

        (self.txt_url if text else self.txt_text).setFocus()

    def values(self):
        url = self.txt_url.text().strip()
        text = self.txt_text.text().strip() or url
        return text, url_to_href(url) if url else ""

# =================================================
# CLASE RICHNOTESEDIT (ÁREA DE EDICIÓN)
# =================================================

# QTextEdit con: autoenlace de URLs, Ctrl + clic para abrir enlaces, pegado "limpio" y menú contextual con acciones de enlace.

class RichNotesEdit(QTextEdit):

    # Ctrl + clic en una marca de tiempo: milisegundos a los que debe saltar el vídeo.
    time_link_activated = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("notesEdit")   # Lo usa la hoja de estilo (styles.py) para el fondo blanco.
        self.setAcceptRichText(True)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._placeholder = tr("Escribe aquí tus apuntes. Las direcciones web se convierten en enlaces (Ctrl + clic para abrirlos). Ctrl+T inserta el minuto actual del vídeo.")
        self.setPlaceholderText(self._placeholder)
        # Qt muestra el texto de ayuda mientras no haya texto, aunque ya haya una viñeta o un número vacíos: se oculta entonces.
        self.document().contentsChanged.connect(self._update_placeholder)
        self.cursorPositionChanged.connect(self._update_placeholder)

    # Texto de ayuda solo con el apunte vacío de verdad (sin listas ni párrafos).
    def _update_placeholder(self):
        doc = self.document()
        show = doc.isEmpty() and doc.blockCount() == 1 and doc.firstBlock().textList() is None
        wanted = self._placeholder if show else ""
        if self.placeholderText() != wanted:
            self.setPlaceholderText(wanted)

    # --- Color de enlace según el tema actual --- #

    def _link_color(self) -> QColor:
        return self.palette().color(QPalette.ColorRole.Link)

    # =================================================
    # AUTOENLACE AL ESCRIBIR (KEYPRESSEVENT)
    # =================================================

    # Tras escribir un espacio, Enter o Tab se revisa la palabra anterior; si es una URL se convierte en enlace.

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Tab):
            self._autolink_before_cursor()

    def _autolink_before_cursor(self):
        cursor = self.textCursor()
        # Retroceder sobre el carácter recién escrito (espacio, tabulador o salto de párrafo).
        probe = QTextCursor(cursor)
        probe.movePosition(QTextCursor.MoveOperation.Left)

        block = probe.block()
        pos_in_block = probe.position() - block.position()
        text_before = block.text()[:pos_in_block]

        match = re.search(r"((?:https?://|www\.)\S+)$", text_before)
        if not match:
            return

        url = match.group(1).rstrip(URL_TRAILING_PUNCTUATION)
        if not url:
            return

        start = block.position() + match.start()
        end = start + len(url)

        sel = QTextCursor(self.document())
        sel.setPosition(start)
        sel.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        if sel.charFormat().isAnchor():
            return  # Ya era un enlace.

        sel.mergeCharFormat(self._anchor_format(url_to_href(url)))

    # Repinta todos los enlaces con el color de enlace del tema actual.
    # Qt "hornea" el color en el formato del texto al crear o cargar un enlace, así que tras cambiar de tema (o al abrir un apunte guardado con el otro tema) quedaban con el color antiguo: azul oscuro sobre fondo oscuro.
    # No cuenta como modificación del apunte: se bloquean las señales para no activar el autoguardado ni el botón Guardar.
    def recolor_links(self):
        doc = self.document()
        was_modified = doc.isModified()
        edit_blocked = self.blockSignals(True)
        doc_blocked = doc.blockSignals(True)
        color = self._link_color()
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and frag.charFormat().isAnchor() and frag.charFormat().foreground().color() != color:
                    cursor.setPosition(frag.position())
                    cursor.setPosition(frag.position() + frag.length(), QTextCursor.MoveMode.KeepAnchor)
                    fmt = QTextCharFormat()
                    fmt.setForeground(color)
                    cursor.mergeCharFormat(fmt)
                it += 1
            block = block.next()
        cursor.endEditBlock()
        doc.setModified(was_modified)
        doc.blockSignals(doc_blocked)
        self.blockSignals(edit_blocked)

    # Quita el color "fijo" negro o blanco del texto normal (sin enlace ni resaltado) para que use el del tema actual.
    # Las marcas de tiempo de versiones anteriores dejaban ese color en el texto escrito después de ellas.
    # No cuenta como modificación del apunte.
    def repair_theme_text_colors(self):
        doc = self.document()
        was_modified = doc.isModified()
        edit_blocked = self.blockSignals(True)
        doc_blocked = doc.blockSignals(True)
        baked = (QColor("#000000"), QColor("#ffffff"))
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                fmt = frag.charFormat() if frag.isValid() else None
                if (fmt is not None and not fmt.isAnchor() and fmt.hasProperty(QTextFormat.Property.ForegroundBrush)
                        and fmt.background().style() == Qt.BrushStyle.NoBrush and fmt.foreground().color() in baked):
                    cursor.setPosition(frag.position())
                    cursor.setPosition(frag.position() + frag.length(), QTextCursor.MoveMode.KeepAnchor)
                    clean = QTextCharFormat(fmt)
                    clean.clearForeground()
                    cursor.setCharFormat(clean)
                it += 1
            block = block.next()
        cursor.endEditBlock()
        doc.setModified(was_modified)
        doc.blockSignals(doc_blocked)
        self.blockSignals(edit_blocked)

    def _anchor_format(self, href: str) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(href)
        fmt.setForeground(self._link_color())
        fmt.setFontUnderline(True)
        return fmt

    # =================================================
    # PEGADO LIMPIO (INSERTFROMMIMEDATA)
    # =================================================

    # HTML de páginas web: se conserva negrita, cursiva, listas y enlaces, pero se quitan tamaños, tipos de letra y colores de fondo.
    # Texto plano: las URLs se convierten en enlaces.

    def insertFromMimeData(self, source: QMimeData):
        if source.hasHtml():
            cleaned = _PASTE_STYLE_RE.sub("", source.html())
            self.textCursor().insertHtml(cleaned)
        elif source.hasText():
            self.textCursor().insertHtml(plain_text_to_html_fragment(source.text()))
        else:
            super().insertFromMimeData(source)

    def paste_as_plain_text(self):
        text = QApplication.clipboard().text()
        if text:
            self.textCursor().insertText(text)

    # =================================================
    # CTRL + CLIC PARA ABRIR ENLACES
    # =================================================

    def mouseMoveEvent(self, event):
        over_link = bool(self.anchorAt(event.pos()))
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        self.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor if (over_link and ctrl) else Qt.CursorShape.IBeamCursor
        )
        href = self.anchorAt(event.pos())
        time_ms = parse_time_href(href)
        if time_ms is not None:
            self.setToolTip(tr("Ctrl + clic para ir a {time} del vídeo/audio", time=time_label(time_ms)))
        else:
            self.setToolTip(tr("Ctrl + clic para abrir el enlace") if over_link else "")
        super().mouseMoveEvent(event)

    # Abre un enlace: las marcas de tiempo mueven el vídeo; el resto se abre en el navegador/sistema.
    def open_href(self, href: str):
        time_ms = parse_time_href(href)
        if time_ms is not None:
            self.time_link_activated.emit(time_ms)
        else:
            QDesktopServices.openUrl(QUrl(href))

    def mouseReleaseEvent(self, event):
        if (event.button() == Qt.MouseButton.LeftButton
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            href = self.anchorAt(event.pos())
            if href:
                self.open_href(href)
                return
        super().mouseReleaseEvent(event)

    # =================================================
    # MENÚ CONTEXTUAL (CONTEXTMENUEVENT)
    # =================================================

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu(event.pos())
        href = self.anchorAt(event.pos())

        menu.addSeparator()
        act_plain = menu.addAction(tr("Pegar como texto sin formato"))
        act_plain.setEnabled(bool(QApplication.clipboard().text()))
        act_plain.triggered.connect(self.paste_as_plain_text)

        menu.addSeparator()
        time_ms = parse_time_href(href)
        if time_ms is not None:
            menu.addAction(tr("Ir a {time}", time=time_label(time_ms))).triggered.connect(
                lambda: self.time_link_activated.emit(time_ms))
            menu.addAction(tr("Quitar marca de tiempo")).triggered.connect(lambda: self.remove_link(event.pos()))
        elif href:
            menu.addAction(tr("Abrir enlace")).triggered.connect(lambda: self.open_href(href))
            menu.addAction(tr("Copiar dirección del enlace")).triggered.connect(
                lambda: QApplication.clipboard().setText(href))
            menu.addAction(tr("Editar enlace...")).triggered.connect(lambda: self.edit_link(event.pos()))
            menu.addAction(tr("Quitar enlace")).triggered.connect(lambda: self.remove_link(event.pos()))
        else:
            menu.addAction(tr("Insertar enlace...")).triggered.connect(lambda: self.edit_link())

        menu.exec(event.globalPos())

    # =================================================
    # GESTIÓN DE ENLACES (EDIT_LINK / REMOVE_LINK)
    # =================================================

    # Selecciona el fragmento completo del enlace que hay bajo una posición del ratón.
    def _select_anchor_at(self, pos) -> QTextCursor:
        cursor = self.cursorForPosition(pos)
        href = cursor.charFormat().anchorHref() or self.anchorAt(pos)
        block = cursor.block()
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if (frag.charFormat().isAnchor() and frag.charFormat().anchorHref() == href
                    and frag.position() <= cursor.position() <= frag.position() + frag.length()):
                sel = QTextCursor(self.document())
                sel.setPosition(frag.position())
                sel.setPosition(frag.position() + frag.length(), QTextCursor.MoveMode.KeepAnchor)
                return sel
            it += 1
        return cursor

    def edit_link(self, pos=None):
        if pos is not None:
            cursor = self._select_anchor_at(pos)
            current_url = cursor.charFormat().anchorHref()
        else:
            cursor = self.textCursor()
            current_url = cursor.charFormat().anchorHref() if cursor.charFormat().isAnchor() else ""

        dlg = LinkDialog(self, cursor.selectedText(), current_url)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        text, href = dlg.values()
        if not href:
            return

        cursor.beginEditBlock()
        cursor.removeSelectedText()
        cursor.insertText(text, self._anchor_format(href))
        # Lo que se escriba después del enlace no debe heredar el formato de enlace.
        cursor.setCharFormat(QTextCharFormat())
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.setCurrentCharFormat(QTextCharFormat())

    def remove_link(self, pos=None):
        cursor = self._select_anchor_at(pos) if pos is not None else self.textCursor()
        if not cursor.hasSelection():
            return
        fmt = QTextCharFormat()
        fmt.setAnchor(False)
        fmt.setAnchorHref("")
        fmt.setFontUnderline(False)
        cursor.mergeCharFormat(fmt)
        # Quitar el color de enlace devolviendo el color predeterminado del texto.
        clear = cursor.charFormat()
        clear.clearForeground()
        cursor.setCharFormat(clear)

# =================================================
# CLASE NOTESEDITOR (EDITOR CON BARRA DE FORMATO)
# =================================================

class NotesEditor(QWidget):

    # Emite True cuando hay cambios sin guardar y False cuando se guardan o se carga otro apunte.
    modificationChanged = pyqtSignal(bool)
    # Ctrl + clic en una marca de tiempo (milisegundos).
    time_link_activated = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.edit = RichNotesEdit(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(self._build_toolbar())
        layout.addWidget(self.edit, 1)

        self.edit.document().modificationChanged.connect(self.modificationChanged.emit)
        self.edit.time_link_activated.connect(self.time_link_activated.emit)
        # Función que devuelve el tiempo actual del vídeo en ms (-1 si no hay ninguno); la fija la ventana principal.
        self._time_provider = lambda: -1
        self.edit.currentCharFormatChanged.connect(self._sync_toolbar)
        self.edit.cursorPositionChanged.connect(self._sync_list_buttons)

        # Atajos de formato (activos solo cuando el editor tiene el foco).
        for keys, slot in (("Ctrl+B", self.toggle_bold), ("Ctrl+I", self.toggle_italic),
                           ("Ctrl+U", self.toggle_underline), ("Ctrl+K", self.edit.edit_link),
                           ("Ctrl+T", self.insert_timestamp)):
            sc = QShortcut(QKeySequence(keys), self.edit)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(slot)

    # =================================================
    # BARRA DE FORMATO (_BUILD_TOOLBAR)
    # =================================================

    def _tool_button(self, text, tooltip, slot=None, checkable=False) -> QToolButton:
        btn = QToolButton(self)
        btn.setText(text)
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        btn.setAutoRaise(True)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Para no quitar el foco (ni la selección) al editor.
        btn.setMinimumWidth(28)
        if slot:
            btn.clicked.connect(slot)
        return btn

    def _separator(self) -> QFrame:
        line = QFrame(self)
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        return line

    def _build_toolbar(self) -> QWidget:
        bar = QWidget(self)
        h = QHBoxLayout(bar)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(1)

        self.btn_bold = self._tool_button(tr("B"), tr("Negrita (Ctrl+B)"), self.toggle_bold, True)
        f = self.btn_bold.font(); f.setBold(True); self.btn_bold.setFont(f)

        self.btn_italic = self._tool_button(tr("I"), tr("Cursiva (Ctrl+I)"), self.toggle_italic, True)
        f = self.btn_italic.font(); f.setItalic(True); self.btn_italic.setFont(f)

        self.btn_underline = self._tool_button(tr("U"), tr("Subrayado (Ctrl+U)"), self.toggle_underline, True)
        f = self.btn_underline.font(); f.setUnderline(True); self.btn_underline.setFont(f)

        # Color de texto (menú con colores predefinidos).
        self.btn_color = self._tool_button(tr("A"), tr("Color del texto"))
        f = self.btn_color.font(); f.setBold(True); self.btn_color.setFont(f)
        self.btn_color.setStyleSheet("QToolButton { color: #d32f2f; }")
        self.btn_color.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_color.setMenu(self._build_color_menu(TEXT_COLORS, self.set_text_color,
                                                      tr("Color predeterminado"), self.clear_text_color))

        # Resaltado (color de fondo).
        self.btn_highlight = self._tool_button(tr("Resaltar"), tr("Resaltar texto"))
        self.btn_highlight.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_highlight.setMenu(self._build_color_menu(HIGHLIGHT_COLORS, self.set_highlight,
                                                          tr("Sin resaltado"), self.clear_highlight))

        self.btn_bullets = self._tool_button(tr("• Viñetas"), tr("Lista con viñetas"), self.toggle_bullets, True)
        self.btn_numbers = self._tool_button(tr("1. Enumeración"), tr("Lista numerada"), self.toggle_numbers, True)
        self.btn_link = self._tool_button(tr("Enlace/Hipervínculo"), tr("Insertar o editar enlace (Ctrl+K)"), lambda: self.edit.edit_link())
        self.btn_clear = self._tool_button(tr("Quitar formato"), tr("Quitar el formato del texto seleccionado"), self.clear_format)
        self.btn_timestamp = self._tool_button(tr("⏱ Marca de tiempo"),
                                               tr("Inserta el minuto actual del vídeo/audio; con Ctrl + clic sobre la marca, "
                                                  "el vídeo vuelve a ese punto. (Ctrl+T)"), self.insert_timestamp)

        for w in (self.btn_bold, self.btn_italic, self.btn_underline, self._separator(),
                  self.btn_color, self.btn_highlight, self._separator(),
                  self.btn_bullets, self.btn_numbers, self._separator(),
                  self.btn_link, self.btn_clear, self._separator(), self.btn_timestamp):
            h.addWidget(w)
        h.addStretch()
        return bar

    # =================================================
    # MARCAS DE TIEMPO
    # =================================================

    def set_time_provider(self, provider):
        self._time_provider = provider

    # Inserta "[12:34]" (enlace al minuto actual) en el cursor, seguido de un espacio sin formato de enlace.
    def insert_timestamp(self):
        ms = self._time_provider()
        if ms is None or ms < 0:
            return
        cursor = self.edit.textCursor()
        plain = cursor.charFormat()
        plain.setAnchor(False)
        plain.setAnchorHref("")
        plain.setFontUnderline(False)
        # Sin color fijo: el texto que siga usa el color del tema (antes se fijaba el del tema actual y,
        # al cambiar de tema, quedaba negro sobre fondo oscuro o blanco sobre fondo claro).
        if plain.isAnchor() or plain.foreground().color() == self.edit._link_color():
            plain.clearForeground()
        cursor.insertText(time_label(ms), self.edit._anchor_format(time_href(ms)))
        cursor.insertText(" ", plain)
        self.edit.setTextCursor(cursor)
        self.edit.setFocus()

    def _build_color_menu(self, colors, on_pick, clear_text, on_clear) -> QMenu:
        menu = QMenu(self)
        for name, value in colors:
            act = QAction(_color_icon(value), tr(name), menu)
            act.triggered.connect(lambda _=False, c=value: on_pick(QColor(c)))
            menu.addAction(act)
        menu.addSeparator()
        menu.addAction(tr("Más colores...")).triggered.connect(lambda: self._pick_custom_color(on_pick))
        menu.addAction(clear_text).triggered.connect(on_clear)
        return menu

    def _pick_custom_color(self, on_pick):
        color = QColorDialog.getColor(parent=self, title=tr("Seleccionar color"))
        if color.isValid():
            on_pick(color)

    # =================================================
    # ACCIONES DE FORMATO
    # =================================================

    # Aplica un formato a la selección; si no hay selección, al texto que se escriba a continuación.
    def _merge(self, fmt: QTextCharFormat):
        cursor = self.edit.textCursor()
        cursor.mergeCharFormat(fmt)
        self.edit.mergeCurrentCharFormat(fmt)
        self.edit.setFocus()

    def toggle_bold(self):
        fmt = QTextCharFormat()
        is_bold = self.edit.fontWeight() > QFont.Weight.Normal
        fmt.setFontWeight(QFont.Weight.Normal if is_bold else QFont.Weight.Bold)
        self._merge(fmt)

    def toggle_italic(self):
        fmt = QTextCharFormat()
        fmt.setFontItalic(not self.edit.fontItalic())
        self._merge(fmt)

    def toggle_underline(self):
        fmt = QTextCharFormat()
        fmt.setFontUnderline(not self.edit.fontUnderline())
        self._merge(fmt)

    def set_text_color(self, color: QColor):
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        self._merge(fmt)

    def clear_text_color(self):
        self._clear_property(lambda f: f.clearForeground())

    def set_highlight(self, color: QColor):
        fmt = QTextCharFormat()
        fmt.setBackground(color)
        # Texto oscuro sobre el resaltado claro para que se lea también en el tema oscuro.
        fmt.setForeground(QColor("#000000"))
        self._merge(fmt)

    def clear_highlight(self):
        self._clear_property(lambda f: (f.clearBackground(), f.clearForeground()))

    def _clear_property(self, clear_fn):
        cursor = self.edit.textCursor()
        if cursor.hasSelection():
            # Se recorre la selección fragmento a fragmento para conservar el resto del formato.
            start, end = cursor.selectionStart(), cursor.selectionEnd()
            pos = start
            cursor.beginEditBlock()
            while pos < end:
                c = QTextCursor(self.edit.document())
                c.setPosition(pos)
                c.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
                fmt = c.charFormat()
                clear_fn(fmt)
                c.setCharFormat(fmt)
                pos += 1
            cursor.endEditBlock()
        fmt = self.edit.currentCharFormat()
        clear_fn(fmt)
        self.edit.setCurrentCharFormat(fmt)
        self.edit.setFocus()

    def clear_format(self):
        cursor = self.edit.textCursor()
        if cursor.hasSelection():
            cursor.setCharFormat(QTextCharFormat())
        self.edit.setCurrentCharFormat(QTextCharFormat())
        self.edit.setFocus()

    def _toggle_list(self, style):
        cursor = self.edit.textCursor()
        current = cursor.currentList()
        cursor.beginEditBlock()
        if current and current.format().style() == style:
            # Quitar la lista: cada bloque vuelve a ser un párrafo normal.
            for i in reversed(range(current.count())):
                current.remove(current.item(i))
            block_fmt = cursor.blockFormat()
            block_fmt.setIndent(0)
            cursor.setBlockFormat(block_fmt)
        elif current:
            fmt = current.format()
            fmt.setStyle(style)
            current.setFormat(fmt)
        else:
            cursor.createList(style)
        cursor.endEditBlock()
        self._sync_list_buttons()
        self.edit.setFocus()

    def toggle_bullets(self):
        self._toggle_list(QTextListFormat.Style.ListDisc)

    def toggle_numbers(self):
        self._toggle_list(QTextListFormat.Style.ListDecimal)

    # =================================================
    # SINCRONIZAR BOTONES CON EL FORMATO ACTUAL
    # =================================================

    def _sync_toolbar(self, fmt: QTextCharFormat):
        self.btn_bold.setChecked(fmt.fontWeight() > QFont.Weight.Normal)
        self.btn_italic.setChecked(fmt.fontItalic())
        self.btn_underline.setChecked(fmt.fontUnderline() and not fmt.isAnchor())

    def _sync_list_buttons(self):
        current = self.edit.textCursor().currentList()
        style = current.format().style() if current else None
        self.btn_bullets.setChecked(style == QTextListFormat.Style.ListDisc)
        self.btn_numbers.setChecked(style == QTextListFormat.Style.ListDecimal)

    # =================================================
    # API PÚBLICA (CARGAR / OBTENER / ESTADO)
    # =================================================

    # Carga un apunte almacenado (HTML o texto plano antiguo) sin marcarlo como modificado.
    def set_notes(self, stored: str):
        self.edit.blockSignals(True)
        if stored:
            self.edit.setHtml(note_to_html(stored))
        else:
            self.edit.clear()
        self.edit.recolor_links()
        self.edit.repair_theme_text_colors()
        self.edit.setCurrentCharFormat(QTextCharFormat())
        self.edit.blockSignals(False)
        # Cargar un apunte no debe poder deshacerse (Ctrl+Z dejaría el editor vacío) ni cuenta como cambio.
        self.edit.document().clearUndoRedoStacks()
        self.edit.document().setModified(False)
        self.modificationChanged.emit(False)

    # Devuelve el apunte listo para guardar ("" si está vacío, para no almacenar HTML sin contenido).
    def get_notes(self) -> str:
        html = self.edit.toHtml()
        return "" if is_note_empty(html) else html

    # Llamado al cambiar de tema: actualiza el color de los enlaces del apunte abierto.
    def refresh_theme(self):
        self.edit.recolor_links()
        self.edit.repair_theme_text_colors()

    def is_modified(self) -> bool:
        return self.edit.document().isModified()

    def set_modified(self, modified: bool):
        self.edit.document().setModified(modified)

    def clear(self):
        self.set_notes("")
