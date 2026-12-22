"""
Función: Acciones sobre las carpetas de ejercicios.

Copiar los ejercicios de un capítulo al directorio de trabajo (con copia de
seguridad si ya había archivos) y abrirlos en el IDE, preguntando si se usa la
carpeta original del curso o la de trabajo. Antes estaba dentro de main_window.py.

También abre los "Archivos relacionados del Capítulo", preguntando si se usa la
aplicación del curso o la que el equipo tiene asignada a ese tipo de archivo.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
from typing import Optional

from PyQt6.QtWidgets import QMessageBox, QSpacerItem, QSizePolicy
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtCore import QUrl

from app.data.data_manager import DataManager
from app.logic.file_manager import FileManager
from app.logic import app_catalog
from app.logic.course_layout import is_exercise_dir
from app.logic.course_config import (CourseConfig, DEFAULT_EXERCISE_PREFIXES, OPEN_WITH_COURSE_APP, OPEN_WITH_SYSTEM,
                                     app_display_name)
from app.gui.dialogs.message_dialogs import show_info, ask_open_location, ask_open_file
from app.utils.helpers import natural_sort_key
from app.utils.i18n import tr, current_language
from app.utils.vlc_setup import external_launch

# Prefijos por defecto de las carpetas que se consideran "ejercicios" dentro de un capítulo (cada curso puede definir los suyos).
EXERCISE_PREFIXES = tuple(DEFAULT_EXERCISE_PREFIXES)

# =================================================
# FUNCIÓN FIND_EXERCISE_FOLDER (BUSCAR CARPETA)
# =================================================

# Devuelve la primera carpeta de ejercicios de un capítulo (orden natural) o None.

def find_exercise_folder(chapter_dir: str, prefixes=EXERCISE_PREFIXES) -> Optional[str]:
    try:
        for entry in sorted(os.listdir(chapter_dir), key=natural_sort_key):
            full_path = os.path.join(chapter_dir, entry)
            if os.path.isdir(full_path) and is_exercise_dir(entry, prefixes):
                return full_path
    except OSError:
        pass
    return None

# =================================================
# CLASE EXERCISEACTIONS
# =================================================

class ExerciseActions:

    def __init__(self, parent, data_manager: DataManager):
        self.parent = parent
        self.data_manager = data_manager
        # Última respuesta por (curso, extensión) en esta sesión: es el botón resaltado la próxima vez.
        self._last_choice = {}

    # Ruta destino: DirectorioTrabajo / NombreCurso / NombreCapítulo (None si no hay directorio de trabajo).
    # Se usa el directorio de trabajo propio del curso si lo tiene; si no, el global de Opciones.
    def _work_target_path(self, course_path: str, chapter_dir: str) -> Optional[str]:
        work_dir = CourseConfig.load(self.data_manager, course_path).work_dir or self.data_manager.get_work_dir()
        return FileManager.get_work_target_path(work_dir, course_path, chapter_dir)

    # =================================================
    # ABRIR EN IDE / APLICACIÓN DEL CURSO
    # =================================================

    # Orden: aplicación propia del curso, IDE de Opciones y, por último, VS Code ('code').
    def open_path_in_ide(self, path: str, course_path: str = "") -> None:
        app_path = CourseConfig.load(self.data_manager, course_path).app_path if course_path else ""
        if not FileManager.open_in_ide(path, app_path, self.data_manager.get_ide_path()):
            QMessageBox.warning(self.parent, tr("Aplicación no encontrada"),
                                tr("No se pudo abrir la aplicación ni un editor de código.\n"
                                "Configúrala en 'Configurar curso' o en 'Opciones'."))

    # =================================================
    # ARCHIVOS RELACIONADOS DEL CAPÍTULO
    # =================================================

    # Aplicación configurada para el curso: la propia o, si no tiene, la de Opciones. "" si no hay ninguna
    # disponible en este equipo (por ejemplo, una elegida en Windows al usar los datos en Linux).
    def configured_app(self, course_path: str) -> str:
        own = CourseConfig.load(self.data_manager, course_path).app_path if course_path else ""
        for candidate in (own, self.data_manager.get_ide_path()):
            if candidate and FileManager.build_open_command(candidate, course_path or "."):
                return candidate
        return ""

    # Abre un archivo relacionado. Si el curso tiene aplicación, pregunta con cuál abrirlo (salvo que se haya
    # pedido recordar la respuesta para ese tipo de archivo); si no, lo abre con la aplicación del equipo.
    def open_related_file(self, path: str, course_path: str) -> None:
        app_ref = self.configured_app(course_path)
        if not app_ref:
            self.open_with_system(path)
            return

        config = CourseConfig.load(self.data_manager, course_path)
        extension = os.path.splitext(path)[1].lower()
        choice = config.file_open_choices.get(extension)
        if choice is None:
            choice, remember = self._ask_how_to_open(path, extension, app_ref, course_path)
            if choice is None:
                return
            self._last_choice[(course_path, extension)] = choice
            if remember:
                config.file_open_choices[extension] = choice
                config.save(self.data_manager, course_path)

        if choice == OPEN_WITH_SYSTEM:
            self.open_with_system(path)
        elif not FileManager.open_in_ide(path, app_ref):
            QMessageBox.warning(self.parent, tr("Aplicación no encontrada"),
                                tr("No se pudo abrir el archivo con {app}.", app=app_display_name(app_ref)))

    def _ask_how_to_open(self, path: str, extension: str, app_ref: str, course_path: str):
        system = app_catalog.system_default_app(path, current_language())
        system_name, hint = "", ""
        if system is not None:
            system_name = system.name
            # Antes que los demás avisos: abrirlo pondría en marcha el archivo, que no suele ser lo que se busca.
            if system.runs_file:
                hint = (tr("Tu equipo no muestra este tipo de archivo: lo ejecuta con {app}.", app=system.name) if system.name
                        else tr("Tu equipo no muestra este tipo de archivo: lo ejecuta."))
            elif not system.name:
                hint = tr("Tu equipo no tiene una aplicación asignada para este tipo de archivo.")
            elif system.terminal:
                hint = tr("Tu equipo abre este tipo de archivo con {app}, que funciona dentro de una terminal: "
                          "es posible que no se vea ninguna ventana.", app=system.name)
        default = self._last_choice.get((course_path, extension), OPEN_WITH_COURSE_APP)
        return ask_open_file(self.parent, os.path.basename(path), extension, app_display_name(app_ref),
                             system_name, hint, default)

    # Con la aplicación que el equipo tiene asignada a ese tipo de archivo.
    @staticmethod
    def open_with_system(path: str) -> None:
        if not FileManager.open_with_system(path):
            with external_launch():
                QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # Pregunta si abrir la carpeta original o la de trabajo. Si se elige la de trabajo y aún no tiene archivos, ofrece copiarlos primero.
    def open_exercises(self, exercises_path: str, chapter_dir: str, course_path: str) -> None:
        choice = ask_open_location(self.parent)
        if choice is None:
            return
        if choice == "original":
            self.open_path_in_ide(exercises_path, course_path)
            return

        target_path = self._work_target_path(course_path, chapter_dir)
        if not target_path:
            QMessageBox.warning(self.parent, tr("Aviso"), tr("No has configurado un Directorio de Trabajo en Opciones."))
            return

        if FileManager.target_exists_and_not_empty(target_path):
            self.open_path_in_ide(target_path, course_path)
            return

        msg_box = QMessageBox(self.parent)
        msg_box.setWindowTitle(tr("Archivos no encontrados"))
        msg_box.setText(tr("No ha copiado los ejercicios a su directorio de trabajo."))
        msg_box.setInformativeText(tr("¿Desea copiarlos ahora mismo?"))
        msg_box.setIcon(QMessageBox.Icon.Question)
        btn_yes = msg_box.addButton(tr("Copiar"), QMessageBox.ButtonRole.AcceptRole)
        msg_box.addButton(tr("Cancelar"), QMessageBox.ButtonRole.RejectRole)
        msg_box.exec()

        if msg_box.clickedButton() == btn_yes and self.copy_to_work_dir(exercises_path, chapter_dir, course_path):
            self.open_path_in_ide(target_path, course_path)

    # =================================================
    # COPIAR AL DIRECTORIO DE TRABAJO
    # =================================================

    # Copia el CONTENIDO de la carpeta de ejercicios al destino. Si ya hay archivos, ofrece moverlos a una carpeta de respaldo antes de copiar. Devuelve True si se copió.
    def copy_to_work_dir(self, source_path: str, chapter_dir: str, course_path: str) -> bool:
        target_path = self._work_target_path(course_path, chapter_dir)
        if not target_path:
            QMessageBox.warning(self.parent, tr("Configuración Faltante"),
                                tr("No has definido un 'Directorio de Trabajo' válido en Opciones.\n"
                                "Por favor configúralo antes de copiar."))
            return False

        backup_name = None
        if FileManager.target_exists_and_not_empty(target_path):
            if not self._confirm_overwrite(target_path):
                return False
            try:
                backup_name = FileManager.create_backup(target_path)
            except OSError as e:
                QMessageBox.critical(self.parent, tr("Error de Backup"),
                                     tr("No se pudo crear el respaldo de los archivos existentes.\n"
                                        "La operación se ha cancelado para proteger tus datos.") +
                                     "\n\n" + tr("Error: {error}", error=e))
                return False

        try:
            FileManager.copy_directory_content(source_path, target_path)
        except OSError as e:
            QMessageBox.critical(self.parent, tr("Error de Copia"), tr("No se pudo copiar: {error}", error=e))
            return False

        final_msg = tr("Ejercicios copiados correctamente.")
        if backup_name:
            final_msg += "\n\n" + tr("(Tus archivos anteriores se guardaron en la carpeta: '{name}')", name=backup_name)
        show_info(self.parent, tr("Éxito"), final_msg)
        return True

    def _confirm_overwrite(self, target_path: str) -> bool:
        msg = QMessageBox(self.parent)
        msg.setWindowTitle(tr("Archivos existentes detectados"))
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setText(tr("Ya existen archivos en el directorio destino:") + "\n\n" + target_path)
        msg.setInformativeText(
            tr("¿Qué desea hacer?\n\n"
            "• Sobrescribir (Crear Backup): Mueve tus archivos actuales a una carpeta de respaldo y copia los nuevos.\n"
            "• Cancelar: No hace nada.")
        )
        # Forzar un ancho mínimo para que la ruta no quede cortada.
        layout = msg.layout()
        layout.addItem(QSpacerItem(600, 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding),
                       layout.rowCount(), 0, 1, layout.columnCount())

        btn_backup = msg.addButton(tr("Sobrescribir (Con Backup)"), QMessageBox.ButtonRole.AcceptRole)
        msg.addButton(tr("Cancelar"), QMessageBox.ButtonRole.RejectRole)
        msg.exec()
        return msg.clickedButton() == btn_backup
