#!/usr/bin/env python3
"""
Función: Es el punto de entrada de la aplicación.

Configura el entorno (especialmente para el VLC VideoLAN), abre la ventana principal
(MainWindow.py), muestra la bienvenida la primera vez y reabre el último curso (o la biblioteca).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import sys
import os
import logging

# 1. Registro de mensajes (consola + reproductor.log junto a los datos del usuario).
from app.utils.paths import get_app_data_dir
from app.utils.logger import setup_logging
setup_logging(get_app_data_dir())
log = logging.getLogger("main")

# 2. Configuración de entorno de VLC (debe hacerse ANTES de importar 'vlc').
from app.utils.vlc_setup import setup_vlc_environment
if not setup_vlc_environment():
    log.warning("No se encontró la carpeta 'vlc' del proyecto; se usará el VLC instalado en el sistema.")

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QTranslator, QLocale, QLibraryInfo

# 'MainWindow' importa 'vlc'. Si libVLC no está instalada (caso típico en Linux), python-vlc lanza
# una excepción al importarse; se guarda para avisar al usuario con un cuadro de diálogo en lugar de
# cerrar la aplicación sin explicación.
try:
    from app.gui.main_window import MainWindow
    VLC_IMPORT_ERROR = None
except (ImportError, OSError, NotImplementedError, AttributeError) as e:
    MainWindow = None
    VLC_IMPORT_ERROR = e
    log.exception("No se pudo cargar libVLC")

# Importar DataManager para acceder a la configuración antes de la ventana principal.
from app.data.data_manager import DataManager
from app.utils.i18n import tr, set_language

# =================================================
# FUNCIÓN PRINCIPAL (MAIN)
# =================================================

# Punto de entrada de la aplicación.

# 1. Abre los datos del usuario, fija el idioma y configura la aplicación Qt (traducción de Qt e icono).
# 2. Avisa si los datos estaban dañados.
# 3. Muestra la ventana principal (y la bienvenida, solo la primera vez).
# 4. Reabre el último curso o, si no hay ninguno, la biblioteca.

def main():
    # Qt 6 ya escala automáticamente en pantallas de alta resolución (QT_AUTO_SCREEN_SCALE_FACTOR era de Qt 5).
    app = QApplication(sys.argv)

    # Sin libVLC no se puede reproducir nada: explicar cómo instalarla y salir.
    if VLC_IMPORT_ERROR is not None:
        from app.utils.vlc_setup import install_hint
        hint = install_hint("vlc")
        QMessageBox.critical(
            None, "Reproductor de Cursos",
            "No se encontró la librería de VLC (libVLC), necesaria para reproducir vídeos.\n\n"
            f"Solución: {hint}\n\nDetalle: {VLC_IMPORT_ERROR}"
        )
        sys.exit(1)

    # 1. Datos del usuario (se crean una sola vez y se entregan a la ventana principal).
    data_manager = DataManager()

    # Idioma de la interfaz: debe fijarse ANTES de crear cualquier ventana (los textos se traducen al construirlas).
    language = set_language(data_manager.get_setting("language", "es"))

    # Metadatos de la instancia de la aplicación.
    app.setApplicationName(tr("Reproductor de Cursos"))
    # En Linux, asocia la ventana a su lanzador "ReproductorCursos.desktop" (icono correcto en el dock/barra de tareas).
    app.setDesktopFileName("ReproductorCursos")
    app.setOrganizationName("JLMLSoft")

    # Traducción de los textos propios de Qt al idioma elegido (menús contextuales de los campos de texto, botones "OK/Cancel" de los diálogos estándar, selector de color...).
    # Se guarda la referencia en 'app' para que el traductor no sea destruido por el recolector de basura.
    app._qt_translator = QTranslator(app)
    if app._qt_translator.load(QLocale(language), "qtbase", "_",
                               QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(app._qt_translator)

    # Configuración del icono de la ventana y barra de tareas.
    from app.gui.app_icon import app_icon
    app.setWindowIcon(app_icon())

    # Si el archivo de datos estaba dañado, avisar y decir dónde quedó la copia.
    if data_manager.recovered_backup_path:
        QMessageBox.warning(
            None, tr("Datos de usuario dañados"),
            tr("No se pudo leer el archivo de datos (progreso, apuntes y configuración), "
               "por lo que la aplicación empezará con datos vacíos.\n\n"
               "Se guardó una copia del archivo dañado en:") + "\n" +
            str(data_manager.recovered_backup_path)
        )

    # 2. La ventana principal se abre directamente (ya no se exige elegir una carpeta antes).
    try:
        window = MainWindow(data_manager)
    except RuntimeError as e:  # libVLC instalada pero sin poder iniciarse (p. ej. faltan sus plugins).
        log.exception("No se pudo iniciar el reproductor")
        QMessageBox.critical(None, "Reproductor de Cursos", str(e))
        sys.exit(1)
    window.show()

    # 3. Bienvenida: solo la primera vez que se usa la aplicación.
    if not data_manager.get_setting("welcome_shown", False):
        QMessageBox.information(
            window, tr("¡Bienvenido(a)!"),
            tr("¡Hola! ¡Bienvenido(a) al Reproductor de Cursos!\n\n"
            "Esta aplicación ha sido desarrollada íntegramente en Python, con la biblioteca "
            "PyQt6 y la librería multimedia VLC.\n\n"
            "En la Biblioteca (Alt + B) puedes añadir la carpeta donde guardas tus cursos: "
            "se encontrarán todos los que haya dentro y se recordarán con su progreso. "
            "También puedes abrir un curso suelto con «Abrir Curso...» o una carpeta de "
            "grabaciones con «Abrir Audios...».\n\n"
            "¡Que lo disfrutes!")
        )
        data_manager.set_setting("welcome_shown", True)

    # 4. Reabrir el último curso o, si no hay ninguno, mostrar la biblioteca.
    window.start()

    # Iniciar el bucle de eventos de Qt
    sys.exit(app.exec())

# =================================================
# ENTRY POINT
# =================================================

if __name__ == "__main__":
    main()