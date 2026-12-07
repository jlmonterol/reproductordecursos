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
from app.logic.course_config import CourseConfig
from app.utils.i18n import tr

# Sugerencias para el campo "Temática" (se puede escribir cualquier otra). Se traducen al mostrarlas.
SUBJECT_SUGGESTIONS = ["", "Programación", "Diseño gráfico", "Animación", "Modelado 3D", "Fotografía",
                       "Vídeo y edición", "Música", "Idiomas", "Ofimática", "Otro"]


class CourseSettingsDialog(QDialog):

    def __init__(self, parent, data_manager: DataManager, course_path: str, course_name: str = ""):
        super().__init__(parent)
        self.data_manager = data_manager
        self.course_path = course_path
        self.config = CourseConfig.load(data_manager, course_path)

        self.setWindowTitle(tr("Configurar curso: {name}", name=course_name or os.path.basename(os.path.normpath(course_path))))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.setMinimumWidth(620)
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
        self.cmb_subject.addItems([tr(s) if s else "" for s in SUBJECT_SUGGESTIONS])
        self.cmb_subject.setCurrentText(self.config.subject)
        self.cmb_subject.setToolTip(tr("Se muestra en la biblioteca. Puedes escribir cualquier temática."))
        form.addRow(tr("Temática:"), self.cmb_subject)

        # Aplicación externa.
        self.txt_app = QLineEdit(self.config.app_path)
        self.txt_app.setPlaceholderText(tr("Vacío = la aplicación de Opciones (o VS Code si no hay ninguna)"))
        self.txt_app.setToolTip(tr("Aplicación con la que se abren las carpetas de ejercicios/prácticas de este curso\n"
                                "(por ejemplo Blender, Photoshop, Krita o tu editor de código)."))
        form.addRow(tr("Aplicación para prácticas:"), self._with_button(self.txt_app, "Seleccionar...", self._pick_app))

        # Prefijos de carpetas de ejercicios.
        self.txt_prefixes = QLineEdit(", ".join(self.config.exercise_prefixes))
        self.txt_prefixes.setToolTip(tr("Las carpetas de cada capítulo cuyo nombre empiece por alguno de estos textos\n"
                                     "se muestran como ejercicios (separados por comas). Ej.: ejercicio, practica, proyecto"))
        form.addRow(tr("Carpetas de ejercicios/prácticas:"), self.txt_prefixes)

        # Recursos.
        self.txt_resources = QLineEdit(self.config.resources_dir)
        self.txt_resources.setPlaceholderText(tr("Opcional. Ej.: 00 - Recursos"))
        self.txt_resources.setToolTip(tr("Carpeta con material del curso (plantillas, imágenes, proyectos...).\n"
                                      "Puede ser relativa a la carpeta del curso. Aparece como botón en 'Archivos relacionados'."))
        form.addRow(tr("Carpeta de recursos:"), self._with_button(self.txt_resources, "Seleccionar...", self._pick_resources))

        # Directorio de trabajo propio.
        self.txt_work = QLineEdit(self.config.work_dir)
        self.txt_work.setPlaceholderText(tr("Vacío = el de Opciones ({dir})", dir=self.data_manager.get_work_dir() or tr("no definido")))
        self.txt_work.setToolTip(tr("Dónde se copian los ejercicios/prácticas de este curso."))
        form.addRow(tr("Directorio de trabajo:"), self._with_button(self.txt_work, "Seleccionar...", self._pick_work))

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
    # GUARDAR / RESTABLECER
    # =================================================

    def _reset(self):
        defaults = CourseConfig()
        self.cmb_subject.setCurrentText(defaults.subject)
        self.txt_app.setText(defaults.app_path)
        self.txt_prefixes.setText(", ".join(defaults.exercise_prefixes))
        self.txt_resources.setText(defaults.resources_dir)
        self.txt_work.setText(defaults.work_dir)

    def _save(self):
        cfg = CourseConfig(
            subject=self.cmb_subject.currentText().strip(),
            app_path=self.txt_app.text().strip(),
            resources_dir=self.txt_resources.text().strip(),
            work_dir=self.txt_work.text().strip(),
        )
        prefixes = CourseConfig.parse_prefixes(self.txt_prefixes.text())
        if prefixes:
            cfg.exercise_prefixes = prefixes
        cfg.save(self.data_manager, self.course_path)
        self.config = cfg
        self.accept()
