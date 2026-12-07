"""
Función: Es el punto de entrada de la aplicación.

Configura el entorno (especialmente para el VLC VideoLAN), muestra el mensaje de bienvenida,
pide al usuario que seleccione la carpeta raíz del curso e inicia la ventana principal (MainWindow.py).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import sys
import os
import logging

# 1. Registro de mensajes (consola + reproductor.log junto a los datos del usuario).
from app.utils.paths import get_app_data_dir, resource_path
from app.utils.logger import setup_logging
setup_logging(get_app_data_dir())
log = logging.getLogger("main")

# 2. Configuración de entorno de VLC (debe hacerse ANTES de importar 'vlc').
from app.utils.vlc_setup import setup_vlc_environment
if not setup_vlc_environment():
    log.warning("No se encontró la carpeta 'vlc' del proyecto; se usará el VLC instalado en el sistema.")

from PyQt6.QtWidgets import QApplication, QMessageBox, QFileDialog
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import QTranslator, QLocale, QLibraryInfo
from app.gui.main_window import MainWindow

# Importar DataManager para acceder a la configuración antes de la ventana principal.
from app.data.data_manager import DataManager

# =================================================
# FUNCIÓN PRINCIPAL (MAIN)
# =================================================

# Punto de entrada de la aplicación.

# 1. Configura la aplicación Qt.
# 2. Muestra un mensaje de bienvenida obligatorio.
# 3. Obliga al usuario a seleccionar un directorio de curso.
# 4. Inicia la ventana principal solo si se seleccionó una ruta válida.

def main():
    # Qt 6 ya escala automáticamente en pantallas de alta resolución (QT_AUTO_SCREEN_SCALE_FACTOR era de Qt 5).
    app = QApplication(sys.argv)
    
    # Metadatos de la instancia de la aplicación.
    app.setApplicationName("Reproductor de Cursos")
    app.setOrganizationName("JLMLSoft")

    # Traducción al español de los textos propios de Qt (menús contextuales de los campos de texto, botones "OK/Cancel" de los diálogos estándar, selector de color...).
    # Se guarda la referencia en 'app' para que el traductor no sea destruido por el recolector de basura.
    app._qt_translator = QTranslator(app)
    if app._qt_translator.load(QLocale("es"), "qtbase", "_",
                               QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(app._qt_translator)

    # Configuración del icono de la ventana y barra de tareas.
    icon_path = resource_path("ReproductorCursos.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    # 1. Mensaje de bienvenida
    
    msg = QMessageBox()
    msg.setWindowTitle("¡Información Importante!")
    msg.setIcon(QMessageBox.Icon.Information)
    msg.setText(
        "¡Hola! ¡Bienvenido(a)!\n\n"
        "Este aplicativo ha sido desarrollado íntegramente en Python, utilizando la biblioteca "
        "PyQt6 y la librería multimedia VLC.\n\n"
        "Al presionar el botón \"Aceptar\", deberá localizar y seleccionar el directorio principal "
        "donde se encuentre el curso de programación o las grabaciones de audio. Es importante "
        "elegir la raíz del directorio y no alguno de sus subdirectorios.\n\n"
        "¡Que lo disfrutes!"
    )
    msg.addButton("Aceptar", QMessageBox.ButtonRole.AcceptRole)
    btn_cancel = msg.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    msg.exec()

    if msg.clickedButton() == btn_cancel:
        sys.exit(0)

    # 2. Inicializar DataManager para obtener la última ruta. (Persistencia).
    # Se crea una sola vez y se entrega a la ventana principal.
    data_manager = DataManager()

    # Si el archivo de datos estaba dañado, avisar y decir dónde quedó la copia.
    if data_manager.recovered_backup_path:
        QMessageBox.warning(
            None, "Datos de usuario dañados",
            "No se pudo leer el archivo de datos (progreso, apuntes y configuración), "
            "por lo que la aplicación empezará con datos vacíos.\n\n"
            "Se guardó una copia del archivo dañado en:\n"
            f"{data_manager.recovered_backup_path}"
        )

    # Necesitamos leer la última ruta guardada (last_open_dir) antes de crear la ventana principal.
    last_dir = data_manager.get_last_open_dir()

    # 3. Cuador de diálogo de selección de carpeta (usando last_dir).
    initial_path = QFileDialog.getExistingDirectory(None, "Selecciona el directorio raíz del curso", last_dir)
    
    if not initial_path:
        sys.exit(0)

    # 4. Iniciar Ventana Principal pasando la ruta seleccionada.
    # Aquí ya tenemos una ruta válida, así que instanciamos y mostramos la UI completa.
    window = MainWindow(data_manager)
    window.set_course_path_init(initial_path)
    window.show()
    
    # Iniciar el bucle de eventos de Qt
    sys.exit(app.exec())

# =================================================
# ENTRY POINT
# =================================================

if __name__ == "__main__":
    main()