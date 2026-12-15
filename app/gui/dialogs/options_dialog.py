"""
Función: Ventana de configuración para elegir el idioma, la aplicación predeterminada para los ejercicios/prácticas, la carpeta de trabajo y opciones para borrar datos.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import sys
from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QFileDialog, QMessageBox,
                             QComboBox, QCheckBox, QSpinBox)  # type: ignore[reportMissingImports]
from PyQt6.QtCore import Qt  # type: ignore[reportMissingImports]
from app.data.data_manager import DataManager
from app.utils.i18n import tr, LANGUAGES, DEFAULT_LANGUAGE, current_language
from app.logic.playback_memory import RESUME_ASK, RESUME_ALWAYS, RESUME_NEVER
from app.gui.dialogs.backup_dialog import export_user_data, import_user_data
from app.gui.dialogs.message_dialogs import show_info
from app.gui.dialogs.app_picker_dialog import AppPickerDialog
from app.logic import app_catalog
from app.logic.course_config import app_display_name

# =================================================
# CLASE OPTIONSDIALOG (CONFIGURACIÓN)
# =================================================

# Ventana para configurar:

# 1. Idioma de la interfaz (se aplica al reiniciar) y reproducción (continuar donde lo dejé, marcar como visto solo).
# 2. Aplicación predeterminada para abrir ejercicios/prácticas (editor de código, Blender, Photoshop...).
# 3. Directorio de Trabajo (donde se copian ejercicios).
# 4. Acciones de limpieza (Borrar historial, apuntes, etc.).

class OptionsDialog(QDialog):

    # =================================================
    # CONSTRUCTOR (__INIT__)
    # =================================================

    def __init__(self, parent, data_manager: DataManager):
        super().__init__(parent)
        self.data_manager = data_manager
        self.dark_mode = (self.data_manager.get_theme() == "dark")
        # True si se importaron datos: la ventana principal debe reiniciar la aplicación para cargarlos.
        self.restart_required = False
        self.setup_ui()

    # =================================================
    # CONFIGURACIÓN DE INTERFAZ (SETUP_UI)
    # =================================================

    def setup_ui(self):
        self.setWindowTitle(tr("Opciones"))
        self.resize(520, 380)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # --- IDIOMA --- #

        lang_group = QFrame()
        lang_group.setFrameShape(QFrame.Shape.StyledPanel)
        lang_layout = QHBoxLayout(lang_group)

        lbl_lang = QLabel(tr("Idioma:"))
        lbl_lang.setStyleSheet("font-weight: bold;")
        lang_layout.addWidget(lbl_lang)

        self.cmb_language = QComboBox()
        for code, name in LANGUAGES.items():
            self.cmb_language.addItem(name, code)
        saved = self.data_manager.get_setting("language", DEFAULT_LANGUAGE)
        index = self.cmb_language.findData(saved)
        self.cmb_language.setCurrentIndex(max(index, 0))
        self.cmb_language.currentIndexChanged.connect(self._on_language_changed)
        lang_layout.addWidget(self.cmb_language)

        self.lbl_lang_hint = QLabel(tr("Se aplica al reiniciar la aplicación."))
        self.lbl_lang_hint.setStyleSheet("color: gray;")
        lang_layout.addWidget(self.lbl_lang_hint, 1)
        layout.addWidget(lang_group)

        # --- REPRODUCCIÓN --- #

        play_group = QFrame()
        play_group.setFrameShape(QFrame.Shape.StyledPanel)
        play_layout = QVBoxLayout(play_group)
        lbl_play = QLabel(tr("Reproducción:"))
        lbl_play.setStyleSheet("font-weight: bold;")
        play_layout.addWidget(lbl_play)

        row_resume = QHBoxLayout()
        row_resume.addWidget(QLabel(tr("Al abrir un vídeo/audio empezado:")))
        self.cmb_resume = QComboBox()
        for text, mode in ((tr("Preguntar si quiero continuar"), RESUME_ASK),
                           (tr("Continuar siempre donde lo dejé"), RESUME_ALWAYS),
                           (tr("Empezar siempre desde el principio"), RESUME_NEVER)):
            self.cmb_resume.addItem(text, mode)
        self.cmb_resume.setCurrentIndex(max(0, self.cmb_resume.findData(self.data_manager.get_resume_mode())))
        self.cmb_resume.currentIndexChanged.connect(
            lambda _: self.data_manager.set_resume_mode(self.cmb_resume.currentData()))
        row_resume.addWidget(self.cmb_resume, 1)
        play_layout.addLayout(row_resume)

        row_auto = QHBoxLayout()
        enabled, percent = self.data_manager.get_auto_complete()
        self.chk_auto_complete = QCheckBox(tr("Marcar como visto automáticamente al llegar al"))
        self.chk_auto_complete.setChecked(enabled)
        self.spin_auto_complete = QSpinBox()
        self.spin_auto_complete.setRange(50, 100)
        self.spin_auto_complete.setSingleStep(5)
        self.spin_auto_complete.setSuffix(" %")
        self.spin_auto_complete.setValue(percent)
        self.spin_auto_complete.setEnabled(enabled)
        self.spin_auto_complete.setToolTip(tr("Porcentaje del vídeo/audio que hay que reproducir para darlo por visto."))
        self.chk_auto_complete.toggled.connect(self._save_auto_complete)
        self.spin_auto_complete.valueChanged.connect(self._save_auto_complete)
        row_auto.addWidget(self.chk_auto_complete)
        row_auto.addWidget(self.spin_auto_complete)
        row_auto.addStretch()
        play_layout.addLayout(row_auto)

        # Guardado de los apuntes: tiempo tras dejar de escribir o solo a mano.
        row_notes = QHBoxLayout()
        row_notes.addWidget(QLabel(tr("Guardar los apuntes automáticamente:")))
        self.cmb_notes_autosave = QComboBox()
        for text, ms in ((tr("A los 2 segundos de dejar de escribir"), 2000), (tr("A los 30 segundos"), 30000),
                         (tr("Al minuto"), 60000), (tr("A los 5 minutos"), 300000),
                         (tr("Nunca (solo con «Guardar apuntes»)"), 0)):
            self.cmb_notes_autosave.addItem(text, ms)
        self.cmb_notes_autosave.setCurrentIndex(max(0, self.cmb_notes_autosave.findData(
            self.data_manager.get_notes_autosave_ms())))
        self.cmb_notes_autosave.setToolTip(tr("Si borras todo o gran parte de un apunte, nunca se guarda solo: "
                                              "hay que confirmarlo con «Guardar apuntes»."))
        self.cmb_notes_autosave.currentIndexChanged.connect(
            lambda _: self.data_manager.set_notes_autosave_ms(self.cmb_notes_autosave.currentData()))
        row_notes.addWidget(self.cmb_notes_autosave, 1)
        play_layout.addLayout(row_notes)
        layout.addWidget(play_group)

        # --- SECCIÓN IDE --- #

        ide_group = QFrame()
        ide_group.setFrameShape(QFrame.Shape.StyledPanel)
        ide_layout = QVBoxLayout(ide_group)

        lbl_ide = QLabel(tr("Aplicación predeterminada para ejercicios/prácticas:"))
        lbl_ide.setToolTip(tr("Se usa en los cursos que no tienen una aplicación propia en «Configurar curso».\n"
                              "Puede ser un editor de código, Blender, Photoshop, Krita..."))
        lbl_ide.setStyleSheet("font-weight: bold;")
        ide_layout.addWidget(lbl_ide)

        hbox_ide = QHBoxLayout()
        self.txt_ide = QLabel()
        self._show_ide(self.data_manager.get_ide_path())

        base_txt_style = "border: 1px solid #777; padding: 4px;"
        if not self.dark_mode:
            base_txt_style += " background-color: #f0f0f0;"
        self.txt_ide.setStyleSheet(base_txt_style)

        btn_select_ide = QPushButton(tr("Seleccionar..."))
        btn_select_ide.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_select_ide.clicked.connect(self.select_ide_path)

        hbox_ide.addWidget(self.txt_ide, 1)
        if app_catalog.is_supported():
            btn_search_ide = QPushButton(tr("Buscar aplicación..."))
            btn_search_ide.setToolTip(tr("Elegir de la lista de aplicaciones instaladas (con nombre e icono)."))
            btn_search_ide.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_search_ide.clicked.connect(self.search_ide_app)
            hbox_ide.addWidget(btn_search_ide)
        hbox_ide.addWidget(btn_select_ide)
        ide_layout.addLayout(hbox_ide)
        layout.addWidget(ide_group)

        # --- DIRECTORIO DE TRABAJO --- #

        work_group = QFrame()
        work_group.setFrameShape(QFrame.Shape.StyledPanel)
        work_layout = QVBoxLayout(work_group)

        lbl_work = QLabel(tr("Directorio de trabajo (Usuario/Prácticas):"))
        lbl_work.setStyleSheet("font-weight: bold;")
        work_layout.addWidget(lbl_work)

        hbox_work = QHBoxLayout()
        self.txt_work = QLabel()
        current_work = self.data_manager.get_work_dir()
        self.txt_work.setText(current_work if current_work else tr("No definido"))

        # Reutilizamos el estilo base
        base_txt_style = "border: 1px solid #777; padding: 4px;"
        if not self.dark_mode:
            base_txt_style += " background-color: #f0f0f0;"
        self.txt_work.setStyleSheet(base_txt_style)

        btn_select_work = QPushButton(tr("Seleccionar..."))
        btn_select_work.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_select_work.clicked.connect(self.select_work_path)

        hbox_work.addWidget(self.txt_work, 1)
        hbox_work.addWidget(btn_select_work)
        work_layout.addLayout(hbox_work)

        layout.addWidget(work_group)

        # --- COPIA DE SEGURIDAD Y TRASLADO --- #

        backup_group = QFrame()
        backup_group.setFrameShape(QFrame.Shape.StyledPanel)
        backup_layout = QVBoxLayout(backup_group)
        lbl_backup = QLabel(tr("Copia de seguridad y traslado a otro equipo:"))
        lbl_backup.setStyleSheet("font-weight: bold;")
        backup_layout.addWidget(lbl_backup)
        row_backup = QHBoxLayout()
        btn_export = QPushButton(tr("Exportar mis datos..."))
        btn_export.setToolTip(tr("Guarda en un archivo tu progreso, apuntes, cuestionarios, tiempo de estudio, metas, "
                                 "biblioteca y configuración."))
        btn_export.clicked.connect(lambda: export_user_data(self, self.data_manager))
        btn_import = QPushButton(tr("Importar datos..."))
        btn_import.setToolTip(tr("Carga una copia (por ejemplo, de otro equipo). Reemplaza los datos actuales."))
        btn_import.clicked.connect(self._import_data)
        for b in (btn_export, btn_import):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            row_backup.addWidget(b)
        backup_layout.addLayout(row_backup)
        layout.addWidget(backup_group)

        # --- SECCIÓN DE BORRADO --- #

        danger_group = QFrame()
        danger_group.setFrameShape(QFrame.Shape.StyledPanel)
        danger_layout = QVBoxLayout(danger_group)

        lbl_danger = QLabel(tr("Gestión de Datos (Acciones Irreversibles):"))
        lbl_danger.setStyleSheet("font-weight: bold; color: #cc0000;")
        lbl_danger.setAlignment(Qt.AlignmentFlag.AlignCenter)
        danger_layout.addWidget(lbl_danger)
        danger_layout.addSpacing(15)

        # Botones
        self.add_danger_button(tr("Eliminar todos los apuntes"), self.confirm_del_notes, danger_layout)
        self.add_danger_button(tr("Eliminar historial de visualización"), self.confirm_del_history, danger_layout)
        self.add_danger_button(tr("Eliminar historial de Cuestionarios/Evaluaciones"), self.confirm_del_tests, danger_layout)

        btn_reset = self.add_danger_button(tr("Restablecer todos los datos"), self.confirm_reset_all, danger_layout)
        btn_reset.setStyleSheet("color: red; font-weight: bold;")

        layout.addWidget(danger_group)
        layout.addStretch()

        # Botón Cerrar
        btn_close = QPushButton(tr("Cerrar"))
        btn_close.setFixedWidth(120)
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close, alignment=Qt.AlignmentFlag.AlignCenter)


    # =================================================
    # CAMBIO DE IDIOMA (_ON_LANGUAGE_CHANGED)
    # =================================================

    # Se guarda al momento; los textos ya creados no se rehacen, por eso se pide reiniciar.
    def _on_language_changed(self, _index):
        code = self.cmb_language.currentData()
        self.data_manager.set_setting("language", code)
        if code != current_language():
            self.lbl_lang_hint.setText(tr("Reinicia la aplicación para aplicar el cambio de idioma."))
            self.lbl_lang_hint.setStyleSheet("color: #cc7700; font-weight: bold;")
        else:
            self.lbl_lang_hint.setText(tr("Se aplica al reiniciar la aplicación."))
            self.lbl_lang_hint.setStyleSheet("color: gray;")

    # =================================================
    # AUXILIAR BOTÓN PELIGRO (ADD_DANGER_BUTTON)
    # =================================================

    # Tras importar se avisa y se pide a la ventana principal que reinicie la aplicación.
    def _import_data(self):
        dlg = import_user_data(self, self.data_manager)
        if dlg is None:
            return
        show_info(self, tr("Importar datos"),
                  tr("Datos importados correctamente.\n\nTus datos anteriores se guardaron en:\n{path}\n\n"
                     "La aplicación se reiniciará para cargarlos.", path=dlg.safety_copy))
        self.restart_required = True
        self.accept()

    def _save_auto_complete(self, *_):
        self.spin_auto_complete.setEnabled(self.chk_auto_complete.isChecked())
        self.data_manager.set_auto_complete(self.chk_auto_complete.isChecked(), self.spin_auto_complete.value())

    def add_danger_button(self, text, slot, layout) -> QPushButton:
        btn = QPushButton(text)
        btn.clicked.connect(slot)
        layout.addWidget(btn)
        return btn

    # =================================================
    # SELECCIÓN DE IDE (SELECT_IDE_PATH)
    # =================================================

    def select_ide_path(self):
        # Detectar el sistema operativo para aplicar el filtro correcto
        if sys.platform == "win32":
            filtro = tr("Ejecutables (*.exe);;Todos (*.*)")
        else:
            filtro = tr("Todos los archivos (*)")

        path, _ = QFileDialog.getOpenFileName(self, tr("Seleccionar aplicación"), "", filtro)
        if path:
            self.data_manager.set_ide_path(path)
            self._show_ide(path)

    # Elige la aplicación de la lista de aplicaciones instaladas.
    def search_ide_app(self):
        dlg = AppPickerDialog(self, self.data_manager.get_ide_path())
        if dlg.exec() and dlg.selected_reference:
            self.data_manager.set_ide_path(dlg.selected_reference)
            self._show_ide(dlg.selected_reference)

    # Muestra la aplicación: su nombre si se eligió de la lista; si no, la ruta del ejecutable.
    def _show_ide(self, value: str):
        if not value:
            self.txt_ide.setText(tr("No definida"))
            self.txt_ide.setToolTip("")
        elif app_catalog.is_catalog_reference(value):
            self.txt_ide.setText(app_display_name(value))
            self.txt_ide.setToolTip(value)
        else:
            self.txt_ide.setText(value)
            self.txt_ide.setToolTip(value)

    # ==========================================================
    # SELECCIÓN DE DIRECTORIO DE TRABAJO (SELECT_WORK_PATH)
    # ==========================================================

    def select_work_path(self):
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar Directorio de Trabajo"))
        if path:
            self.data_manager.set_work_dir(path)
            self.txt_work.setText(path)

    # =================================================
    # CONFIRMACIÓN GENÉRICA (_CONFIRM)
    # =================================================

    # Usamos QMessageBox estándar de PyQt6 para simplificar, pero aplicando estilo si es necesario.
    def _confirm(self, title, text):
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setText(text)
        msg.setIcon(QMessageBox.Icon.Warning)

        # Botones traducidos
        btn_yes = msg.addButton(tr("Sí, eliminar"), QMessageBox.ButtonRole.YesRole)
        msg.addButton(tr("Cancelar"), QMessageBox.ButtonRole.NoRole)

        msg.exec()
        return msg.clickedButton() == btn_yes

    # =================================================
    # ACCIONES DE BORRADO (SLOTS)
    # =================================================

    def confirm_del_notes(self):
        if self._confirm(tr("Eliminar Apuntes"), tr("¿Seguro que deseas borrar todos los apuntes?")):
            self.data_manager.clear_all_notes()
            # Feedback visual simple
            QMessageBox.information(self, tr("Éxito"), tr("Apuntes eliminados."))

    def confirm_del_history(self):
        if self._confirm(tr("Eliminar Historial"), tr("¿Borrar historial de visualización?")):
            self.data_manager.clear_all_history()
            QMessageBox.information(self, tr("Éxito"), tr("Historial eliminado."))

    def confirm_del_tests(self):
        if self._confirm(tr("Eliminar Cuestionarios/Evaluaciones"), tr("¿Borrar el historial de Cuestionarios/Evaluaciones?")):
            self.data_manager.clear_all_tests()
            QMessageBox.information(self, tr("Éxito"), tr("Puntajes eliminados."))

    def confirm_reset_all(self):
        if self._confirm(tr("Restablecer Todo"), tr("¡Se borrará TODO el progreso y configuración!")):
            self.data_manager.reset_all_data()
            self.txt_ide.setText(tr("No definida"))
            self.txt_work.setText(tr("No definido"))
            QMessageBox.information(self, tr("Reset"), tr("Aplicación restablecida."))