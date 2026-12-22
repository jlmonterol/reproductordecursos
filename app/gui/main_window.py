"""
Función: La ventana principal y orquestador central.

Es el archivo más grande e importante. Conecta todo: crea los paneles, botones, menús y conecta
las acciones (clics) con la lógica (reproducir, pausar, guardar nota). Gestiona los eventos del
teclado (atajos) y la disposición general.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import sys
import datetime
import logging
from typing import Optional


# Importamos todos los widgets necesarios de PyQt6

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QTreeWidget, QTreeWidgetItemIterator, QLabel, QPushButton, QSlider, QFrame, QCheckBox, QProgressBar,
    QTextBrowser, QScrollArea, QFileDialog, QMessageBox,
    QApplication, QSizePolicy, QDialog, QTabWidget, QAbstractItemView
)
from PyQt6.QtCore import Qt, QSize, QEvent, QTimer, QUrl, QByteArray, QProcess
from PyQt6.QtGui import QIcon, QDesktopServices, QKeySequence, QShortcut, QCursor, QTextCursor, QColor

# Importaciones de NUESTRA arquitectura

from app.config import (VIDEO_EXTS, AUDIO_EXTS, APP_NAME, DEFAULT_VOLUME, STUDY_SAVE_MS,
                        AUTHOR, CONTACT_EMAIL, FOOTER_EMAIL_SUBJECT, COPYRIGHT_YEAR)
from app.utils.paths import resource_path
from app.utils.helpers import (format_ms_to_time, format_playback_rate, clean_title_text, format_date_name, text_to_html_link,
                               safe_relpath, get_media_path, natural_sort_key)
from app.data.data_manager import DataManager
from app.logic.player_ctrl import PlayerController
from app.logic.scanner import CourseScanner
from app.logic.pomodoro import PomodoroTimer
from app.logic.library import summarize_course
from app.logic.course_config import CourseConfig, app_display_name
from app.logic.study_tracker import StudyTracker
from app.logic.study_stats import format_duration, goal_for_day
from app.logic.playback_memory import (position_to_save, can_resume, reached_auto_complete,
                                       RESUME_ALWAYS, RESUME_NEVER)

# Widgets y Diálogos Propios

from app.gui.widgets.exercise_widget import ExerciseWidget
from app.gui.widgets.video_widget import VideoWidget
from app.gui.widgets.custom_labels import CourseImageLabel, EmailLabel
from app.gui.widgets.notes_editor import NotesEditor
from app.gui.dialogs.about_dialog import AboutDialog
from app.gui.dialogs.options_dialog import OptionsDialog
from app.gui.dialogs.pomodoro_dialog import PomodoroDialog
from app.gui.dialogs.test_dialog import TestEvaluationDialog
from app.gui.dialogs.export_dialog import ExportNotesDialog
from app.gui.dialogs.library_dialog import LibraryDialog
from app.gui.dialogs.course_settings_dialog import CourseSettingsDialog
from app.gui.dialogs.study_dialog import StudyDialog
from app.gui.dialogs.search_dialog import SearchDialog
from app.gui.dialogs.message_dialogs import (show_info, ask_confirmation, ask_resume, ask_unsaved_notes,
                                             NOTES_SAVE, NOTES_CANCEL, show_course_info as show_course_info_dialog)
from app.gui.dialogs.note_versions_dialog import NoteVersionsDialog
from app.gui.exercise_actions import ExerciseActions, find_exercise_folder
from app.logic.course_layout import is_exercise_dir
from app.gui.tree_manager import CourseTreeManager
from app.gui.app_icon import app_icon
from app.gui.styles import apply_theme, slider_qss, title_color, time_label_color, link_color
from app.utils.i18n import tr

log = logging.getLogger(__name__)

# El panel derecho pasó de 3 a 2 secciones; con una clave nueva no se aplica la posición guardada de la versión anterior.
RIGHT_SPLITTER_KEY = "right_splitter_v2"

# Apuntes: un borrado de todo el texto, o de más de la mitad (en apuntes de al menos 20 caracteres), no se guarda solo.
BIG_DELETION_MIN_CHARS = 20
BIG_DELETION_RATIO = 0.5
UNSAVED_COLOR = "#e08a00"   # Naranja del aviso "apuntes sin guardar".
CONTROL_GROUP_GAP = 14      # Espacio (px) a cada lado de los separadores de los botones del reproductor.

# Posición de las pestañas de la parte inferior derecha.
DESC_TAB, NOTES_TAB = 0, 1

NO_DESCRIPTION = "Sin descripción."  # Se traduce al mostrarla (ver _render_description).

# Tipos de ítem del árbol que son reproducibles ("media" = vídeo, "audio" = grabación).
MEDIA_TYPES = ("media", "audio")

# =================================================
# CLASE MAINWINDOW (VENTANA PRINCIPAL)
# =================================================

# Esta es la clase maestra de la aplicación. Hereda de QMainWindow.
# Coordina la UI, el reproductor de video, la base de datos y la lógica de negocio.

class MainWindow(QMainWindow):

    # =================================================
    # CONSTRUCTOR (__INIT__)
    # =================================================

    # Inicializa los controladores, carga la configuración guardada,
    # construye la interfaz gráfica y conecta las señales (eventos).

    def __init__(self, data_manager: Optional[DataManager] = None):
        super().__init__()

        # 1. Inicializar Lógica y Datos.
        # Se reutiliza el DataManager creado en main.py (si se pasa) para no leer el archivo dos veces ni perder el aviso de archivo dañado.

        self.data_manager = data_manager or DataManager()
        self.player = PlayerController()

        # Tiempo de estudio (base del calendario): se mide mientras se reproduce y se guarda cada STUDY_SAVE_MS.
        self.study_tracker = StudyTracker(self.data_manager.add_study_time)
        self.study_save_timer = QTimer(self)
        self.study_save_timer.setInterval(STUDY_SAVE_MS)
        self.study_save_timer.timeout.connect(self.study_tracker.flush)
        self.study_save_timer.timeout.connect(self._on_study_time_saved)
        self.study_save_timer.timeout.connect(self._save_position)
        self.study_save_timer.start()
        self.study_dialog = None
        self._notes_baseline = 0          # Longitud del apunte al abrirlo o guardarlo (para detectar borrados grandes).
        self._version_on_next_save = False
        self._unsaved_item = None         # Ítem del árbol que muestra el icono de "apuntes sin guardar".
        self._unsaved_icon = QIcon(resource_path(os.path.join("assets", "images", "unsaved_notes.svg")))
        self.search_dialog = None   # Ventana Buscar (no modal; se crea al abrirla por primera vez).
        self._forced_start_ms = None  # Si no es None, el próximo medio empieza aquí sin preguntar (resultados de búsqueda).

        # Marcado automático como visto (Opciones): (activado, porcentaje). '_auto_complete_done' evita repetirlo en el mismo medio.
        self.auto_complete = self.data_manager.get_auto_complete()
        self._auto_complete_done = True

        self.player.set_volume(self.data_manager.get_setting("volume", DEFAULT_VOLUME))
        self.is_audio_mode = False

        # Acciones sobre carpetas de ejercicios (copiar al directorio de trabajo / abrir en el IDE).
        self.exercise_actions = ExerciseActions(self, self.data_manager)

        # Pantalla completa: autoocultado de controles y sondeo del ratón.
        self._fs_hide_timer = QTimer(self)
        self._fs_hide_timer.setSingleShot(True)
        self._fs_hide_timer.timeout.connect(self._hide_fullscreen_controls)
        self._fs_mouse_timer = QTimer(self)
        self._fs_mouse_timer.setInterval(250)
        self._fs_mouse_timer.timeout.connect(self._poll_fullscreen_mouse)
        self._last_cursor_pos = None

        # Modos de reproducción (botones "Repetir" y "Reproducción continua").
        self.repeat_enabled = False
        self.continuous_enabled = False

        # Variables de estado interno.
        self.course_path = ""
        self.course_config = CourseConfig() # Configuración propia del curso abierto (temática, aplicación, carpetas...).
        self.current_media_info = {} # Diccionario con info del video actual.
        self.desc_text = None # Texto de la descripción del medio actual (se repinta al cambiar de tema).

        # Cargar preferencia de tema guardada (Oscuro/Claro)
        self.dark_mode = (self.data_manager.get_theme() == "dark")
        self.is_video_fullscreen = False

        # Timer para la cuenta regresiva (Reproducción continua).
        self.countdownTimer = QTimer()
        self.countdownTimer.setInterval(1000) # 1 segundo
        self.countdownTimer.timeout.connect(self._on_countdown_tick)
        self.countdown_remaining = 0
        self.next_item_candidate = None

        # Configuración Lógica Pomodoro.
        self.pomodoro_logic = PomodoroTimer()

        # Conectar señales del motor Pomodoro a métodos de la ventana.
        self.pomodoro_logic.tick.connect(self._on_pomodoro_tick)
        self.pomodoro_logic.phase_changed.connect(self._on_pomodoro_phase)
        self.pomodoro_logic.finished.connect(self._on_pomodoro_finished)
        self.pomodoro_logic.stopped.connect(self._on_pomodoro_stopped)
        # Implementación para conectart la señal de Pausa.
        self.pomodoro_logic.paused_status.connect(self._on_pomodoro_paused_status)
        # Variable para validar si Pomodoro está activo.
        self.is_pomodoro_active = False
        # Variable para guardar si debemos pausar video.
        self.pomodoro_pause_video = False

        # Timer para efecto visual de parpadeo (Pausa Pomodoro).
        self.blink_timer = QTimer(self)
        self.blink_timer.setInterval(500) # 500ms
        self.blink_timer.timeout.connect(self._blink_pomodoro_label)
        self.blink_label_visible = True

        # Configuración Base de la Ventana.
        self.setWindowTitle(APP_NAME)
        # Tamaño por defecto (se sobrescribirá si hay datos guardados).
        self.resize(1200, 720)
        self.setWindowIcon(app_icon())

        # 2. Construir Interfaz (Método Gigante).

        self.setup_ui()

        # Delegar la gestión del árbol al TreeManager.
        self.tree_manager = CourseTreeManager(self.tree, self.data_manager, self.dark_mode)

        # 3. Conectar Señales del Reproductor (PlayerController).

        # Conectamos eventos del VLC (cambio de tiempo, fin de video) a la UI.
        self.player.time_changed.connect(self._on_player_time_changed)
        self.player.position_changed.connect(self._on_player_position_changed)
        self.player.play_state_changed.connect(self._on_player_state_changed)
        self.player.play_state_changed.connect(self.study_tracker.set_playing)
        self.player.finished.connect(self._on_player_finished)

        # 4. Vincular el VideoWidget con el Player.

        # Esto le dice a VLC "pinta el video dentro de este widget negro".
        self.player.set_video_output(self.videoWidget)

        # 5. Aplicar Tema Inicial (paleta, hoja de estilo global, iconos, títulos y slider).
        self._apply_theme()
        self._update_today_line()

        # 6. Restaurar estado previo (Posición de ventana, tamaño de paneles)
        self._restore_ui_state()
        if self.data_manager.get_setting("sidebar_hidden", False):
            self.left_panel.hide()
            self.btn_sidebar.setChecked(True)

        # 7. Inicializar atajos de teclado (Shortcuts)
        self.setup_shortcuts()

    # =================================================
    # DIÁLOGO DE EXPORTACIÓN (SHOW_EXPORT_DIALOG)
    # =================================================

    def show_export_dialog(self):
        # Guardar antes los cambios pendientes para que la exportación incluya lo último escrito.
        self._save_notes_if_modified()

        # get_media_path cubre también los audios (que guardan la ruta en "audio_path"; antes daba KeyError).
        current_vid = get_media_path(self.current_media_info) or None

        dlg = ExportNotesDialog(self, self.data_manager, self.course_path, current_vid)
        dlg.exec()

    # =================================================
    # EVENTO CIERRE DE VENTANA (CLOSEEVENT)
    # =================================================

    # Se ejecuta automáticamente al cerrar la app.
    # Guarda la geometría de la ventana y la posición de los divisores (splitters) para que al abrirla de nuevo esté igual.

    def closeEvent(self, event):
        # Tras importar una copia no se guarda nada: los datos de esta sesión ya no corresponden.
        if getattr(self, "_data_replaced", False):
            super().closeEvent(event)
            return

        # 0. No perder apuntes sin guardar, el tiempo de estudio, el punto donde se dejó el medio ni el volumen elegido.
        if not self._resolve_pending_notes():
            event.ignore()
            return
        self._save_position()
        self.study_tracker.set_playing(False)
        self.study_tracker.flush(force=True)
        self.data_manager.set_setting("volume", self.player.get_volume())

        # Si se cierra en pantalla ampliada, se restaura antes para guardar la geometría normal.
        if self.is_video_fullscreen:
            self.toggle_fullscreen()

        # 1. Guardar Geometría (Tamaño y Posición)
        geo = self.saveGeometry().toHex().data().decode('utf-8')
        self.data_manager.set_window_geometry(geo)
        # 2. Guardar Estado de Paneles (Splitters)
        main_state = self.main_splitter.saveState().toHex().data().decode('utf-8')
        self.data_manager.set_splitter_state("main_splitter", main_state)
        # Splitter Derecho (Video vs Notas)
        right_state = self.right_splitter.saveState().toHex().data().decode('utf-8')
        self.data_manager.set_splitter_state(RIGHT_SPLITTER_KEY, right_state)
        # Continuar con el cierre normal
        super().closeEvent(event)

    # =================================================
    # FILTRO DE EVENTOS (EVENTFILTER)
    # =================================================

    # Permite interceptar eventos antes de que lleguen a los widgets hijos.
    # Se usa aquí para:
    # - Detectar el DOBLE CLIC DERECHO en el árbol (marcar visto).
    # - Dejar que el árbol use las flechas para navegar cuando tiene el foco (si no, los atajos globales de buscar/volumen se las "robaban"). Al reproducir un medio el foco pasa al vídeo, así que las flechas vuelven a controlar la reproducción.

    def eventFilter(self, watched, event):
        if watched == self.tree and event.type() == QEvent.Type.ShortcutOverride:
            if (event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right)
                    and event.modifiers() == Qt.KeyboardModifier.NoModifier):
                event.accept()
                return True

        # Detectar doble clic derecho en el área visual del árbol.
        if watched == self.tree.viewport():
            if event.type() == QEvent.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.RightButton:
                    item = self.tree.itemAt(event.pos())
                    if item:
                        self._toggle_item_completion(item)
                        return True

        return super().eventFilter(watched, event)

    # =================================================
    # LÓGICA DE CUENTA REGRESIVA (_ON_COUNTDOWN_TICK)
    # =================================================

    # Maneja la lógica de "Reproducción Continua". Muestra un aviso en pantalla antes de saltar al siguiente video automáticamente.

    def _cancel_countdown(self):
        if self.countdownTimer.isActive():
            self.countdownTimer.stop()
        self.countdownLabel.setVisible(False)
        self.next_item_candidate = None

    # Se ejecuta cada segundo cuando hay una cuenta regresiva; si llega a cero, reproduce el siguiente video.
    def _on_countdown_tick(self):
        self.countdown_remaining -= 1

        if self.countdown_remaining > 0:
            self.countdownLabel.setText(
                tr("Reproducción continua: siguiente vídeo/audio en {n} segundos...", n=self.countdown_remaining)
            )
        else:
            # Tiempo cumplido: Saltar al siguiente.
            self._cancel_countdown()

            # Ejecutar el siguiente video (el candidato calculado al terminar o, si no hay, el siguiente del árbol).
            item = self.next_item_candidate or self._adjacent_media_item(+1)
            self._play_item(item)

    # =================================================
    # NAVEGACIÓN ENTRE PISTAS (ANTERIOR / SIGUIENTE)
    # =================================================

    # Recorre el árbol en orden y devuelve solo los nodos reproducibles (vídeo/audio).
    def _media_items(self):
        items = []
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item = iterator.value()
            data = item.data(0, Qt.ItemDataRole.UserRole)
            if data and data.get("type") in MEDIA_TYPES:
                items.append(item)
            iterator += 1
        return items

    # Devuelve el nodo reproducible anterior (step=-1) o siguiente (step=+1) al actual, o None.
    def _adjacent_media_item(self, step: int):
        current_path = get_media_path(self.current_media_info)
        if not current_path:
            return None
        items = self._media_items()
        for index, item in enumerate(items):
            if get_media_path(item.data(0, Qt.ItemDataRole.UserRole)) == current_path:
                target = index + step
                return items[target] if 0 <= target < len(items) else None
        return None

    # Ítem del árbol que corresponde a un archivo (o None).
    def _media_item_for(self, path: str):
        if not path:
            return None
        for item in self._media_items():
            if get_media_path(item.data(0, Qt.ItemDataRole.UserRole)) == path:
                return item
        return None

    # Selecciona un nodo en el árbol y lo reproduce.
    def _play_item(self, item) -> bool:
        if item is None:
            return False
        self.tree.setCurrentItem(item)
        return self.load_media(item.data(0, Qt.ItemDataRole.UserRole)) is not False

    def play_next(self):
        self._cancel_countdown()
        self._play_item(self._adjacent_media_item(+1))

    def play_previous(self):
        self._cancel_countdown()
        self._play_item(self._adjacent_media_item(-1))

    # =================================================
    # CONFIGURACIÓN DE UI (SETUP_UI)
    # =================================================

    # Construye toda la estructura visual: Paneles, Botones, Sliders, Layouts.
    # Los colores de cada tema se aplican después en _apply_theme().

    def setup_ui(self):
        # 1. Splitter Principal (Divide Panel Izquierdo / Panel Derecho)
        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.setCentralWidget(self.main_splitter)

        # --- PANEL IZQUIERDO (Navegación) --- #

        self.left_panel = QWidget()
        left_layout = QVBoxLayout(self.left_panel)

        # Botones Superiores (Abrir, Opciones, Pomodoro...).

        # Fila 1 (Biblioteca, Abrir Curso y Abrir Audios).
        row1 = QHBoxLayout()
        self.btn_library = QPushButton(tr("Biblioteca"))
        self.btn_library.setToolTip(tr("Biblioteca de cursos: todos tus cursos con su progreso. (Alt + B)"))
        self.btn_library.clicked.connect(self.show_library)

        self.btn_open_course = QPushButton(tr("Abrir Curso..."))
        self.btn_open_course.setToolTip(tr("Seleccionar directorio raíz del curso de video. (Alt + C)"))
        self.btn_open_course.clicked.connect(self.change_course)

        self.btn_open_audio = QPushButton(tr("Abrir Audios..."))
        self.btn_open_audio.setToolTip(tr("Seleccionar directorio de grabaciones/audios. (Alt + A)"))
        self.btn_open_audio.clicked.connect(self.change_audios)

        self.btn_study = QPushButton(tr("Estudio"))
        self.btn_study.setToolTip(tr("Calendario, estadísticas y planificación de tu tiempo de estudio. (Alt + L)"))
        self.btn_study.clicked.connect(self.show_study)

        self.btn_search = QPushButton(tr("Buscar"))
        self.btn_search.setToolTip(tr("Buscar en nombres de vídeos/audios, secciones, apuntes y descripciones del curso "
                                      "actual o de toda la biblioteca. (Ctrl + F)"))
        self.btn_search.clicked.connect(self.show_search)

        self.btn_options = QPushButton(tr("Opciones"))
        self.btn_options.setToolTip(tr("Opciones y configuración del reproductor. (Alt + O)"))
        self.btn_options.clicked.connect(self.show_options)

        row1.addWidget(self.btn_library)
        row1.addWidget(self.btn_open_course)
        row1.addWidget(self.btn_open_audio)
        row1.addWidget(self.btn_study)
        left_layout.addLayout(row1)

        # Fila 2 Botones (Buscar, Opciones, Pomodoro, Tema y Acerca de)
        row2 = QHBoxLayout()
        row2.addWidget(self.btn_search)
        self.btn_pomodoro = QPushButton(tr("Pomodoro"))
        self.btn_pomodoro.setToolTip(tr("Iniciar temporizador Pomodoro para sesiones de estudio. (Alt + P)"))
        self.btn_pomodoro.clicked.connect(self.show_pomodoro)
        self.btn_theme = QPushButton(tr("Tema"))
        self.btn_theme.setToolTip(tr("Cambiar entre tema claro y oscuro. (Alt + T)"))
        self.btn_theme.clicked.connect(self.toggle_theme)
        self.btn_about = QPushButton(tr("Acerca de"))
        self.btn_about.setToolTip(tr("Información sobre esta aplicación. (F1)"))
        self.btn_about.clicked.connect(self.show_about)
        row2.addWidget(self.btn_options)
        row2.addWidget(self.btn_pomodoro)
        row2.addWidget(self.btn_theme)
        row2.addWidget(self.btn_about)
        left_layout.addLayout(row2)

        # Línea "Hoy": tiempo estudiado hoy y, si hay meta, barra de progreso hacia ella. Al pulsarla se abre el calendario.
        row_today = QHBoxLayout()
        row_today.setSpacing(8)
        self.btn_today = QPushButton()
        self.btn_today.setFlat(True)
        self.btn_today.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_today.setStyleSheet("QPushButton { text-align: left; border: none; padding: 2px 4px; }")
        self.btn_today.setToolTip(tr("Tiempo estudiado hoy. Pulsa para abrir el calendario de estudio. (Alt + L)"))
        self.btn_today.clicked.connect(self.show_study)
        self.today_progress = QProgressBar()
        self.today_progress.setTextVisible(False)
        self.today_progress.setMaximumHeight(8)
        row_today.addWidget(self.btn_today)
        row_today.addWidget(self.today_progress, 1)
        left_layout.addLayout(row_today)
        left_layout.addSpacing(6)

        # Árbol de Contenidos
        left_layout.addWidget(QLabel(tr("<b>Explorador de contenido:</b>")))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self._on_tree_item_clicked)

        left_layout.addWidget(self.tree, 1)
        left_layout.addSpacing(5)

        # Áreas de Archivos y Ejercicios (Scroll Areas).

        # Archivos del capítulo.
        left_layout.addWidget(QLabel(tr("<b>Archivos relacionados del Capítulo:</b>")))
        self.scroll_files = QScrollArea()
        self.scroll_files.setWidgetResizable(True)
        self.scroll_files.setMinimumHeight(90)
        self.files_container = QWidget()
        self.files_layout = QVBoxLayout(self.files_container)
        self.files_layout.setContentsMargins(5,5,5,5)
        self.scroll_files.setWidget(self.files_container)
        left_layout.addWidget(self.scroll_files)
        left_layout.addSpacing(5)

        # Ejercicios.
        left_layout.addWidget(QLabel(tr("<b>Ejercicios del Capítulo:</b>")))
        self.scroll_exercises = QScrollArea()
        self.scroll_exercises.setWidgetResizable(True)
        self.scroll_exercises.setFixedHeight(70)
        self.scroll_exercises.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.exercises_container = QWidget()
        self.ex_layout = QVBoxLayout(self.exercises_container)
        self.ex_layout.setContentsMargins(5,5,5,5)
        self.scroll_exercises.setWidget(self.exercises_container)
        left_layout.addWidget(self.scroll_exercises)

        # Información de Pomodoro (Visible solo en ejecución).
        self.lbl_pomodoro_status = QLabel("")
        self.lbl_pomodoro_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_pomodoro_status.setStyleSheet("color: #aa0000; font-weight: bold;")
        left_layout.addWidget(self.lbl_pomodoro_status)

        # Footer en cuatro líneas: "Creado por:", autor, año y correo.
        footer_widget = QWidget()
        footer_layout = QVBoxLayout(footer_widget)
        footer_layout.setContentsMargins(0, 6, 0, 0)
        footer_layout.setSpacing(1)

        # Autor, correo y año salen de app/config.py (un único lugar para actualizarlos).
        lbl_created = QLabel(tr("Creado por:"))
        lbl_created.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_created.setStyleSheet("font-weight: bold;")

        lbl_name = QLabel(AUTHOR)
        lbl_name.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_email = EmailLabel(f"mailto:{CONTACT_EMAIL}?subject={FOOTER_EMAIL_SUBJECT}", CONTACT_EMAIL)
        self.lbl_email.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_email.setToolTip(tr("Se abre tu correo… ¡y espero tu mensaje alegre! ;)"))

        lbl_year = QLabel(COPYRIGHT_YEAR)
        lbl_year.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_year.setStyleSheet("font-weight: bold;")

        footer_layout.addWidget(lbl_created)
        footer_layout.addWidget(lbl_name)
        footer_layout.addWidget(self.lbl_email)
        footer_layout.addWidget(lbl_year)

        left_layout.addWidget(footer_widget)

        # --- PANEL DERECHO (Video + Info) --- #

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0,0,0,0)

        # Header (Imagen del curso, Títulos, Checkbox completado).

        self.header_container = QWidget()
        # Encabezado compacto (64 px) para dejar más alto al vídeo en portátiles de 1366x768.
        self.header_container.setFixedHeight(64)
        header_layout = QHBoxLayout(self.header_container)
        header_layout.setContentsMargins(8, 2, 8, 2)

        # A. Imagen del curso 56x56.
        self.img_course = CourseImageLabel()
        # self.img_course.setToolTip("Doble clic para ver información del curso") OJO al habilitarlo el ToolTip no respeta los colores del tema (Investigar).
        self.img_course.setFixedSize(56, 56)
        self.img_course.setStyleSheet("background-color: #000; border: 1px solid #555;")
        self.img_course.doubleClicked.connect(self.show_course_info)
        header_layout.addWidget(self.img_course)

        # B. Resorte.
        header_layout.addStretch()

        # C. Títulos.
        titles_layout = QVBoxLayout()
        titles_layout.setSpacing(0)
        self.lbl_course_title = QLabel(tr("Ningún curso abierto"))
        self.lbl_course_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_chapter_title = QLabel(tr("Abre un curso desde la Biblioteca (Alt + B)"))
        self.lbl_chapter_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_media_title = QLabel("")
        self.lbl_media_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        titles_layout.addWidget(self.lbl_course_title)
        titles_layout.addWidget(self.lbl_chapter_title)
        titles_layout.addWidget(self.lbl_media_title)

        header_layout.addLayout(titles_layout)

        # D. Resorte.
        header_layout.addStretch()

        # E. Checkbox, progreso del curso y botón de configuración del curso.
        v_chk_wrapper = QVBoxLayout()
        v_chk_wrapper.setSpacing(3)
        v_chk_wrapper.addStretch()

        self.chk_completed = QCheckBox(tr("¿ Completado ?"))
        self.chk_completed.setToolTip(tr("Marcar este vídeo/audio como completado. (F5)"))
        self.chk_completed.setEnabled(False)
        self.chk_completed.toggled.connect(self._on_completed_toggled)
        self.chk_completed.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        v_chk_wrapper.addWidget(self.chk_completed)

        h_progress = QHBoxLayout()
        h_progress.setSpacing(4)

        # Progreso del curso completo (vistos / total).
        self.course_progress = QProgressBar()
        self.course_progress.setFixedWidth(170)
        self.course_progress.setMaximumHeight(16)
        self.course_progress.setRange(0, 1)
        self.course_progress.setValue(0)
        self.course_progress.setFormat(tr("%v de %m vistos (%p %)"))
        self.course_progress.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.course_progress.setToolTip(tr("Progreso del curso"))
        h_progress.addWidget(self.course_progress)

        # Configuración propia del curso (temática, aplicación para prácticas, carpetas...).
        self.btn_course_settings = QPushButton()
        self.btn_course_settings.setToolTip(tr("Configurar curso: temática, aplicación para las prácticas, carpetas de "
                                            "ejercicios, recursos y directorio de trabajo. (Alt + K)"))
        self.btn_course_settings.setFixedSize(24, 20)
        self.btn_course_settings.setEnabled(False)
        self.btn_course_settings.clicked.connect(self.show_course_settings)
        h_progress.addWidget(self.btn_course_settings)
        v_chk_wrapper.addLayout(h_progress)
        v_chk_wrapper.addStretch()

        header_layout.addLayout(v_chk_wrapper)

        right_layout.addWidget(self.header_container)

        # Separador Header.
        self.header_separator = QFrame()
        self.header_separator.setFrameShape(QFrame.Shape.HLine)
        self.header_separator.setFrameShadow(QFrame.Shadow.Sunken)
        self.header_separator.setStyleSheet("color: #555;")
        right_layout.addWidget(self.header_separator)

        # Splitter Vertical Derecho.
        self.right_splitter = QSplitter(Qt.Orientation.Vertical)

        # --- ZONA DE VIDEO Y CONTROLES --- #

        video_full_container = QWidget()
        video_full_layout = QVBoxLayout(video_full_container)
        video_full_layout.setContentsMargins(0,0,0,0)
        video_full_layout.setSpacing(0)

        # Label de cuenta regresiva.
        self.countdownLabel = QLabel("")
        self.countdownLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.countdownLabel.setStyleSheet("""
            background-color: #333;
            color: #FFD700; /* Dorado brillante */
            font-weight: bold;
            font-size: 14px;
            padding: 8px;
            border-bottom: 2px solid #FFD700;
        """)
        self.countdownLabel.setVisible(False)
        video_full_layout.addWidget(self.countdownLabel)

        # Instancia de VideoWidget (clase personalizada).

        self.videoWidget = VideoWidget()
        self.videoWidget.setStyleSheet("background-color: black;")
        self.videoWidget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        # Conexión de clics para pausar/pantalla completa.
        self.videoWidget.clicked.connect(self.player.toggle_play_pause)
        self.videoWidget.doubleClicked.connect(self.toggle_fullscreen)
        video_full_layout.addWidget(self.videoWidget, 1)

        # CONTROLES (Slider + una sola fila de botones).
        # Todas las funciones de antes siguen aquí, pero como botones con icono (el tooltip indica la acción y su atajo),
        # para que los controles ocupen ~70 px en lugar de ~170 px.

        self.controls_container = QWidget()
        self.controls_container.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        controls_layout = QVBoxLayout(self.controls_container)
        controls_layout.setContentsMargins(8, 4, 8, 4)
        controls_layout.setSpacing(2)

        # Slider.
        self.slider_seek = QSlider(Qt.Orientation.Horizontal)
        self.slider_seek.setRange(0, 1000)
        self.slider_seek.setMinimumHeight(24)
        self.slider_seek.sliderPressed.connect(self._on_slider_pressed)
        self.slider_seek.sliderReleased.connect(self._on_slider_released)
        controls_layout.addWidget(self.slider_seek)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)

        # Izquierda: Tiempo.
        self.lbl_time = QLabel(tr("<b>Duración:</b> 00:00 (x1.0) / 00:00"))
        self.lbl_time.setMinimumWidth(200)
        row.addWidget(self.lbl_time)
        row.addStretch()

        # Centro (1): Reproducción.
        self.btn_prev = self._control_button(tr("Reproducir el vídeo/audio anterior. (Alt + Flecha Izquierda)"), self.play_previous)
        self.btn_rewind = self._control_button(tr("Retroceder 5 segundos. (Flecha Izquierda)"), lambda: self.player.seek_relative(-5000))
        self.btn_play = self._control_button(tr("Reproducir / Pausar. (Barra espaciadora)"), self.player.toggle_play_pause)
        self.btn_play.setFixedWidth(46)
        self.btn_stop = self._control_button(tr("Detener reproducción."), self.stop_playback)
        self.btn_forward = self._control_button(tr("Avanzar 5 segundos. (Flecha Derecha)"), lambda: self.player.seek_relative(5000))
        self.btn_next = self._control_button(tr("Reproducir el siguiente vídeo/audio. (Alt + Flecha Derecha)"), self.play_next)
        for btn in (self.btn_prev, self.btn_rewind, self.btn_play, self.btn_stop, self.btn_forward, self.btn_next):
            row.addWidget(btn)
        self._add_group_separator(row)

        # Centro (2): Repetir y reproducción continua. (3): Pantalla completa y panel lateral.
        self.btn_repeat = self._control_button(tr("Repetir indefinidamente: vuelve a reproducir el mismo audio/vídeo al finalizar. (F9)"))
        self.btn_repeat.setCheckable(True)
        self.btn_repeat.toggled.connect(self.toggle_repeat)
        self.btn_continuous = self._control_button(tr("Reproducción continua: reproduce automáticamente el siguiente audio/vídeo. (F10)"))
        self.btn_continuous.setCheckable(True)
        self.btn_continuous.toggled.connect(self.toggle_continuous)
        self.btn_fullscreen = self._control_button(tr("Pantalla completa: solo el vídeo; los controles aparecen al mover el ratón. "
                                                   "Doble clic en el vídeo también funciona. (F11 / Esc para salir)"))
        self.btn_fullscreen.setCheckable(True)
        self.btn_fullscreen.clicked.connect(self.toggle_fullscreen)
        self.btn_sidebar = self._control_button(tr("Mostrar / ocultar el panel lateral para ampliar el vídeo. (F6)"), self.toggle_sidebar)
        self.btn_sidebar.setCheckable(True)
        for btn in (self.btn_repeat, self.btn_continuous):
            row.addWidget(btn)
        self._add_group_separator(row)
        for btn in (self.btn_fullscreen, self.btn_sidebar):
            row.addWidget(btn)
        self._add_group_separator(row)

        # Centro (4): Velocidad ("−  x1.0  +"; el botón central restablece la velocidad normal).
        btn_slower = self._control_button(tr("Más lento: disminuir la velocidad en 0.1x. (Ctrl + -)"), lambda: self.change_speed(-0.1))
        btn_slower.setText("−")
        self.btn_normal_speed = self._control_button(tr("Velocidad actual. Clic para volver a la normal (1.0x). (Ctrl + *)"),
                                                     lambda: self.change_speed(0, reset=True))
        self.btn_normal_speed.setText(tr("x1.0"))
        self.btn_normal_speed.setFixedWidth(46)
        btn_faster = self._control_button(tr("Más rápido: aumentar la velocidad en 0.1x. (Ctrl + +)"), lambda: self.change_speed(0.1))
        btn_faster.setText("+")
        for btn in (btn_slower, self.btn_normal_speed, btn_faster):
            row.addWidget(btn)
        self.player.rate_changed.connect(lambda rate: self.btn_normal_speed.setText(f"x{rate:.1f}"))
        row.addStretch()

        # Derecha: Volumen (horizontal).
        # Icono del parlante: al pulsarlo silencia y, al pulsarlo de nuevo, vuelve el sonido.
        self.btn_mute = QPushButton()
        self.btn_mute.setFlat(True)
        self.btn_mute.setCheckable(True)
        self.btn_mute.setFixedSize(28, 26)
        self.btn_mute.setIconSize(QSize(18, 18))
        self.btn_mute.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mute.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_mute.setToolTip(tr("Silenciar / activar el sonido."))
        self.btn_mute.toggled.connect(self.set_muted)
        row.addWidget(self.btn_mute)
        self.slider_vol = QSlider(Qt.Orientation.Horizontal)
        self.slider_vol.setRange(0, 100)
        # El valor inicial es el volumen guardado (aplicado al reproductor en el constructor).
        self.slider_vol.setValue(self.player.get_volume())
        self.slider_vol.setFixedWidth(110)
        self.slider_vol.setToolTip(tr("Ajustar el volumen de reproducción. (Flecha Arriba / Abajo)"))
        self.slider_vol.valueChanged.connect(self.player.set_volume)
        self.slider_vol.valueChanged.connect(lambda v: self.lbl_vol_value.setText(f"{v}%"))
        # Mover el volumen (ratón o flechas) quita el silencio.
        self.slider_vol.valueChanged.connect(lambda _: self.btn_mute.setChecked(False))
        row.addWidget(self.slider_vol)
        self.lbl_vol_value = QLabel(f"{self.slider_vol.value()}%")
        self.lbl_vol_value.setFixedWidth(36)
        row.addWidget(self.lbl_vol_value)

        controls_layout.addLayout(row)
        video_full_layout.addWidget(self.controls_container, 0)

        # DESCRIPCIÓN Y NOTAS.

        # Apuntes y Descripción comparten espacio en pestañas (antes eran dos paneles apilados que quitaban alto al vídeo).
        self.desc_widget = QWidget()
        desc_layout = QVBoxLayout(self.desc_widget)
        desc_layout.setContentsMargins(4, 4, 4, 4)
        # Navegador HTML (enlaces clicables). Su menú contextual sale en español gracias a la traducción de Qt cargada en main.py.
        self.txt_desc = QTextBrowser()
        self.txt_desc.setOpenExternalLinks(True)
        desc_layout.addWidget(self.txt_desc)

        self.notes_widget = QWidget()
        notes_layout = QVBoxLayout(self.notes_widget)
        notes_layout.setContentsMargins(4, 4, 4, 4)
        # Editor enriquecido (negrita, colores, resaltado, listas y enlaces con Ctrl + clic).
        self.notes_editor = NotesEditor()
        # 'txt_notes' apunta al área de edición interna (se usa para detectar el foco en los atajos).
        self.txt_notes = self.notes_editor.edit
        # Marcas de tiempo: el editor pide el tiempo actual y, al pulsar una marca, el vídeo salta a ese punto.
        self.notes_editor.set_time_provider(lambda: self.player.get_time() if self.current_media_info else -1)
        self.notes_editor.time_link_activated.connect(self._seek_to_timestamp)
        notes_layout.addWidget(self.notes_editor)

        h_notes_btns = QHBoxLayout()
        self.btn_save_notes = QPushButton(tr("Guardar apuntes"))
        self.btn_save_notes.setToolTip(tr("Guardar los apuntes realizados para este audio/vídeo. (Alt + S)"))
        self.btn_save_notes.clicked.connect(self.save_notes)
        self.btn_save_notes.setEnabled(False)
        # El botón se habilita solo cuando hay cambios reales sin guardar.
        self.notes_editor.modificationChanged.connect(self.btn_save_notes.setEnabled)

        # Autoguardado: cada cambio reinicia el temporizador; al dejar de escribir unos segundos se guarda solo.
        self.notes_autosave_timer = QTimer(self)
        self.notes_autosave_timer.setSingleShot(True)
        self.notes_autosave_timer.setInterval(max(1, self.data_manager.get_notes_autosave_ms()))
        self.notes_autosave_timer.timeout.connect(self._autosave_notes)
        self.notes_editor.edit.textChanged.connect(self._on_notes_changed)
        self.notes_editor.modificationChanged.connect(lambda _: self._update_unsaved_indicator())

        # Indicador discreto del estado del guardado ("Guardado 10:32").
        self.lbl_notes_status = QLabel("")
        self.lbl_notes_status.setStyleSheet("color: gray;")

        self.btn_export_notes = QPushButton(tr("Exportar apuntes"))
        self.btn_export_notes.setToolTip(tr("Exporta los apuntes a CSV, HTML o Markdown. (Alt + E)"))
        self.btn_export_notes.clicked.connect(self.show_export_dialog)
        self.btn_note_versions = QPushButton(tr("Versiones anteriores..."))
        self.btn_note_versions.setToolTip(tr("Ver y recuperar versiones anteriores del apunte de este vídeo/audio "
                                             "(por si se borró o cambió sin querer)."))
        self.btn_note_versions.clicked.connect(self.show_note_versions)
        self.btn_note_versions.setEnabled(False)
        h_notes_btns.addWidget(self.btn_save_notes)
        h_notes_btns.addWidget(self.btn_export_notes)
        h_notes_btns.addWidget(self.btn_note_versions)
        h_notes_btns.addStretch()
        h_notes_btns.addWidget(self.lbl_notes_status)
        notes_layout.addLayout(h_notes_btns)

        # Pestañas: primero la Descripción (abierta por defecto) y después los Apuntes.
        # Letra más grande y en negrita, con icono, para que se vean bien.
        self.info_tabs = QTabWidget()
        self.info_tabs.setDocumentMode(True)
        self.info_tabs.addTab(self.desc_widget, tr("Descripción"))
        self.info_tabs.addTab(self.notes_widget, tr("Apuntes"))
        self.info_tabs.setTabToolTip(DESC_TAB, tr("Descripción del audio/vídeo (archivo .txt con el mismo nombre)."))
        self.info_tabs.setTabToolTip(NOTES_TAB, tr("Apuntes del audio/vídeo (se guardan solos)."))
        self.info_tabs.setCurrentIndex(DESC_TAB)
        self.info_tabs.setIconSize(QSize(18, 18))
        self.info_tabs.setStyleSheet("QTabBar::tab { min-width: 130px; min-height: 30px; padding: 0 14px;"
                                     " font-size: 10.5pt; font-weight: bold; }")

        # Agregar todo al Splitter Derecho.
        self.right_splitter.addWidget(video_full_container) # Video + Controles.
        self.right_splitter.addWidget(self.info_tabs) # Apuntes / Descripción.
        self.right_splitter.setStretchFactor(0, 3)
        self.right_splitter.setStretchFactor(1, 1)
        self.right_splitter.setCollapsible(0, False)
        self.info_tabs.setMinimumHeight(120)
        # Reparto inicial (hasta que el usuario mueva la barra, que se recuerda): ~70 % vídeo, ~30 % apuntes.
        self.right_splitter.setSizes([700, 300])

        right_layout.addWidget(self.right_splitter)

        # Agregar paneles al Splitter Principal
        self.main_splitter.addWidget(self.left_panel)
        self.main_splitter.addWidget(right_widget)
        self.main_splitter.setSizes([340, 1020])
        self.main_splitter.setCollapsible(1, False)

        # Filtros de eventos
        self.videoWidget.installEventFilter(self)
        self.tree.installEventFilter(self)
        self.tree.viewport().installEventFilter(self)

        self.slider_pressed = False

    # Botón compacto de la barra de controles: solo icono (se asigna en _update_icons); el tooltip explica la acción y su atajo.
    def _control_button(self, tooltip: str, slot=None) -> QPushButton:
        btn = QPushButton()
        btn.setToolTip(tooltip)
        btn.setFixedSize(36, 30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if slot:
            btn.clicked.connect(slot)
        return btn

    # Separador entre grupos de botones del reproductor, con aire a ambos lados.
    def _add_group_separator(self, row: QHBoxLayout):
        row.addSpacing(CONTROL_GROUP_GAP)
        row.addWidget(self._vertical_separator())
        row.addSpacing(CONTROL_GROUP_GAP)

    @staticmethod
    def _vertical_separator() -> QFrame:
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setFrameShadow(QFrame.Shadow.Sunken)
        sep.setFixedHeight(22)
        return sep

    # =================================================
    # RESTAURAR ESTADO UI (_RESTORE_UI_STATE)
    # =================================================

    # Restaura el tamaño de ventana y posición de los paneles guardados.

    def _restore_ui_state(self):
        # 1. Restaurar Geometría de Ventana
        geo_hex = self.data_manager.get_window_geometry()
        if geo_hex:
            geo_bytes = QByteArray.fromHex(geo_hex.encode('utf-8'))
            self.restoreGeometry(geo_bytes)

        # 2. Restaurar Splitters
        main_hex = self.data_manager.get_splitter_state("main_splitter")
        if main_hex:
            self.main_splitter.restoreState(QByteArray.fromHex(main_hex.encode('utf-8')))

        right_hex = self.data_manager.get_splitter_state(RIGHT_SPLITTER_KEY)
        if right_hex:
            self.right_splitter.restoreState(QByteArray.fromHex(right_hex.encode('utf-8')))

    # =================================================
    #   APLICAMOS ESTILOS A LOS TITULOS
    # =================================================

    # Tamaño y color de los títulos del encabezado (curso, capítulo y medio).

    def _apply_title_styles(self):
        color = title_color(self.dark_mode)
        self.lbl_course_title.setStyleSheet(f"font-size: 21px; font-weight: bold; color: {color};")
        self.lbl_chapter_title.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {color};")
        self.lbl_media_title.setStyleSheet(f"font-size: 16px; color: {color};")

    # =================================================
    # SLOTS DEL REPRODUCTOR (_ON_PLAYER_...)
    # =================================================

    # Estos métodos reciben las señales del PlayerController y actualizan la UI.

    # Actualiza el label de tiempo (00:00 / 10:00).
    def _on_player_time_changed(self, current_ms, total_ms):
        if total_ms > 0:
            current_str = format_ms_to_time(current_ms)
            total_str = format_ms_to_time(total_ms)
            rate_str = format_playback_rate(self.player.get_rate())

            text = tr("<b>Duración:</b> {current} ({rate}) / {total}", current=current_str, rate=rate_str, total=total_str)
            self.lbl_time.setText(text)
            self._check_auto_complete(current_ms, total_ms)

    # Mueve el slider de progreso automáticamente.
    def _on_player_position_changed(self, position):
        # Solo actualiza si el usuario NO está arrastrando el slider manualmente.
        if not self.slider_pressed:
            self.slider_seek.setValue(int(position * 1000))

    def _on_player_state_changed(self, is_playing):
        # El botón es solo icono: el estado se indica en el tooltip.
        self.btn_play.setToolTip((tr("Pausar") if is_playing else tr("Reproducir")) + tr(". (Barra espaciadora)"))

    # Lógica a ejecutar cuando termina un video.
    def _on_player_finished(self):
        # 0. Al terminar: se da por visto (si está activado) y la próxima vez empezará desde el principio.
        self._check_auto_complete(1, 1)
        if self.current_media_info and self.course_path:
            key = safe_relpath(get_media_path(self.current_media_info), self.course_path)
            self.data_manager.set_media_position(self.course_path, key, 0)

        # 1. Modo Repetir.
        if getattr(self, 'repeat_enabled', False):
            self.player.stop()
            self.player.play()
            return

        # 2. Modo Continuo CON Countdown.
        if getattr(self, 'continuous_enabled', False):
            # Buscar siguiente.
            next_item = self._adjacent_media_item(+1)

            if next_item:
                self.next_item_candidate = next_item
                self.countdown_remaining = 5

                # Configurar Label.
                self.countdownLabel.setText(
                    tr("Reproducción continua: siguiente vídeo/audio en {n} segundos...", n=self.countdown_remaining)
                )
                self.countdownLabel.setVisible(True)

                # Iniciar Timer.
                self.countdownTimer.start()
            return

        # 3. Comportamiento normal (sin continuo activado).

        # self.play_next() # Descomentar si quieres autoplay por defecto sin espera.

    def _on_slider_pressed(self):
        self.slider_pressed = True

    def _on_slider_released(self):
        self.slider_pressed = False
        val = self.slider_seek.value()
        self.player.set_position(val / 1000.0)

    # =================================================
    #   INICIALIZACIÓN DEL CURSO
    # =================================================

    # Método de arranque. Recibe la ruta, detecta si es video o audio, guarda la ruta en historial y construye el árbol. Método llamado desde main.py al iniciar la app.

    def set_course_path_init(self, path):
        self._open_course(path)

    # Arranque sin diálogos obligatorios: se reabre el último curso; si no hay ninguno (primer uso o curso movido), se muestra la biblioteca.
    def start(self):
        last = self.data_manager.get_setting("last_course") or {}
        path = last.get("path", "")
        if path and os.path.isdir(path):
            self._open_course(path, force_audio=True if last.get("audio") else None)
        else:
            QTimer.singleShot(0, self.show_library)

    # =============================================================
    #   BIBLIOTECA DE CURSOS
    # =============================================================

    # Edita la configuración del curso abierto y refresca los botones de ejercicios/recursos.
    def show_course_settings(self):
        if not self.course_path:
            return
        dlg = CourseSettingsDialog(self, self.data_manager, self.course_path)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.course_config = dlg.config
            parent_dir = self.current_media_info.get("parent_dir") if self.current_media_info else None
            if parent_dir:
                self._load_related_files(parent_dir)
            else:
                self._clear_related_files()
                self._add_resources_button()

    # =================================================
    #   ESTUDIO (CALENDARIO, ESTADÍSTICAS Y PLANIFICACIÓN)
    # =================================================

    # Abre la ventana Estudio (no modal). Si ya está abierta, la trae al frente y la refresca.
    def show_study(self):
        self.study_tracker.flush(force=True)
        if self.study_dialog is None:
            self.study_dialog = StudyDialog(self, self.data_manager, self.course_path)
            self.study_dialog.data_changed.connect(self._update_today_line)
        else:
            self.study_dialog.refresh()
        self.study_dialog.show()
        self.study_dialog.raise_()
        self.study_dialog.activateWindow()

    def _on_study_time_saved(self):
        self._update_today_line()
        if self.study_dialog is not None and self.study_dialog.isVisible():
            self.study_dialog.refresh()

    # "Hoy: 45 min de 1 h 00 min" (con meta) o "Hoy: 45 min estudiados" (sin meta).
    def _update_today_line(self):
        today = datetime.date.today()
        studied = sum(self.data_manager.get_study_time_by_day(today.isoformat(), today.isoformat()).values())
        goal = goal_for_day(self.data_manager.get_study_goals(), today)
        if goal:
            self.btn_today.setText(tr("Hoy: {done} de {goal}", done=format_duration(studied), goal=format_duration(goal)))
            self.today_progress.setRange(0, int(goal))
            self.today_progress.setValue(int(min(studied, goal)))
            self.today_progress.setVisible(True)
        else:
            self.btn_today.setText(tr("Hoy: {done} estudiados", done=format_duration(studied)))
            self.today_progress.setVisible(False)

    # =================================================
    #   BUSCAR (NOMBRES, SECCIONES, APUNTES Y DESCRIPCIONES)
    # =================================================

    # Abre la ventana Buscar (no modal). Antes se guardan los apuntes pendientes para que la búsqueda los vea.
    def show_search(self):
        self._save_notes_if_modified()
        if self.search_dialog is None:
            self.search_dialog = SearchDialog(self, self.data_manager, self._search_context)
            self.search_dialog.result_activated.connect(self.open_search_result)
        self.search_dialog.show_and_focus()

    # Estado actual para la ventana Buscar: curso abierto y medio en reproducción.
    def _search_context(self) -> dict:
        self._save_notes_if_modified()
        media = get_media_path(self.current_media_info)
        return {
            "course_path": self.course_path or "",
            "course_name": os.path.basename(self.course_path.rstrip("\\/")) if self.course_path else "",
            "is_audio": self.is_audio_mode,
            "media_rel": safe_relpath(media, self.course_path) if media and self.course_path else "",
            "media_name": self._media_display_name(media),
        }

    # Nombre del medio tal como se ve en el árbol (o el del archivo, si no está en el árbol).
    def _media_display_name(self, path: str) -> str:
        if not path:
            return ""
        item = self._media_item_for(path)
        return item.text(0) if item is not None else os.path.splitext(os.path.basename(path))[0]

    @staticmethod
    def _same_path(a: str, b: str) -> bool:
        return bool(a and b) and os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))

    # Abre un resultado de la búsqueda: el curso (si es otro), el vídeo/audio y, si lo hay, el minuto de la marca de tiempo.
    def open_search_result(self, result):
        if not result.available or not os.path.isdir(result.course_path):
            show_info(self, tr("Búsqueda"), tr("Ese vídeo/audio o curso no está disponible en este equipo."))
            return
        if not self._same_path(self.course_path, result.course_path):
            if not self._open_course(result.course_path, force_audio=True if result.is_audio else None):
                return

        if result.kind == "course_info":
            self.show_course_info()
            return
        if result.kind == "section":
            self._select_section(result.rel_path)
            return

        item = next((i for i in self._media_items()
                     if self._same_path(get_media_path(i.data(0, Qt.ItemDataRole.UserRole)), result.full_path)), None)
        if item is None:
            show_info(self, tr("Búsqueda"), tr("No se encontró ese vídeo/audio en el curso."))
            return
        is_current = self._same_path(get_media_path(self.current_media_info), result.full_path)
        if result.time_ms is not None and is_current:
            self.player.seek_to(result.time_ms)
        elif result.time_ms is not None or not is_current:
            self._forced_start_ms = result.time_ms
            if not self._play_item(item):
                self._forced_start_ms = None
                return
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)

        # Resalta la coincidencia en el apunte o en la descripción.
        if result.match_start >= 0 and result.match_length > 0:
            found = result.snippet[result.match_start:result.match_start + result.match_length]
            target = {"notes": self.notes_editor.edit, "description": self.txt_desc}.get(result.kind)
            if target is not None:
                target.moveCursor(QTextCursor.MoveOperation.Start)
                target.find(found)
        self.raise_()
        self.activateWindow()

    # Selecciona y despliega en el árbol la sección (capítulo o carpeta) indicada por su ruta relativa.
    def _select_section(self, rel_path: str):
        section_dir = os.path.normcase(os.path.normpath(os.path.join(self.course_path, rel_path)))
        depth = len(os.path.normpath(rel_path).split(os.sep)) + (1 if self.is_audio_mode else 0)
        for item in self._media_items():
            path = os.path.normcase(os.path.normpath(get_media_path(item.data(0, Qt.ItemDataRole.UserRole))))
            if not path.startswith(section_dir + os.sep):
                continue
            chain, node = [], item.parent()
            while node is not None:
                chain.insert(0, node)
                node = node.parent()
            if len(chain) >= depth:
                target = chain[depth - 1]
                self.tree.setCurrentItem(target)
                target.setExpanded(True)
                self.tree.scrollToItem(target, QAbstractItemView.ScrollHint.PositionAtTop)
                self.tree.setFocus()
                self.raise_()
                self.activateWindow()
            return

    # =================================================
    #   REINICIO TRAS IMPORTAR DATOS
    # =================================================

    # Los datos ya se sustituyeron en la base de datos: se para todo lo que podría escribir datos viejos,
    # se lanza de nuevo la aplicación (el .exe o "python main.py") y se cierra esta.
    def _restart_after_import(self):
        self._data_replaced = True
        self.study_save_timer.stop()
        self.study_tracker.discard()
        self.player.stop()
        self._launch_new_instance()
        QApplication.quit()

    # Separado para poder sustituirlo en las pruebas automáticas.
    def _launch_new_instance(self):
        if getattr(sys, "frozen", False):
            # En el .exe de un solo archivo, la nueva instancia heredaba la carpeta temporal (_MEI...) de esta, que
            # se borra al cerrarla: se perdían los iconos y las imágenes y salía el aviso "Failed to remove temporary
            # directory". Con esta variable, PyInstaller le da a la nueva instancia su propia carpeta.
            os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
            QProcess.startDetached(sys.executable, sys.argv[1:])
        else:
            QProcess.startDetached(sys.executable, [os.path.abspath(sys.argv[0])] + sys.argv[1:])

    # =================================================
    #   CONTINUAR DONDE LO DEJÉ Y MARCADO AUTOMÁTICO
    # =================================================

    # Guarda el punto donde va el medio actual (cada STUDY_SAVE_MS, al cambiar de medio o de curso, al detener y al cerrar).
    def _save_position(self):
        if not self.current_media_info or not self.course_path:
            return
        position = self.player.get_time()
        if position <= 0:
            return  # Nada cargado, detenido o aún arrancando (VLC da 0 un instante): se conserva lo último guardado.
        path = get_media_path(self.current_media_info)
        if path:
            length = self.player.get_length()
            self.data_manager.set_media_position(self.course_path, safe_relpath(path, self.course_path),
                                                 position_to_save(position, length), length)

    def stop_playback(self):
        self._save_position()
        self.player.stop()

    # Milisegundos desde los que empezar un medio con 'saved_ms' guardados, según Opciones (preguntar / siempre / nunca).
    def _resume_start(self, saved_ms: int, is_audio: bool) -> int:
        if not can_resume(saved_ms):
            return 0
        mode = self.data_manager.get_resume_mode()
        if mode == RESUME_ALWAYS:
            return saved_ms
        if mode == RESUME_NEVER:
            return 0
        return saved_ms if self._ask_resume(saved_ms, is_audio) else 0

    # Separado para poder sustituirlo en las pruebas automáticas.
    def _ask_resume(self, saved_ms: int, is_audio: bool) -> bool:
        return ask_resume(self, is_audio, format_ms_to_time(saved_ms))

    # Marca el medio actual como visto al llegar al porcentaje elegido en Opciones (una vez por reproducción).
    def _check_auto_complete(self, current_ms: int, total_ms: int):
        enabled, percent = self.auto_complete
        if not enabled or self._auto_complete_done or not self.current_media_info:
            return
        if reached_auto_complete(current_ms, total_ms, percent):
            self._auto_complete_done = True
            if not self.chk_completed.isChecked():
                self.chk_completed.setChecked(True)

    # Marca de tiempo de los apuntes: salta a ese punto del medio actual.
    def _seek_to_timestamp(self, ms: int):
        if self.current_media_info:
            self.player.seek_to(ms)
            self.videoWidget.setFocus()

    # "Continuar" de la Biblioteca: reproduce el último medio del curso abierto (o el siguiente, si aquel ya se terminó).
    def continue_course(self):
        items = self._media_items()
        if not items:
            return
        last = self.data_manager.get_last_media(self.course_path)
        target = items[0]
        if last:
            for index, item in enumerate(items):
                if safe_relpath(get_media_path(item.data(0, Qt.ItemDataRole.UserRole)), self.course_path) == last["rel_path"]:
                    target = item
                    finished = not last["position_ms"] and self.data_manager.is_video_completed(self.course_path, last["rel_path"])
                    if finished and index + 1 < len(items):
                        target = items[index + 1]
                    break
        self._play_item(target)

    def show_library(self):
        dlg = LibraryDialog(self, self.data_manager, self.course_path)
        accepted = dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_path
        if accepted:
            if self._open_course(dlg.selected_path, force_audio=True if dlg.selected_is_audio else None) \
                    and dlg.continue_requested:
                self.continue_course()
        elif self.course_path:
            # Desde la biblioteca se pudo cambiar la configuración del curso abierto.
            self.course_config = CourseConfig.load(self.data_manager, self.course_path)
            if dlg.rescanned:
                self._reload_course_tree()

    # Reconstruye el árbol del curso abierto (tras reescanear) sin interrumpir la reproducción ni tocar los apuntes.
    def _reload_course_tree(self):
        if not os.path.isdir(self.course_path):
            return
        self._cancel_countdown()
        expanded = {key for key, item in self._tree_branches() if item.isExpanded()}
        current_path = get_media_path(self.current_media_info)
        self._unsaved_item = None   # El árbol se reconstruye.

        forced_audio = bool((self.data_manager.get_setting("last_course") or {}).get("audio"))
        is_audio = forced_audio or not CourseScanner.directory_has_videos(self.course_path)
        if is_audio:
            self.tree_manager.build_audio_tree(self.course_path)
        else:
            self.tree_manager.build_video_tree(self.course_path)
        if not self.current_media_info:
            self.is_audio_mode = is_audio
            self.videoWidget.set_audio_mode(is_audio)

        for key, item in self._tree_branches():
            if key in expanded:
                item.setExpanded(True)
        item = self._media_item_for(current_path) if current_path else None
        if item is not None:
            self.tree.setCurrentItem(item)
        self._update_unsaved_indicator()
        self._refresh_progress()
        parent_dir = self.current_media_info.get("parent_dir") if self.current_media_info else None
        if parent_dir:
            self._load_related_files(parent_dir)

    # Nodos del árbol que tienen hijos, con una clave (textos desde la raíz) que se conserva al reconstruirlo.
    def _tree_branches(self):
        out = []
        iterator = QTreeWidgetItemIterator(self.tree)
        while iterator.value():
            item = iterator.value()
            if item.childCount():
                key, node = [], item
                while node is not None:
                    key.insert(0, node.text(0))
                    node = node.parent()
                out.append((tuple(key), item))
            iterator += 1
        return out

    # =============================================================
    #   APERTURA DE CURSOS (_OPEN_COURSE)
    # =============================================================

    # Punto único para cargar un curso (al iniciar, con "Abrir Curso..." o con "Abrir Audios...").
    # 1. Guarda los apuntes pendientes del medio actual.
    # 2. Reinicia por completo el estado del curso anterior (reproductor, cuenta regresiva, títulos, checkbox, apuntes, descripción, archivos y ejercicios).
    # 3. Detecta si es un curso de vídeo o de audio (salvo que 'force_audio' lo indique) y construye el árbol correspondiente.

    def _open_course(self, path: str, force_audio: Optional[bool] = None) -> bool:
        if not self._resolve_pending_notes():
            return False
        self._save_position()

        self.course_path = path
        self.course_config = CourseConfig.load(self.data_manager, path)
        self.btn_course_settings.setEnabled(True)
        self.data_manager.set_last_open_dir(path)

        # Reiniciar estado del curso anterior.
        self._cancel_countdown()
        self.player.stop()
        self.current_media_info = {}
        self.chk_completed.blockSignals(True)
        self.chk_completed.setChecked(False)
        self.chk_completed.setEnabled(False)
        self.chk_completed.blockSignals(False)
        self.notes_editor.clear()
        self.lbl_notes_status.clear()
        self._notes_baseline = 0
        self._unsaved_item = None   # El árbol se reconstruye.
        self.btn_note_versions.setEnabled(False)
        self._update_unsaved_indicator()
        self.desc_text = None
        self.txt_desc.clear()
        self._clear_related_files()

        # Detectar tipo de curso.
        is_audio = force_audio if force_audio is not None else not CourseScanner.directory_has_videos(path)

        self.lbl_course_title.setText(os.path.basename(path))
        self.lbl_chapter_title.setText("...")
        if is_audio:
            self.tree_manager.build_audio_tree(path)
            self.lbl_media_title.setText(tr("Selecciona un audio"))
        else:
            self.tree_manager.build_video_tree(path)
            self.lbl_media_title.setText(tr("Selecciona un vídeo"))

        self.is_audio_mode = is_audio
        self.videoWidget.set_audio_mode(is_audio)
        self._apply_title_styles()
        self.img_course.load_from_folder(path)
        self._add_resources_button()

        # Progreso: barras de capítulos y del curso.
        _, total = self._refresh_progress()

        # El curso queda en la biblioteca (con su estructura) y se recuerda para el próximo arranque.
        if total:
            summary = summarize_course(path) or {"name": os.path.basename(os.path.normpath(path)), "structure": {}}
            self.data_manager.upsert_library_course(path, summary["name"], is_audio, total, summary["structure"])
            self.data_manager.mark_course_opened(path)
        self.data_manager.set_setting("last_course", {"path": os.path.abspath(path), "audio": bool(force_audio)})

    # =============================================================
    #   GESTIÓN DEL ÁRBOL Y ARCHIVOS
    # =============================================================

    # Abre un curso elegido por el usuario. El tipo (vídeo/audio) se detecta automáticamente, igual que al iniciar la aplicación.

    def change_course(self):
        last_dir = self.data_manager.get_last_open_dir()
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar Curso"), last_dir)
        if path:
            self._open_course(path)

    # Maneja el clic en el árbol. Si es video/audio, lo carga; si es test, abre el diálogo de evaluación.

    def _on_tree_item_clicked(self, item, col):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if not data:
            return

        item_type = data.get("type")

        # Aceptar cualquier tipo de medio.
        if item_type in MEDIA_TYPES:
            self.load_media(data)

        elif item_type == "test":
            self.open_test(data)

    # Marca/desmarca un ítem como "Visto" (verde) y guarda el estado en la base de datos.

    def _toggle_item_completion(self, item):
        info = item.data(0, Qt.ItemDataRole.UserRole)
        if not info:
            return

        # Verificar que sea un tipo válido (video o audio) OJO Usamos get() para evitar errores si la clave no existe.
        item_type = info.get("type")
        if item_type in MEDIA_TYPES:

            # Recuperar ruta de forma segura.
            full_path = get_media_path(info)
            if not full_path: return

            rel_path = safe_relpath(full_path, self.course_path)

            # 1. Invertir estado en la base de datos.
            current_state = self.data_manager.is_video_completed(self.course_path, rel_path)
            new_state = not current_state
            self.data_manager.set_video_completed(self.course_path, rel_path, new_state)
            self._refresh_progress()

            # 2. Pintar de verde/blanco inmediatamente.
            self.tree_manager.update_item_color(item)

            # 3. Si justo es el archivo que estoy reproduciendo, mover el checkbox también.
            if self.current_media_info:
                if get_media_path(self.current_media_info) == full_path:
                    self.chk_completed.blockSignals(True)
                    self.chk_completed.setChecked(new_state)
                    self.chk_completed.blockSignals(False)

    # =================================================
    # CARGA DE MEDIOS (LOAD_MEDIA)
    # =================================================

    # Es el método clave que orquesta la reproducción de un archivo.

    def load_media(self, info):
        self._cancel_countdown()

        # 1. Recuperar ruta de forma segura.
        raw_path = get_media_path(info)

        if not raw_path or not os.path.exists(raw_path):
            log.error("Archivo no encontrado: %s", raw_path)
            return

        # Guardar los apuntes y la posición del medio anterior antes de cambiar (si el usuario cancela, se queda en el actual).
        if not self._resolve_pending_notes():
            current = self._media_item_for(get_media_path(self.current_media_info))
            if current is not None:
                self.tree.setCurrentItem(current)
            return False
        self._save_position()
        self.current_media_info = info

        file_path = os.path.normpath(raw_path)
        self.study_tracker.set_media(self.course_path, safe_relpath(file_path, self.course_path))

        # 2. Cargar y reproducir (desde donde se dejó, si el usuario quiere continuar).
        position_key = safe_relpath(raw_path, self.course_path)
        forced, self._forced_start_ms = self._forced_start_ms, None
        if forced is not None:
            start_ms = forced
        else:
            start_ms = self._resume_start(self.data_manager.get_media_position(self.course_path, position_key),
                                          info.get("type") == "audio")
        self.data_manager.set_media_position(self.course_path, position_key, start_ms)  # También lo marca como último medio.
        self.player.load_media(file_path, start_ms)
        self.player.play()

        # 3. Lógica de Títulos (USANDO HELPERS).
        course_name = os.path.basename(self.course_path)
        self.lbl_course_title.setText(f">>>  > {course_name} <  <<<")

        if info.get("type") == "audio":
            raw_chapter = info.get("chapter_title", "...")
            self.lbl_chapter_title.setText(f"* {raw_chapter} *")

            filename = os.path.basename(file_path)
            self.lbl_media_title.setText(format_date_name(filename, include_index=False))

            self.is_audio_mode = True
            self.videoWidget.set_audio_mode(True)

        else:
            chapter_dir_name = os.path.basename(info.get("parent_dir", ""))

            # Usamos clean_title_text para quitar "01 - ".
            clean_chapter = clean_title_text(chapter_dir_name)
            self.lbl_chapter_title.setText(f"* {clean_chapter} *")

            video_filename = os.path.splitext(os.path.basename(file_path))[0]
            clean_video = clean_title_text(video_filename)
            self.lbl_media_title.setText(clean_video)

            self.is_audio_mode = False
            self.videoWidget.set_audio_mode(False)

        # Aplicar estilos CSS a los títulos.
        self._apply_title_styles()

        # 4. Gestión de Estado (Checkbox y Notas).
        # Se usa la ruta original (sin normalizar) para que la clave coincida con la que usan el árbol y el checkbox.
        rel_path = safe_relpath(raw_path, self.course_path)
        is_done = self.data_manager.is_video_completed(self.course_path, rel_path)

        self.chk_completed.blockSignals(True)
        self.chk_completed.setEnabled(True)
        self.chk_completed.setChecked(is_done)
        self.chk_completed.blockSignals(False)
        self._auto_complete_done = is_done

        # El editor acepta tanto HTML (apuntes nuevos) como texto plano (apuntes de versiones anteriores).
        notes = self.data_manager.get_notes(self.course_path, rel_path)
        self.notes_editor.set_notes(notes)
        self.lbl_notes_status.clear()
        self._notes_baseline = self._notes_length()
        self._version_on_next_save = True   # El primer guardado de esta sesión conserva el apunte anterior como versión.
        self.btn_note_versions.setEnabled(True)
        self._update_unsaved_indicator()

        # 5. Carga de Descripción: un .txt con el mismo nombre que el medio.
        self.desc_text = NO_DESCRIPTION
        desc_path = os.path.splitext(file_path)[0] + ".txt"
        if os.path.exists(desc_path):
            try:
                with open(desc_path, "r", encoding="utf-8") as f:
                    self.desc_text = f.read()
            except (OSError, UnicodeDecodeError) as e:
                log.warning("No se pudo leer la descripción %s: %s", desc_path, e)
        self._render_description()

        # 6. Cargar Archivos Relacionados (Ejercicios).
        parent_dir = info.get("parent_dir") or info.get("chapter_dir")
        if parent_dir:
            self._load_related_files(parent_dir)

        # 7. El foco pasa al vídeo para que las flechas y la barra espaciadora controlen la reproducción (en el árbol, las flechas sirven para navegar).
        self.videoWidget.setFocus()

    # Pinta la descripción como HTML (escapado y con enlaces clicables) con el color de enlace del tema actual.
    def _render_description(self):
        has_desc = bool(self.desc_text) and self.desc_text != NO_DESCRIPTION
        self.info_tabs.setTabText(DESC_TAB, tr("Descripción ●") if has_desc else tr("Descripción"))
        if self.desc_text is None:
            return
        text = tr(NO_DESCRIPTION) if self.desc_text == NO_DESCRIPTION else self.desc_text
        self.txt_desc.setHtml(text_to_html_link(text, link_color(self.dark_mode)))

    def _on_completed_toggled(self, checked):
        if not self.current_media_info: return

        # Recuperar path seguro.
        path = get_media_path(self.current_media_info)
        if not path: return

        # Guardar (safe_relpath evita el error si curso y archivo están en unidades distintas).
        rel_path = safe_relpath(path, self.course_path)
        self.data_manager.set_video_completed(self.course_path, rel_path, checked)
        self._refresh_progress()
        # Si el usuario lo cambia a mano, no se vuelve a marcar solo en esta reproducción.
        self._auto_complete_done = True

        # Actualizar color en el árbol
        current_item = self._media_item_for(path) or self.tree.currentItem()
        if current_item:
            self.tree_manager.update_item_color(current_item)

    # Recalcula las mini barras de los capítulos y la barra del curso. Devuelve (vistos, total).
    def _refresh_progress(self):
        done, total = self.tree_manager.refresh_progress()
        self.course_progress.setRange(0, max(total, 1))
        self.course_progress.setValue(done)
        self.course_progress.setVisible(total > 0)
        return done, total

    # =================================================
    # GESTIÓN DE APUNTES (SAVE_NOTES)
    # =================================================

    # Guarda el texto escrito en el panel de apuntes en la base de datos.

    def save_notes(self):
        if self._write_current_notes():
            show_info(self, tr("Guardado"), tr("Los apuntes se han guardado correctamente."))

    # Cada cambio en el editor reinicia la cuenta atrás del autoguardado (si no es "solo manual").
    def _on_notes_changed(self):
        if self.notes_editor.is_modified() and self.current_media_info:
            if self.data_manager.get_notes_autosave_ms() > 0:
                self.notes_autosave_timer.start()
            self._update_unsaved_indicator()

    def _autosave_notes(self):
        self._save_notes_if_modified()

    # Longitud del texto visible del apunte abierto (para detectar un borrado grande).
    def _notes_length(self) -> int:
        return len(self.notes_editor.edit.toPlainText().strip())

    # True si se borró todo o más de la mitad de un apunte que tenía texto: entonces no se guarda solo.
    def _is_big_deletion(self) -> bool:
        base = getattr(self, "_notes_baseline", 0)
        now = self._notes_length()
        return base > 0 and (now == 0 or (base >= BIG_DELETION_MIN_CHARS and now < base * BIG_DELETION_RATIO))

    # True si los cambios pendientes deben confirmarse a mano (guardado "solo manual" o un borrado grande).
    def _needs_manual_save(self) -> bool:
        return self.data_manager.get_notes_autosave_ms() == 0 or self._is_big_deletion()

    # Aviso de "apuntes sin guardar": icono naranja en el árbol, asterisco en la pestaña ("Apuntes *") y texto junto a los botones.
    def _update_unsaved_indicator(self):
        pending = bool(self.current_media_info) and self.notes_editor.is_modified()
        item = self._media_item_for(get_media_path(self.current_media_info)) if self.current_media_info else None
        if item is not self._unsaved_item and self._unsaved_item is not None:
            try:
                self._unsaved_item.setIcon(0, QIcon())
                self._unsaved_item.setToolTip(0, "")
            except RuntimeError:
                pass   # El árbol se reconstruyó (otro curso).
            self._unsaved_item = None
        if item is not None:
            item.setIcon(0, self._unsaved_icon if pending else QIcon())
            item.setToolTip(0, tr("Apuntes sin guardar") if pending else "")
            self._unsaved_item = item if pending else None
        self.info_tabs.setTabText(NOTES_TAB, tr("Apuntes") + (" *" if pending else ""))
        self.info_tabs.tabBar().setTabTextColor(NOTES_TAB, QColor(UNSAVED_COLOR) if pending else QColor())
        if pending:
            text = (tr("⚠ Borraste gran parte del apunte: pulsa «Guardar apuntes» si es lo que quieres.")
                    if self._is_big_deletion() else tr("⚠ Apuntes sin guardar"))
            self.lbl_notes_status.setText(text)
            self.lbl_notes_status.setStyleSheet(f"color: {UNSAVED_COLOR}; font-weight: bold;")
        else:
            self.lbl_notes_status.setStyleSheet("color: gray;")
            if self.lbl_notes_status.text().startswith("⚠"):
                self.lbl_notes_status.clear()

    # Se llama antes de dejar el medio actual (otro medio, otro curso o cerrar). Devuelve False si el usuario cancela.
    def _resolve_pending_notes(self) -> bool:
        self.notes_autosave_timer.stop()
        if not (self.current_media_info and self.notes_editor.is_modified()):
            return True
        if not self._needs_manual_save():
            self._write_current_notes()
            return True
        choice = self._ask_unsaved_notes(self._is_big_deletion())
        if choice == NOTES_CANCEL:
            return False
        if choice == NOTES_SAVE:
            self._write_current_notes()
        else:
            self.notes_editor.set_modified(False)
            self._update_unsaved_indicator()
        return True

    # Separado para poder sustituirlo en las pruebas automáticas.
    def _ask_unsaved_notes(self, big_deletion: bool) -> str:
        return ask_unsaved_notes(self, big_deletion)

    # Ventana con las versiones anteriores del apunte abierto; al restaurar una, el apunte actual se guarda antes como versión.
    def show_note_versions(self):
        if not self.current_media_info:
            return
        rel_path = safe_relpath(get_media_path(self.current_media_info), self.course_path)
        if self.notes_editor.is_modified():
            self._write_current_notes(force_version=True)
        dlg = NoteVersionsDialog(self, self.data_manager.get_note_versions(self.course_path, rel_path), self.dark_mode)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_content is not None:
            self.data_manager.set_notes(self.course_path, rel_path, dlg.selected_content, force_version=True)
            self.notes_editor.set_notes(dlg.selected_content)
            self._notes_baseline = self._notes_length()
            self._update_unsaved_indicator()
            self.lbl_notes_status.setText(tr("Versión restaurada {time}", time=f"{datetime.datetime.now():%H:%M}"))

    # Escribe en la base de datos los apuntes del medio actual (en HTML). Devuelve True si se guardaron.
    # El contenido anterior queda como versión en el primer guardado tras abrir el medio y en los borrados grandes.
    def _write_current_notes(self, force_version: bool = False) -> bool:
        if not self.current_media_info:
            return False

        path = get_media_path(self.current_media_info)
        if not path:
            return False

        rel_path = safe_relpath(path, self.course_path)
        force = force_version or getattr(self, "_version_on_next_save", False) or self._is_big_deletion()
        self.data_manager.set_notes(self.course_path, rel_path, self.notes_editor.get_notes(), force_version=force)
        self._version_on_next_save = False
        self._notes_baseline = self._notes_length()
        self.notes_editor.set_modified(False)
        self.notes_autosave_timer.stop()
        self._update_unsaved_indicator()
        self.lbl_notes_status.setText(tr("Guardado {time}", time=f"{datetime.datetime.now():%H:%M}"))
        return True

    # Guarda en silencio los apuntes pendientes (autoguardado, antes de exportar, buscar o abrir Opciones).
    # Con guardado "solo manual" o tras un borrado grande no guarda: los cambios quedan pendientes y se avisa.
    def _save_notes_if_modified(self):
        self.notes_autosave_timer.stop()
        if self.notes_editor.is_modified() and not self._needs_manual_save():
            self._write_current_notes()
        else:
            self._update_unsaved_indicator()

    # =================================================
    #   FUNCIONALIDADES EXTRA
    # =================================================

    def open_test(self, info):
        # 1. Pregunta de confirmación (Restaurada)
        test_name = os.path.splitext(os.path.basename(info["path"]))[0]

        if not ask_confirmation(self, tr("Confirmar evaluación"), tr("¿Estás seguro de presentar la evaluación: '{name}'?", name=test_name)):
            return

        # 2. Carga y ejecución
        test_data = CourseScanner.load_test_file(info["path"])
        if not test_data:
            QMessageBox.critical(self, tr("Error"), tr("El archivo del cuestionario es inválido o está vacío."))
            return

        # El historial se guarda por la ruta relativa del .test (ej: "02 - Capítulo\Tests\Evaluacion.test"), así dos capítulos con un test del mismo nombre no lo comparten.
        test_key = safe_relpath(info["path"], self.course_path)

        dlg = TestEvaluationDialog(self, test_data, self.data_manager,
                                   self.course_path, test_name,
                                   self.dark_mode, test_key=test_key,
                                   play_sound=self.player.play_effect)
        dlg.exec()

    # =================================================
    # POMODORO (INTEGRACIÓN)
    # =================================================

    # Abre el diálogo del temporizador Pomodoro.

    # Muestra el diálogo de configuración. Si ya corre, pausa/reanuda.
    def show_pomodoro(self):
        # Abrir diálogo pasando el estado actual.
        dlg = PomodoroDialog(self, self.dark_mode, is_running=self.is_pomodoro_active,
                             defaults=self._get_pomodoro_settings())

        code = dlg.exec()

        # 1. Si el usuario pidió DETENER desde el diálogo.
        if dlg.stop_requested:
            self._stop_pomodoro_and_notify()
            return

        # 2. Si el usuario dio ACEPTAR / INICIAR / PAUSAR.
        if code == QDialog.DialogCode.Accepted and dlg.result_data:

            if self.is_pomodoro_active:
                # Si YA está activo, el botón del diálogo actuó como "Pausar/Reanudar".
                self.pomodoro_logic.toggle()
            else:
                # Si NO estaba activo, iniciamos una nueva secuencia con los datos del diálogo y los recordamos para la próxima vez (y para F3).
                self.data_manager.set_setting("pomodoro", dlg.result_data)
                self._start_pomodoro(dlg.result_data)

    # =================================================
    # POMODORO (CONFIGURACIÓN E INICIO)
    # =================================================

    # Devuelve la última configuración usada o los valores por defecto.
    def _get_pomodoro_settings(self) -> dict:
        defaults = {"study": 25, "short": 5, "cycles": 4, "long": 30, "pause_video": True}
        saved = self.data_manager.get_setting("pomodoro", {}) or {}
        defaults.update({k: v for k, v in saved.items() if k in defaults})
        return defaults

    # Inicia una secuencia Pomodoro (desde el diálogo o con F3).
    def _start_pomodoro(self, settings: dict):
        self.pomodoro_pause_video = settings["pause_video"]
        self.pomodoro_logic.start_sequence(settings["study"], settings["short"],
                                           settings["cycles"], settings["long"])
        self.is_pomodoro_active = True

        # Feedback inicial inmediato.
        self.lbl_pomodoro_status.setText(tr("¡Pomodoro Iniciado!"))
        self._current_pomodoro_color = "#aa0000"
        self.lbl_pomodoro_status.setStyleSheet("color: #aa0000; font-weight: bold; font-size: 11pt;")

    # Actualiza el label y guarda el color actual para el parpadeo.
    def _on_pomodoro_tick(self, text, color):
        # Guardamos el color actual en una variable de clase
        self._current_pomodoro_color = color

        self.lbl_pomodoro_status.setText(text)
        self.lbl_pomodoro_status.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 11pt;")

    # =================================================
    # POMODORO (FINALIZACIÓN DE CICLOS)
    # =================================================

    # Lógica al terminar una fase (Trabajo/Descanso).

    def _on_pomodoro_phase(self, phase_name, is_work_finished):

        # Pausar video si corresponde.
        if is_work_finished and self.pomodoro_pause_video:
            if self.player.is_playing():
                self.player.pause()

        # Reproducir sonido Bip (con el reproductor de efectos persistente del PlayerController, para que no se corte).
        sound_path = resource_path(os.path.join("assets", "audio", "bip_pomodoro.wav"))
        if os.path.exists(sound_path):
            self.player.play_effect(sound_path)

        # Mostrar mensaje (No bloqueante idealmente, o QDialog simple).
        msg = tr("¡Tiempo de estudio terminado!\nToma un descanso.") if is_work_finished else tr("¡Descanso terminado!\n A estudiar.")
        show_info(self, tr("Pomodoro"), f"{phase_name}\n\n{msg}")

    def _on_pomodoro_finished(self):
        self.is_pomodoro_active = False
        self.lbl_pomodoro_status.setText(tr("¡Sesión completada!"))
        self.lbl_pomodoro_status.setStyleSheet(f"color: {link_color(self.dark_mode)}; font-weight: bold; font-size: 11pt;") # Azul final
        show_info(self, tr("Felicidades"), tr("Has completado todos los ciclos del Pomodoro."))

    # --- NUEVOS MÉTODOS PARA PARPADEO Y PAUSA --- #

    # Reacciona al cambio de estado Pausa/Reanudar.

    def _on_pomodoro_paused_status(self, is_paused):
        if is_paused:
            # Iniciar parpadeo.
            self.blink_timer.start()
            self.lbl_pomodoro_status.setText(self.lbl_pomodoro_status.text() + tr(" (PAUSADO)"))
        else:
            # Detener parpadeo y restaurar visibilidad.
            self.blink_timer.stop()
            # El texto se actualizará solo con el siguiente tick o resume().
            self.lbl_pomodoro_status.setVisible(True)

    # Alterna el color del texto entre transparente y el color original.

    def _blink_pomodoro_label(self):
        self.blink_label_visible = not self.blink_label_visible

        # Recuperamos el último color conocido o usamos uno por defecto (Rojo).
        color = getattr(self, '_current_pomodoro_color', '#aa0000')

        if self.blink_label_visible:
            # TEXTO VISIBLE: Restauramos el color y estilo.
            self.lbl_pomodoro_status.setStyleSheet(f"color: {color}; font-weight: bold; font-size: 11pt;")
        else:
            # TEXTO INVISIBLE (Pero ocupa espacio): Color transparente.
            self.lbl_pomodoro_status.setStyleSheet("color: transparent; font-weight: bold; font-size: 11pt;")

    def _on_pomodoro_stopped(self):
        self.is_pomodoro_active = False
        self.blink_timer.stop()
        self.lbl_pomodoro_status.setVisible(True)
        self.lbl_pomodoro_status.setText("")

    # Lógica F3: - Si NO está activo -> Inicia (Start) - Si está activo y corriendo -> Pausa - Si está activo y pausado -> Reanuda.
    def _toggle_pomodoro_f3(self):

        if not self.is_pomodoro_active:
            # Usa la última configuración elegida en el diálogo (incluida la opción de pausar el vídeo).
            self._start_pomodoro(self._get_pomodoro_settings())
        else:
            # Alternar Pausa/Resume.
            self.pomodoro_logic.toggle()

    # Función para el F4 (Detener + Mensaje).

    def _stop_pomodoro_and_notify(self):
        if self.is_pomodoro_active:
            self.pomodoro_logic.stop()
            show_info(self, tr("Pomodoro"), tr("El temporizador se ha detenido."))

    # =================================================
    #   ACTUALIZACIÓN DE ICONOS DE BOTONES
    # =================================================

    # Asigna los iconos correctos (blancos o negros) a todos los botones según el tema actual.

    def _update_icons(self):
        suffix = "_dark.svg" if self.dark_mode else "_light.svg"
        base_path = resource_path(os.path.join("assets", "images"))

        # Mapeo: {Objeto_Boton: "nombre_archivo_sin_sufijo"}
        icon_map = {
            # Panel Izquierdo
            self.btn_library: "library",
            self.btn_study: "calendar",
            self.btn_search: "search",
            self.btn_open_course: "folder",
            self.btn_open_audio: "music",
            self.btn_options: "settings",
            self.btn_pomodoro: "clock",
            self.btn_theme: "theme",
            self.btn_about: "info",

            # Reproductor
            self.btn_prev: "previous",
            self.btn_rewind: "rewind",
            self.btn_play: "play_pause",
            self.btn_stop: "stop",
            self.btn_forward: "fast_forward",
            self.btn_next: "next",
            self.btn_repeat: "repeat",
            self.btn_continuous: "forward",
            self.btn_fullscreen: "monitor",
            self.btn_sidebar: "sidebar",
            self.btn_course_settings: "settings",

            # Notas
            self.btn_save_notes: "save",
            self.btn_export_notes: "export"
        }

        for btn, name in icon_map.items():
            full_path = os.path.join(base_path, f"{name}{suffix}")
            if os.path.exists(full_path):
                btn.setIcon(QIcon(full_path))
                btn.setIconSize(QSize(18, 18)) # Tamaño consistente
        self.btn_course_settings.setIconSize(QSize(14, 14))

        # Iconos de las pestañas Descripción / Apuntes.
        for index, name in ((DESC_TAB, "info"), (NOTES_TAB, "notes")):
            tab_icon = os.path.join(base_path, f"{name}{suffix}")
            if os.path.exists(tab_icon):
                self.info_tabs.setTabIcon(index, QIcon(tab_icon))

        self._update_mute_icon()

    # Silencia o devuelve el sonido (botón del parlante).
    def set_muted(self, muted: bool):
        self.player.set_muted(muted)
        if self.btn_mute.isChecked() != muted:
            self.btn_mute.setChecked(muted)
        self.lbl_vol_value.setEnabled(not muted)
        self._update_mute_icon()

    def _update_mute_icon(self):
        suffix = "_dark.svg" if self.dark_mode else "_light.svg"
        name = "volume_mute" if self.player.is_muted() else "volume"
        vol_icon = resource_path(os.path.join("assets", "images", f"{name}{suffix}"))
        if os.path.exists(vol_icon):
            self.btn_mute.setIcon(QIcon(vol_icon))
        self.btn_mute.setToolTip(tr("Sonido en silencio. Pulsa para activarlo.") if self.player.is_muted()
                                 else tr("Silenciar el sonido."))

    # Cambia entre modo Claro y Oscuro, recargando estilos e iconos.

    def toggle_theme(self):
        self.dark_mode = not self.dark_mode
        self.data_manager.set_theme("dark" if self.dark_mode else "light")
        self._apply_theme()

    # Aplica el tema actual a toda la ventana: paleta y hoja de estilo global (styles.py), iconos, títulos, slider, árbol, descripción y botones de ejercicios.
    def _apply_theme(self):
        apply_theme(self.dark_mode)
        self._update_icons()
        self._apply_title_styles()
        self.slider_seek.setStyleSheet(slider_qss(self.dark_mode))
        self.lbl_time.setStyleSheet(f"color: {time_label_color(self.dark_mode)};")

        # El árbol se repinta (colores de vistos e iconos de test) a través de su gestor.
        if hasattr(self, "tree_manager"):
            self.tree_manager.update_theme(self.dark_mode)

        # Enlaces del apunte abierto, descripción y botones de ejercicios usan colores/iconos del tema: se regeneran.
        self.notes_editor.refresh_theme()
        self.lbl_email.set_link_color(link_color(self.dark_mode))
        self._render_description()
        parent_dir = self.current_media_info.get("parent_dir") if self.current_media_info else None
        if parent_dir:
            self._load_related_files(parent_dir)

    # =================================================
    # PANTALLA COMPLETA (TOGGLE_FULLSCREEN)
    # =================================================

    # Deja solo el vídeo a pantalla completa. Los controles y el título aparecen al mover el ratón y se ocultan
    # (junto con el cursor) tras unos segundos sin moverlo. Esc, F11 o doble clic en el vídeo salen.

    FULLSCREEN_HIDE_MS = 3000

    def toggle_fullscreen(self):
        if not self.is_video_fullscreen:
            self._sidebar_before_fullscreen = self.left_panel.isVisible()
            self.left_panel.hide()
            self.info_tabs.hide()
            self.header_separator.hide()

            self.showFullScreen()
            self.is_video_fullscreen = True
            self.btn_fullscreen.setChecked(True)

            # Vigilar el ratón (sondeo de la posición: funciona aunque VLC pinte encima del widget).
            self._last_cursor_pos = QCursor.pos()
            self._fs_mouse_timer.start()
            self._show_fullscreen_controls()
        else:
            self._fs_mouse_timer.stop()
            self._fs_hide_timer.stop()
            self._set_fullscreen_controls_visible(True)
            self.unsetCursor()
            self.videoWidget.unsetCursor()

            self.left_panel.setVisible(getattr(self, "_sidebar_before_fullscreen", True))
            self.info_tabs.show()
            self.header_separator.show()

            self.showNormal()
            self.is_video_fullscreen = False
            self.btn_fullscreen.setChecked(False)

    def _set_fullscreen_controls_visible(self, visible: bool):
        self.header_container.setVisible(visible)
        self.controls_container.setVisible(visible)

    def _show_fullscreen_controls(self):
        self._set_fullscreen_controls_visible(True)
        self.videoWidget.unsetCursor()
        self._fs_hide_timer.start(self.FULLSCREEN_HIDE_MS)

    def _hide_fullscreen_controls(self):
        if not self.is_video_fullscreen:
            return
        # No ocultar mientras el ratón está sobre los controles o en pausa (para poder usarlos con calma).
        if self.controls_container.underMouse() or self.header_container.underMouse() or not self.player.is_playing():
            self._fs_hide_timer.start(self.FULLSCREEN_HIDE_MS)
            return
        self._set_fullscreen_controls_visible(False)
        self.videoWidget.setCursor(Qt.CursorShape.BlankCursor)

    def _poll_fullscreen_mouse(self):
        pos = QCursor.pos()
        if pos != self._last_cursor_pos:
            self._last_cursor_pos = pos
            self._show_fullscreen_controls()

    # Muestra u oculta el panel lateral (árbol, archivos y ejercicios) para ganar ancho de vídeo. (F6)
    def toggle_sidebar(self):
        visible = not self.left_panel.isVisible()
        self.left_panel.setVisible(visible)
        self.btn_sidebar.setChecked(not visible)
        self.data_manager.set_setting("sidebar_hidden", not visible)

    def show_about(self):
        AboutDialog(self, self.dark_mode).exec()

    def show_options(self):
        # Antes de abrir Opciones se guarda todo lo pendiente (así una copia exportada incluye lo último).
        self._save_notes_if_modified()
        self._save_position()
        self.study_tracker.flush(force=True)
        dlg = OptionsDialog(self, self.data_manager)
        dlg.exec()
        if dlg.restart_required:
            self._restart_after_import()
            return
        self.auto_complete = self.data_manager.get_auto_complete()
        self._update_today_line()  # Al borrar los datos desde Opciones, el tiempo de hoy vuelve a 0.
        self.notes_autosave_timer.setInterval(max(1, self.data_manager.get_notes_autosave_ms()))

    # --- LÓGICA DE BOTONES --- #

    def toggle_repeat(self, checked):
        self.repeat_enabled = checked

    def toggle_continuous(self, checked):
        self.continuous_enabled = checked

    def change_speed(self, delta, reset=False):
        if reset:
            new_rate = 1.0
        else:
            new_rate = round(self.player.get_rate() + delta, 1)

        new_rate = max(0.5, min(new_rate, 3.0))
        self.player.set_rate(new_rate)

    # =================================================
    # GESTIÓN DE EJERCICIOS Y ARCHIVOS
    # =================================================

    # Busca archivos extra (PDFs, ejercicios) en la carpeta del video y crea botones para abrirlos.

    # Vacía los paneles de "Archivos relacionados" y "Ejercicios".
    def _clear_related_files(self):
        for layout in (self.files_layout, self.ex_layout):
            while layout.count():
                child = layout.takeAt(0)
                if child.widget():
                    child.widget().deleteLater()

    # Botón "Recursos del curso" (si el curso tiene configurada una carpeta de recursos que exista).
    def _add_resources_button(self):
        resources = self.course_config.resources_path(self.course_path) if self.course_path else ""
        if resources:
            btn = QPushButton(tr(" Recursos del curso"))
            btn.setToolTip(resources)
            icon = resource_path(os.path.join("assets", "images", f"folder{'_dark' if self.dark_mode else '_light'}.svg"))
            if os.path.exists(icon):
                btn.setIcon(QIcon(icon))
            btn.clicked.connect(lambda _=False, p=resources: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
            self.files_layout.addWidget(btn)

    def _load_related_files(self, folder):
        self._clear_related_files()
        self._add_resources_button()

        try:
            entries = sorted(os.listdir(folder), key=natural_sort_key)
        except OSError as e:
            log.warning("No se pudo leer el directorio del capítulo: %s", e)
            return

        # Capítulo sin ejercicios propios: se ofrecen los comunes de la raíz del curso, si los hay.
        shared = self._shared_exercises(folder)
        if shared:
            self._add_exercise_widget(shared, self.course_path)

        for f in entries:
            full_p = os.path.join(folder, f)

            # SECCIÓN EJERCICIOS (Refactorizada con Widget)
            # Las carpetas de ejercicios/prácticas se reconocen por los prefijos configurados en el curso.
            if os.path.isdir(full_p) and is_exercise_dir(f, self.course_config.prefixes):
                self._add_exercise_widget(full_p, folder)

            elif os.path.isfile(full_p):
                ext = os.path.splitext(f)[1].lower()
                # if ext not in VIDEO_EXTS and ext not in AUDIO_EXTS and ext != ".test" and not f.endswith(".txt") and not f.endswith(".md"):
                if ext not in VIDEO_EXTS and ext not in AUDIO_EXTS and ext != ".test" and not f.endswith(".txt"):
                     btn = QPushButton(f)
                     # Pregunta si abrirlo con la aplicación del curso o con la del equipo (ver ExerciseActions).
                     btn.clicked.connect(lambda ch, p=full_p: self.exercise_actions.open_related_file(p, self.course_path))
                     self.files_layout.addWidget(btn)

    # Carpeta de ejercicios de la raíz del curso, para los capítulos que no tienen la suya ("" si no aplica).
    def _shared_exercises(self, folder: str) -> str:
        if self._same_path(folder, self.course_path) or find_exercise_folder(folder, self.course_config.prefixes):
            return ""
        return find_exercise_folder(self.course_path, self.course_config.prefixes) or ""

    # Botones de una carpeta de ejercicios. 'chapter_dir' es la carpeta que la contiene (da nombre a la copia de trabajo).
    def _add_exercise_widget(self, path: str, chapter_dir: str):
        ex_widget = ExerciseWidget(
            parent=self.exercises_container,
            folder_path=path,
            folder_name=os.path.basename(path),
            dark_mode=self.dark_mode,
            app_name=self.course_config.app_name or app_display_name(self.data_manager.get_ide_path())
        )

        # CONECTAMOS las señales a nuestros métodos locales.
        # Usamos lambda para pasar los argumentos necesarios (ruta fuente, ruta padre)
        ex_widget.on_open_ide_click = lambda p: self.exercise_actions.open_exercises(p, chapter_dir, self.course_path)
        ex_widget.on_copy_click = lambda p: self.exercise_actions.copy_to_work_dir(p, chapter_dir, self.course_path)

        self.ex_layout.addWidget(ex_widget)

    # F8: abre con la aplicación configurada la carpeta de ejercicios del capítulo actual o, si no tiene, la común del curso.

    def _open_current_exercise_shortcut(self):
        if not self.current_media_info:
            return
        chapter_dir = self.current_media_info.get("parent_dir") or self.current_media_info.get("chapter_dir")
        if not chapter_dir or not os.path.isdir(chapter_dir):
            return

        exercises = find_exercise_folder(chapter_dir, self.course_config.prefixes)
        if not exercises:
            exercises = self._shared_exercises(chapter_dir)
            if exercises:
                chapter_dir = self.course_path
        if exercises:
            self.exercise_actions.open_exercises(exercises, chapter_dir, self.course_path)
        else:
            log.info("F8: no hay carpeta de ejercicios en %s", chapter_dir)

    # F2 / doble clic en la imagen: muestra el info.txt de la raíz del curso (sin distinguir mayúsculas).

    def show_course_info(self):
        if not self.course_path:
            return

        info_path = None
        try:
            for f in os.listdir(self.course_path):
                if f.lower() == "info.txt":
                    info_path = os.path.join(self.course_path, f)
                    break
        except OSError:
            pass

        if info_path:
            try:
                with open(info_path, "r", encoding="utf-8") as f:
                    content = f.read()
            except (OSError, UnicodeDecodeError):
                content = tr("Error al leer el archivo info.txt")
        else:
            content = tr("No se encontró el archivo info.txt en la raíz del curso.")

        show_course_info_dialog(self, content, self.dark_mode)

    # Abre un directorio de grabaciones/audios: el usuario lo eligió explícitamente, así que se fuerza el modo audio.

    def change_audios(self):
        last_dir = self.data_manager.get_last_open_dir()
        path = QFileDialog.getExistingDirectory(self, tr("Seleccionar Directorio de Audios"), last_dir)
        if path:
            self._open_course(path, force_audio=True)

    # =======================================================================
    #   FUNCIÓN PARA ASEGURAR ESCRITURA EN CAMPOS "APUNTES" Y "DESCRIPCIÓN"
    # =======================================================================

    def _safe_shortcut(self, action_callback):
        focus_widget = QApplication.focusWidget()
        if focus_widget in [self.txt_notes, self.txt_desc]:
            return
        action_callback()

    # =======================================================================
    #   FUNCIONES PARA LA SUBIDA/BAJADA DE VOLUMEN Y PANTALLA COMPLETA
    # =======================================================================

    # El slider es la fuente de verdad: al cambiar su valor, su señal valueChanged actualiza el reproductor. (Antes se leía el volumen de VLC, que vale -1 antes de reproducir, y la primera pulsación dejaba el volumen en 4%).
    def _volume_up(self):
        self.slider_vol.setValue(min(100, self.slider_vol.value() + 5))

    def _volume_down(self):
        self.slider_vol.setValue(max(0, self.slider_vol.value() - 5))

    def _exit_fullscreen(self):
        if self.is_video_fullscreen:
            self.toggle_fullscreen()

    # =======================================================================
    #   ATAJOS DE TECLADO (SHORTCUTS) - CONFIGURACIÓN AVANZADA
    # =======================================================================

    # Configura los atajos de teclado globales de la aplicación.

    def setup_shortcuts(self):

        # --- 1. CONTROL DE REPRODUCCIÓN Y NAVEGACIÓN --- #

        # Espacio: Play/Pause (Con validación de escritura)
        self.sc_play = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self.sc_play.activated.connect(lambda: self._safe_shortcut(self.player.toggle_play_pause))

        # Flechas Simples: Seek +/- 5 seg (Con validación)
        self.sc_seek_back = QShortcut(QKeySequence(Qt.Key.Key_Left), self)
        self.sc_seek_back.activated.connect(lambda: self._safe_shortcut(lambda: self.player.seek_relative(-5000)))

        self.sc_seek_fwd = QShortcut(QKeySequence(Qt.Key.Key_Right), self)
        self.sc_seek_fwd.activated.connect(lambda: self._safe_shortcut(lambda: self.player.seek_relative(5000)))

        # Alt + Flechas: Cambiar de Video (Anterior / Siguiente)
        QShortcut(QKeySequence("Alt+Right"), self).activated.connect(self.play_next)
        QShortcut(QKeySequence("Alt+Left"), self).activated.connect(self.play_previous)

        # --- 2. CONTROL DE VELOCIDAD (Ctrl +, -, *) --- #

        # Aumentar velocidad (Ctrl + +) teclado numérico
        QShortcut(QKeySequence("Ctrl++"), self).activated.connect(lambda: self.change_speed(0.1))

        # Disminuir velocidad (Ctrl + -)
        QShortcut(QKeySequence("Ctrl+-"), self).activated.connect(lambda: self.change_speed(-0.1))

        # Normalizar velocidad (Ctrl + *)
        QShortcut(QKeySequence("Ctrl+*"), self).activated.connect(lambda: self.change_speed(0, reset=True))


        # --- 3. MENÚS Y OPCIONES (Alt + Letra) --- #

        # Alt + K: Configurar el curso abierto
        QShortcut(QKeySequence("Alt+K"), self).activated.connect(self.show_course_settings)

        # Alt + B: Biblioteca de cursos
        QShortcut(QKeySequence("Alt+B"), self).activated.connect(self.show_library)

        # Ctrl + F: Buscar (en el curso actual o en toda la biblioteca)
        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.show_search)

        # Alt + L: Estudio (calendario, estadísticas y planificación)
        QShortcut(QKeySequence("Alt+L"), self).activated.connect(self.show_study)

        # Alt + C: Abrir Curso (carpeta)
        QShortcut(QKeySequence("Alt+C"), self).activated.connect(self.change_course)

        # Alt + A: Abrir Audios
        QShortcut(QKeySequence("Alt+A"), self).activated.connect(self.change_audios)

        # Alt + O: Opciones
        QShortcut(QKeySequence("Alt+O"), self).activated.connect(self.show_options)

        # Alt + P: Ventana Configurar Pomodoro
        QShortcut(QKeySequence("Alt+P"), self).activated.connect(self.show_pomodoro)

        # Alt + T: Cambiar Tema (Oscuro/Claro)
        QShortcut(QKeySequence("Alt+T"), self).activated.connect(self.toggle_theme)


        # --- 4. FUNCIONES "F" (Teclas de Función) --- #

        # F1: Acerca de
        QShortcut(QKeySequence(Qt.Key.Key_F1), self).activated.connect(self.show_about)

        # F2: Información del Curso
        QShortcut(QKeySequence(Qt.Key.Key_F2), self).activated.connect(self.show_course_info)

        # F3: Iniciar Pomodoro (Valores por defecto)
        QShortcut(QKeySequence(Qt.Key.Key_F3), self).activated.connect(self._toggle_pomodoro_f3)

        # F4: Detener Pomodoro
        QShortcut(QKeySequence(Qt.Key.Key_F4), self).activated.connect(self._stop_pomodoro_and_notify)

        # F5: Marcar la Casilla de Verificación ¿Completado?
        QShortcut(QKeySequence(Qt.Key.Key_F5), self).activated.connect(self.chk_completed.click)

        # F6: Mostrar/ocultar el panel lateral
        QShortcut(QKeySequence(Qt.Key.Key_F6), self).activated.connect(self.toggle_sidebar)

        # F8: Abrir con la aplicación configurada (solo si el capítulo tiene carpeta de ejercicios/prácticas)
        QShortcut(QKeySequence(Qt.Key.Key_F8), self).activated.connect(self._open_current_exercise_shortcut)

        # F9: Habilitada/Deshabilita Repetir Indefinidamente.
        QShortcut(QKeySequence(Qt.Key.Key_F9), self).activated.connect(self.btn_repeat.toggle)

        # F10: Habilitada/Deshabilita Reproducción Continua.
        QShortcut(QKeySequence(Qt.Key.Key_F10), self).activated.connect(self.btn_continuous.toggle)

        # F11 para Pantalla Completa
        QShortcut(QKeySequence(Qt.Key.Key_F11), self).activated.connect(self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self).activated.connect(self._exit_fullscreen)

        # --- 5. UTILIDADES EXTRAS --- #

        # Volumen (Flechas Arriba/Abajo)
        self.sc_vol_up = QShortcut(QKeySequence(Qt.Key.Key_Up), self)
        self.sc_vol_up.activated.connect(self._volume_up)

        self.sc_vol_down = QShortcut(QKeySequence(Qt.Key.Key_Down), self)
        self.sc_vol_down.activated.connect(self._volume_down)

        # Alt + S: Guardar apuntes
        QShortcut(QKeySequence("Alt+S"), self).activated.connect(self.save_notes)

        # Alt + E: Exportar Apuntes
        QShortcut(QKeySequence("Alt+E"), self).activated.connect(self.show_export_dialog)