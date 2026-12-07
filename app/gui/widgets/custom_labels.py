"""
Función: Etiquetas personalizadas que detectan clics (como la imagen del curso o el link del correo).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import logging

from PyQt6.QtWidgets import QLabel
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from app.utils.i18n import tr

log = logging.getLogger(__name__)

# Extensiones de imagen aceptadas para la miniatura del curso.
COURSE_IMAGE_EXTS = (".png", ".jpg", ".jpeg")

# =================================================
# CLASE COURSEIMAGELABEL (IMAGEN DE CURSO)
# =================================================

# QLabel especializada para mostrar la miniatura del curso.
# Emite una señal personalizada 'doubleClicked' para permitir acciones adicionales (como mostrar info.txt) al hacer doble clic.

class CourseImageLabel(QLabel):
    # Señal personalizada que no trae QLabel por defecto
    doubleClicked = pyqtSignal()

    # =================================================
    # CARGAR IMAGEN DEL CURSO (LOAD_FROM_FOLDER)
    # =================================================

    # Busca una imagen (png/jpg) en la raíz del curso. Prioriza la que contenga 'imagencurso' en el nombre; si no hay, usa la primera en orden alfabético.

    def load_from_folder(self, path: str) -> None:
        self.clear()
        self.setText(tr("Sin img"))

        try:
            image_files = sorted(f for f in os.listdir(path)
                                 if os.path.splitext(f)[1].lower() in COURSE_IMAGE_EXTS)
        except OSError as e:
            log.warning("No se pudo leer la carpeta del curso para buscar la imagen: %s", e)
            return

        if not image_files:
            return

        target = next((f for f in image_files if "imagencurso" in f.lower()), image_files[0])
        pixmap = QPixmap(os.path.normpath(os.path.join(path, target)))

        if pixmap.isNull():
            log.warning("Se encontró %s pero no se pudo cargar (¿archivo corrupto?).", target)
            return

        self.setPixmap(pixmap.scaled(self.width(), self.height(), Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))

    # =================================================
    # EVENTO DOBLE CLIC (MOUSEDOUBLECLICKEVENT)
    # =================================================

    # Si el usuario hace doble clic izquierdo, emite nuestra señal personalizada para que la ventana principal reaccione.

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)

# =================================================
# CLASE EMAILLABEL (ENLACES DE CORREO)
# =================================================

# QLabel que muestra un enlace (mailto: o http:) y lo abre con el navegador/cliente por defecto.
# QLabel fija el color del enlace al crear el texto, por eso el color se indica explícitamente con set_link_color() al cambiar de tema.

class EmailLabel(QLabel):

    def __init__(self, href: str, text: str, parent=None):
        super().__init__(parent)
        self._href = href
        self._text = text
        self.setOpenExternalLinks(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_link_color("")

    def set_link_color(self, color: str):
        style = f' style="color: {color};"' if color else ""
        self.setText(f'<a href="{self._href}"{style}>{self._text}</a>')
