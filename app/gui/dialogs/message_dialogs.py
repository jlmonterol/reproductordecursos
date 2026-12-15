"""
Función: Diálogos de mensajes reutilizables.

Ventanas pequeñas con los botones centrados que antes estaban escritas dentro de
main_window.py: información, confirmación, información del curso (info.txt) y la
pregunta de dónde abrir los ejercicios y la de con qué aplicación abrir un archivo relacionado. Los colores del tema oscuro los aplica la
hoja de estilo global (ver styles.py).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QStyle, QTextBrowser,
    QFrame, QRadioButton, QDialogButtonBox, QCheckBox
)
from PyQt6.QtCore import Qt

import html

from app.gui.styles import link_color
from app.logic.course_config import OPEN_WITH_COURSE_APP, OPEN_WITH_SYSTEM
from app.utils.helpers import plain_text_to_html_fragment
from app.utils.i18n import tr

# =================================================
# AUXILIARES
# =================================================

def _base_dialog(parent, title: str, min_width: int) -> QDialog:
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setWindowFlags(dlg.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
    dlg.setMinimumWidth(min_width)
    return dlg

def _centered_buttons(*buttons) -> QHBoxLayout:
    h = QHBoxLayout()
    h.addStretch()
    for i, btn in enumerate(buttons):
        if i:
            h.addSpacing(10)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        h.addWidget(btn)
    h.addStretch()
    return h

def _icon_and_text(dlg: QDialog, icon: QStyle.StandardPixmap, text: str, center: bool) -> QHBoxLayout:
    h = QHBoxLayout()
    icon_label = QLabel()
    icon_label.setPixmap(dlg.style().standardIcon(icon).pixmap(40, 40))
    icon_label.setAlignment(Qt.AlignmentFlag.AlignTop)

    text_label = QLabel(text)
    text_label.setWordWrap(True)
    if center:
        text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    h.addWidget(icon_label)
    h.addSpacing(15)
    h.addWidget(text_label, 1)
    return h

# =================================================
# MENSAJE INFORMATIVO (SHOW_INFO)
# =================================================

# Muestra un mensaje con un único botón 'Aceptar' centrado.

def show_info(parent, title: str, text: str) -> None:
    dlg = _base_dialog(parent, title, 300)
    layout = QVBoxLayout(dlg)
    layout.addLayout(_icon_and_text(dlg, QStyle.StandardPixmap.SP_MessageBoxInformation, text, center=True))
    layout.addSpacing(15)

    btn_accept = QPushButton(tr("Aceptar"))
    btn_accept.clicked.connect(dlg.accept)
    layout.addLayout(_centered_buttons(btn_accept))
    dlg.exec()

# =================================================
# CONFIRMACIÓN (ASK_CONFIRMATION)
# =================================================

# Muestra una pregunta con botones 'Aceptar' y 'Cancelar' centrados. Devuelve True si se acepta.

def ask_confirmation(parent, title: str, text: str) -> bool:
    dlg = _base_dialog(parent, title, 350)
    layout = QVBoxLayout(dlg)
    layout.addLayout(_icon_and_text(dlg, QStyle.StandardPixmap.SP_MessageBoxQuestion, text, center=False))
    layout.addSpacing(15)

    btn_accept = QPushButton(tr("Aceptar"))
    btn_accept.clicked.connect(dlg.accept)
    btn_cancel = QPushButton(tr("Cancelar"))
    btn_cancel.clicked.connect(dlg.reject)
    layout.addLayout(_centered_buttons(btn_accept, btn_cancel))
    return dlg.exec() == QDialog.DialogCode.Accepted

# =================================================
# CONTINUAR DONDE LO DEJASTE (ASK_RESUME)
# =================================================

# Pregunta si se continúa un vídeo/audio empezado. Devuelve True = continuar desde 'time_text', False = desde el principio.

def ask_resume(parent, is_audio: bool, time_text: str) -> bool:
    dlg = _base_dialog(parent, tr("Continuar donde lo dejaste"), 380)
    layout = QVBoxLayout(dlg)
    question = (tr("¿Continuar el audio donde lo dejaste en tu última sesión?") if is_audio
                else tr("¿Continuar el vídeo donde lo dejaste en tu última sesión?"))
    text = question + "\n\n" + tr("Te quedaste en el minuto {time}.", time=time_text)
    layout.addLayout(_icon_and_text(dlg, QStyle.StandardPixmap.SP_MessageBoxQuestion, text, center=False))
    hint = QLabel(tr("Puedes cambiar esta pregunta en Opciones."))
    hint.setStyleSheet("color: gray;")
    layout.addWidget(hint, alignment=Qt.AlignmentFlag.AlignRight)
    layout.addSpacing(10)

    btn_yes = QPushButton(tr("Sí, continuar desde {time}", time=time_text))
    btn_yes.setDefault(True)
    btn_yes.clicked.connect(dlg.accept)
    btn_no = QPushButton(tr("No, empezar desde el principio"))
    btn_no.clicked.connect(dlg.reject)
    layout.addLayout(_centered_buttons(btn_yes, btn_no))
    return dlg.exec() == QDialog.DialogCode.Accepted

# =================================================
# APUNTES SIN GUARDAR (ASK_UNSAVED_NOTES)
# =================================================

NOTES_SAVE, NOTES_DISCARD, NOTES_CANCEL = "save", "discard", "cancel"

# Se pregunta al salir de un vídeo/audio con apuntes sin guardar (guardado manual o un borrado grande).
# Devuelve NOTES_SAVE, NOTES_DISCARD o NOTES_CANCEL (cerrar la ventana con la X equivale a cancelar).
def ask_unsaved_notes(parent, big_deletion: bool) -> str:
    dlg = _base_dialog(parent, tr("Apuntes sin guardar"), 420)
    layout = QVBoxLayout(dlg)
    if big_deletion:
        text = tr("Borraste todo o gran parte del apunte de este vídeo/audio y aún no se ha guardado.\n\n"
                  "¿Quieres guardarlo así? Si no, se conserva el apunte anterior.")
    else:
        text = tr("Los apuntes de este vídeo/audio tienen cambios sin guardar.\n\n¿Quieres guardarlos?")
    layout.addLayout(_icon_and_text(dlg, QStyle.StandardPixmap.SP_MessageBoxWarning, text, center=False))
    layout.addSpacing(10)
    choice = {"value": NOTES_CANCEL}

    def pick(value):
        choice["value"] = value
        dlg.accept()

    btn_save = QPushButton(tr("Guardar"))
    btn_save.clicked.connect(lambda: pick(NOTES_SAVE))
    btn_discard = QPushButton(tr("No guardar"))
    btn_discard.clicked.connect(lambda: pick(NOTES_DISCARD))
    btn_cancel = QPushButton(tr("Cancelar"))
    btn_cancel.clicked.connect(dlg.reject)
    (btn_discard if big_deletion else btn_save).setDefault(True)
    layout.addLayout(_centered_buttons(btn_save, btn_discard, btn_cancel))
    dlg.exec()
    return choice["value"]

# =================================================
# INFORMACIÓN DEL CURSO (SHOW_COURSE_INFO)
# =================================================

# Muestra el contenido de info.txt centrado, con los enlaces clicables.

def show_course_info(parent, content: str, dark: bool) -> None:
    dlg = _base_dialog(parent, tr("Información del Curso"), 0)
    dlg.resize(500, 240)

    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(15, 15, 15, 15)

    browser = QTextBrowser()
    browser.setOpenExternalLinks(True)
    browser.setFrameShape(QFrame.Shape.NoFrame)

    bg_color = "#353535" if dark else "#f0f0f0"
    text_color = "white" if dark else "black"

    # <div align="center"> es la forma de centrar que Qt respeta siempre en QTextBrowser.
    browser.setHtml(f"""
        <html>
        <head><style type="text/css">a {{ color: {link_color(dark)}; text-decoration: underline; }}</style></head>
        <body style="background-color:{bg_color};">
            <div align="center" style="font-size: 14px; font-weight: bold; color: {text_color}; font-family: 'Segoe UI', sans-serif;">
                {plain_text_to_html_fragment(content)}
            </div>
        </body>
        </html>
    """)
    browser.setStyleSheet(f"QTextBrowser {{ background-color: {bg_color}; border: none; }}")
    layout.addWidget(browser)

    btn_ok = QPushButton(tr("Aceptar"))
    btn_ok.setFixedWidth(100)
    btn_ok.clicked.connect(dlg.accept)
    layout.addLayout(_centered_buttons(btn_ok))

    dlg.setStyleSheet(f"QDialog {{ background-color: {bg_color}; color: {text_color}; }}")
    dlg.exec()

# =================================================
# DÓNDE ABRIR LOS EJERCICIOS (ASK_OPEN_LOCATION)
# =================================================

# Pregunta si abrir los ejercicios en el directorio de trabajo o en el original del curso.
# Devuelve "work", "original" o None si se cancela.

def ask_open_location(parent):
    dlg = _base_dialog(parent, tr("¿Qué directorio abrir?"), 450)
    layout = QVBoxLayout(dlg)
    layout.addWidget(QLabel(tr("<b>Seleccione dónde quiere abrir los ejercicios del capítulo:</b>")))
    layout.addSpacing(10)

    rb_work = QRadioButton(tr("Abrir en el directorio de trabajo definido."))
    rb_work.setChecked(True)
    rb_original = QRadioButton(tr("Abrir en el directorio original del curso."))
    layout.addWidget(rb_work)
    layout.addWidget(rb_original)
    layout.addSpacing(15)

    btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    layout.addWidget(btns)

    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    return "original" if rb_original.isChecked() else "work"


# =================================================
# ¿CON QUÉ APLICACIÓN ABRIR UN ARCHIVO? (ASK_OPEN_FILE)
# =================================================

# Se pregunta al pulsar un archivo de "Archivos relacionados del Capítulo": con la aplicación del curso o con la
# que el equipo tiene asignada a ese tipo de archivo. 'system_name' es el nombre de esa aplicación ("" si no se
# sabe); 'system_hint' es un aviso opcional sobre ella (de terminal, o el equipo no tiene ninguna).
# Devuelve (OPEN_WITH_COURSE_APP | OPEN_WITH_SYSTEM | None si se cancela, recordar la elección).

def ask_open_file(parent, file_name: str, extension: str, app_name: str, system_name: str = "",
                  system_hint: str = "", default: str = OPEN_WITH_COURSE_APP):
    dlg = _base_dialog(parent, tr("Abrir archivo"), 460)
    layout = QVBoxLayout(dlg)
    question = tr("¿Cómo quieres abrir «{file}»?", file=html.escape(file_name))
    layout.addLayout(_icon_and_text(dlg, QStyle.StandardPixmap.SP_MessageBoxQuestion, f"<b>{question}</b>", center=False))

    if system_hint:
        hint = QLabel(system_hint)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray;")
        layout.addWidget(hint)
    layout.addSpacing(10)

    choice = {"value": None}

    def pick(value):
        choice["value"] = value
        dlg.accept()

    btn_course = QPushButton(tr("Abrir con {app}", app=app_name))
    btn_course.setToolTip(tr("La aplicación para prácticas de este curso."))
    btn_course.clicked.connect(lambda: pick(OPEN_WITH_COURSE_APP))
    system_text = (tr("Abrir con la aplicación habitual de tu equipo ({app})", app=system_name) if system_name
                   else tr("Abrir con la aplicación habitual de tu equipo"))
    btn_system = QPushButton(system_text)
    btn_system.setToolTip(tr("La que usa tu equipo al abrir este tipo de archivo desde el explorador de archivos."))
    btn_system.clicked.connect(lambda: pick(OPEN_WITH_SYSTEM))
    btn_cancel = QPushButton(tr("Cancelar"))
    btn_cancel.clicked.connect(dlg.reject)
    (btn_system if default == OPEN_WITH_SYSTEM else btn_course).setDefault(True)
    for btn in (btn_course, btn_system):
        btn.setAutoDefault(True)

    # Los dos botones uno debajo del otro: los nombres de las aplicaciones pueden ser largos.
    for btn in (btn_course, btn_system):
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setMinimumHeight(32)
        layout.addWidget(btn)
    layout.addSpacing(6)

    kind = extension if extension else tr("sin extensión")
    chk_remember = QCheckBox(tr("Recordar mi elección para los archivos {kind} de este curso", kind=kind))
    chk_remember.setToolTip(tr("Se puede cambiar en «Configurar curso»."))
    layout.addWidget(chk_remember)
    layout.addSpacing(6)
    layout.addLayout(_centered_buttons(btn_cancel))

    dlg.exec()
    return choice["value"], choice["value"] is not None and chk_remember.isChecked()
