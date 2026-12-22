"""
Función: Ventana "Configurar curso".

Edita la configuración propia de un curso (temática, aplicación externa, carpetas de
ejercicios/prácticas, recursos y directorio de trabajo). Así el reproductor sirve para
cursos de cualquier tema: por ejemplo, un curso de Blender abre sus prácticas en
Blender y uno de Photoshop en Photoshop.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import sys

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QPushButton, QLabel,
    QFileDialog, QComboBox
)
from PyQt6.QtCore import Qt

from app.data.data_manager import DataManager
from app.logic import app_catalog
from app.logic.course_config import CourseConfig, app_display_name, OPEN_WITH_COURSE_APP, OPEN_WITH_SYSTEM
from app.gui.dialogs.app_picker_dialog import AppPickerDialog
from app.logic.course_layout import name_key
from app.utils.i18n import tr

# Sugerencias para el campo "Temática" (se puede escribir cualquier otra). Se traducen al mostrarlas.
# La lista se ordena alfabéticamente al mostrarla (en el idioma de la interfaz), así que el orden aquí no importa.
SUBJECT_SUGGESTIONS = ["Animación", "Ciencias", "Diseño gráfico", "Fotografía", "Gestión", "Humanidades", "Idiomas",
                       "Modelado 3D", "Música", "Ofimática", "Otro", "Programación", "Sistemas operativos",
                       "Terminal", "Vídeo y edición"]


class CourseSettingsDialog(QDialog):

    def __init__(self, parent, data_manager: DataManager, course_path: str, course_name: str = ""):
        super().__init__(parent)
        self.data_manager = data_manager
        self.course_path = course_path
        self.config = CourseConfig.load(data_manager, course_path)

        self.setWindowTitle(tr("Configurar curso: {name}", name=course_name or os.path.basename(os.path.normpath(course_path))))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setMinimumWidth(760 if app_catalog.is_supported() else 620)  # Con la lista hay un botón más junto a la aplicación.
        self._setup_ui()

    # =================================================
    # INTERFAZ
    # =================================================

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        # Temática.
        self.cmb_subject = QComboBox()
        self.cmb_subject.setEditable(True)
        self.cmb_subject.addItems([""] + sorted((tr(s) for s in SUBJECT_SUGGESTIONS), key=name_key))
        self.cmb_subject.setCurrentText(self.config.subject)
        self.cmb_subject.setToolTip(tr("Se muestra en la biblioteca. Puedes escribir cualquier temática."))
        form.addRow(tr("Temática:"), self.cmb_subject)

        # Aplicación externa.
        self.txt_app = QLineEdit(self.config.app_path)
        self.txt_app.setPlaceholderText(tr("Vacío = la aplicación predeterminada de Opciones"))
        self.txt_app.setToolTip(tr("Aplicación con la que se abren las carpetas de ejercicios/prácticas de este curso\n"
                                "(por ejemplo Blender, Photoshop, Krita o tu editor de código)."))
        app_row = self._with_button(self.txt_app, tr("Seleccionar..."), self._pick_app)
        if app_catalog.is_supported():
            btn_search = QPushButton(tr("Buscar aplicación..."))
            btn_search.setToolTip(tr("Elegir de la lista de aplicaciones instaladas (con nombre e icono)."))
            btn_search.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_search.clicked.connect(self._search_app)
            app_row.insertWidget(1, btn_search)
        app_box = QVBoxLayout()
        app_box.addLayout(app_row)
        # Nombre de la aplicación elegida de la lista (en el campo se guarda su referencia, "desktop:..." o "lnk:...").
        self.lbl_app_name = QLabel()
        self.lbl_app_name.setStyleSheet("color: gray;")
        app_box.addWidget(self.lbl_app_name)
        self.txt_app.textChanged.connect(self._update_app_name)
        self._update_app_name(self.txt_app.text())
        form.addRow(tr("Aplicación para prácticas:"), app_box)

        # Prefijos de carpetas de ejercicios.
        self.txt_prefixes = QLineEdit(", ".join(self.config.exercise_prefixes))
        self.txt_prefixes.setToolTip(tr("Las carpetas de cada capítulo cuyo nombre empiece por alguno de estos textos\n"
                                     "se muestran como ejercicios (separados por comas, sin importar tildes ni mayúsculas).\nEj.: ejercicio, exercise, practica, proyecto"))
        form.addRow(tr("Carpetas de ejercicios/prácticas:"), self.txt_prefixes)

        # Recursos.
        self.txt_resources = QLineEdit(self.config.resources_dir)
        self.txt_resources.setPlaceholderText(tr("Opcional. Ej.: 00 - Recursos"))
        self.txt_resources.setToolTip(tr("Carpeta con material del curso (plantillas, imágenes, proyectos...).\n"
                                      "Puede ser relativa a la carpeta del curso. Aparece como botón en 'Archivos relacionados'."))
        form.addRow(tr("Carpeta de recursos:"), self._with_button(self.txt_resources, tr("Seleccionar..."), self._pick_resources))

        # Directorio de trabajo propio.
        self.txt_work = QLineEdit(self.config.work_dir)
        self.txt_work.setPlaceholderText(tr("Vacío = el de Opciones ({dir})", dir=self.data_manager.get_work_dir() or tr("no definido")))
        self.txt_work.setToolTip(tr("Dónde se copian los ejercicios/prácticas de este curso."))
        form.addRow(tr("Directorio de trabajo:"), self._with_button(self.txt_work, tr("Seleccionar..."), self._pick_work))

        # Cómo se abren los "Archivos relacionados" (las respuestas que el usuario pidió recordar).
        self._file_choices = dict(self.config.file_open_choices)
        self.lbl_file_choices = QLabel()
        self.lbl_file_choices.setWordWrap(True)
        self.btn_forget_choices = QPushButton(tr("Volver a preguntar"))
        self.btn_forget_choices.setToolTip(tr("Olvida las elecciones recordadas: al abrir un archivo relacionado se\n"
                                              "volverá a preguntar con qué aplicación abrirlo."))
        self.btn_forget_choices.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_forget_choices.clicked.connect(self._forget_file_choices)
        choices_row = QHBoxLayout()
        choices_row.addWidget(self.lbl_file_choices, 1)
        choices_row.addWidget(self.btn_forget_choices)
        form.addRow(tr("Archivos relacionados:"), choices_row)
        self._update_file_choices()

        layout.addLayout(form)

        hint = QLabel(tr("Carpeta del curso: {path}", path=self.course_path))
        hint.setStyleSheet("color: gray;")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        btn_defaults = QPushButton(tr("Valores por defecto"))
        btn_defaults.clicked.connect(self._reset)
        btn_save = QPushButton(tr("Guardar"))
        btn_save.setDefault(True)
        btn_save.clicked.connect(self._save)
        btn_cancel = QPushButton(tr("Cancelar"))
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(btn_defaults)
        buttons.addStretch()
        buttons.addWidget(btn_save)
        buttons.addWidget(btn_cancel)
        for b in (btn_defaults, btn_save, btn_cancel):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addLayout(buttons)

    @staticmethod
    def _with_button(edit: QLineEdit, text: str, slot):
        row = QHBoxLayout()
        row.addWidget(edit, 1)
        btn = QPushButton(text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        row.addWidget(btn)
        return row

    # =================================================
    # SELECTORES
    # =================================================

    def _pick_app(self):
        filtro = tr("Ejecutables (*.exe *.bat *.cmd);;Todos (*.*)") if sys.platform == "win32" else tr("Todos los archivos (*)")
        path, _ = QFileDialog.getOpenFileName(self, tr("Seleccionar aplicación"), "", filtro)
        if path:
            self.txt_app.setText(path)

    def _search_app(self):
        # Con los prefijos escritos en la ventana, aunque todavía no se hayan guardado.
        prefixes = CourseConfig.parse_prefixes(self.txt_prefixes.text()) or self.config.prefixes
        dlg = AppPickerDialog(self, self.txt_app.text().strip(), self.course_path, prefixes)
        if dlg.exec() and dlg.selected_reference:
            self.txt_app.setText(dlg.selected_reference)

    def _update_app_name(self, text: str):
        text = text.strip()
        is_listed = app_catalog.is_catalog_reference(text)
        self.lbl_app_name.setText(tr("Aplicación: {name}", name=app_display_name(text)) if is_listed else "")
        self.lbl_app_name.setVisible(is_listed)

    def _pick_resources(self):
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar carpeta de recursos"), self.course_path)
        if path:
            # Si está dentro del curso se guarda relativa: sigue funcionando aunque el curso cambie de disco.
            try:
                rel = os.path.relpath(path, self.course_path)
                if not rel.startswith(".."):
                    path = rel
            except ValueError:
                pass
            self.txt_resources.setText(path)

    def _pick_work(self):
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar directorio de trabajo"), self.txt_work.text() or "")
        if path:
            self.txt_work.setText(path)

    # =================================================
    # ARCHIVOS RELACIONADOS: ELECCIONES RECORDADAS
    # =================================================

    def _update_file_choices(self):
        if not self._file_choices:
            self.lbl_file_choices.setText(tr("Se pregunta cada vez con qué aplicación abrirlos."))
        else:
            names = {OPEN_WITH_COURSE_APP: tr("aplicación del curso"), OPEN_WITH_SYSTEM: tr("aplicación del equipo")}
            # Una línea por aplicación: en una sola, con varias extensiones el texto no cabía y se cortaba.
            parts = []
            for choice, name in names.items():
                extensions = [ext or tr("sin extensión") for ext, c in sorted(self._file_choices.items()) if c == choice]
                if extensions:
                    parts.append(f"{', '.join(extensions)}: {name}")
            self.lbl_file_choices.setText(tr("Recordado: {list}", list="\n".join(parts)))
        self.btn_forget_choices.setEnabled(bool(self._file_choices))

    def _forget_file_choices(self):
        self._file_choices = {}
        self._update_file_choices()

    # =================================================
    # GUARDAR / RESTABLECER
    # =================================================

    def _reset(self):
        defaults = CourseConfig()
        self.cmb_subject.setCurrentText(defaults.subject)
        self.txt_app.setText(defaults.app_path)
        self.txt_prefixes.setText(", ".join(defaults.exercise_prefixes))
        self.txt_resources.setText(defaults.resources_dir)
        self.txt_work.setText(defaults.work_dir)
        self._file_choices = dict(defaults.file_open_choices)
        self._update_file_choices()

    def _save(self):
        cfg = CourseConfig(
            subject=self.cmb_subject.currentText().strip(),
            app_path=self.txt_app.text().strip(),
            resources_dir=self.txt_resources.text().strip(),
            work_dir=self.txt_work.text().strip(),
            file_open_choices=dict(self._file_choices),
        )
        prefixes = CourseConfig.parse_prefixes(self.txt_prefixes.text())
        if prefixes:
            cfg.exercise_prefixes = prefixes
        cfg.save(self.data_manager, self.course_path)
        self.config = cfg
        self.accept()
