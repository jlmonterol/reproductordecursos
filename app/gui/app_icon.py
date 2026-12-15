"""
Función: Icono de la aplicación.

El .ico solo trae una imagen de 512x512. En Linux (X11/XWayland) Qt no puede poner un icono tan
grande en la ventana y lo descarta sin avisar, así que se entrega también en tamaños pequeños.

"""

import os

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap

from app.utils.paths import resource_path

ICON_SIZES = (16, 24, 32, 48, 64, 128)


def app_icon() -> QIcon:
    icon_path = resource_path("ReproductorCursos.ico")
    if not os.path.exists(icon_path):
        return QIcon()
    source = QPixmap(icon_path)
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(source.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
    icon.addPixmap(source)  # Tamaño original para Windows y pantallas de alta resolución.
    return icon
