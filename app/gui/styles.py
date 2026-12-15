"""
Función: Estilos visuales (tema claro/oscuro).

Punto único donde se definen la paleta y las hojas de estilo (QSS) de la aplicación.
Antes cada diálogo repetía su propio CSS de modo oscuro; ahora se aplica una sola
hoja a toda la aplicación y los diálogos la heredan automáticamente.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QPalette, QColor
from PyQt6.QtCore import Qt

# =================================================
# COLORES COMPARTIDOS
# =================================================

ACCENT_BLUE = "#3a8ee6"
COMPLETED_GREEN = "#00AA00"

# Color de los enlaces dentro de textos HTML (descripciones, info.txt, "Acerca de").
def link_color(dark: bool) -> str:
    return "#66ccff" if dark else "#0000ff"

# Color de los títulos del encabezado (curso, capítulo, medio).
def title_color(dark: bool) -> str:
    return "#ffffff" if dark else "#000000"

# Color de la etiqueta de duración.
def time_label_color(dark: bool) -> str:
    return "#dddddd" if dark else "#333333"

# =================================================
# HOJAS DE ESTILO (QSS)
# =================================================

# Barras divisorias (splitters): área de agarre amplia y transparente con una línea fina visible.
def _splitter_qss(line_color: str) -> str:
    return f"""
        QSplitter::handle {{ background: transparent; }}
        QSplitter::handle:horizontal {{ width: 9px; border-left: 2px solid {line_color}; border-right: 0px; }}
        QSplitter::handle:vertical {{ height: 9px; border-top: 2px solid {line_color}; border-bottom: 0px; }}
        QSplitter::handle:hover {{ border-color: #42a5f5; }}
    """

# Dentro de las pestañas, Qt pinta los editores con el gris de la ventana: el de apuntes se fija en blanco
# para que se vea que ahí se puede escribir.
_LIGHT_QSS = _splitter_qss("#c0c0c0") + """
    QTextEdit#notesEdit { background-color: #ffffff; }
"""

_DARK_QSS = _splitter_qss("#505050") + """
    QToolTip { color: #ffffff; background-color: #2a82da; border: 1px solid white; }
    QTreeWidget { background-color: #252525; color: white; }
    QTextEdit, QTextBrowser { background-color: #303030; color: white; }

    /* Diálogos (Opciones, Pomodoro, Test, Exportar, mensajes...) */
    QDialog QPushButton, QMessageBox QPushButton {
        background-color: #444; color: white; border: 1px solid #666; padding: 5px 15px;
    }
    QDialog QPushButton:hover, QMessageBox QPushButton:hover { background-color: #555; }
    QDialog QPushButton:disabled { color: #888; border-color: #555; }
    QDialog QTextEdit { background-color: #222; }
    QSpinBox { background-color: #555; color: white; border: 1px solid #777; padding: 2px; }
    QTableWidget { background-color: #222; color: white; gridline-color: #555; }
    QHeaderView::section { background-color: #444; color: white; }
"""

# Barra de progreso del vídeo (más alta y con el tramo reproducido en azul).
def slider_qss(dark: bool) -> str:
    if dark:
        groove_border, groove_bg = "#3a3a3a", "#2b2b2b"
        handle = "background: #505050; border: 1px solid #6c6c6c;"
        handle_hover = "#606060"
    else:
        groove_border, groove_bg = "#c0c0c0", "#e0e0e0"
        handle = ("background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #f6f6f6, stop:1 #dadada);"
                  " border: 1px solid #888;")
        handle_hover = "#ffffff"

    return f"""
        QSlider::groove:horizontal {{ border: 1px solid {groove_border}; background: {groove_bg}; height: 10px; border-radius: 4px; }}
        QSlider::sub-page:horizontal {{ background: {ACCENT_BLUE}; border: 1px solid {ACCENT_BLUE}; height: 10px; border-radius: 4px; }}
        QSlider::add-page:horizontal {{ background: {groove_bg}; border: 1px solid {groove_border}; height: 10px; border-radius: 4px; }}
        QSlider::handle:horizontal {{ {handle} width: 24px; height: 24px; margin: -7px 0; border-radius: 4px; }}
        QSlider::handle:horizontal:hover {{ background: {handle_hover}; }}
    """

# =================================================
# FUNCIÓN APPLY_THEME (APLICAR TEMA)
# =================================================

# Configura la paleta y la hoja de estilo global de la aplicación.
# Utiliza el estilo "Fusion" de Qt como base en ambos temas para que se vea igual en Windows y Linux.

def apply_theme(dark: bool, app: QApplication = None) -> None:
    app = app or QApplication.instance()

    # Decirle a Qt (6.8+) qué esquema usa la app, para que no lo imponga el del sistema
    # operativo (p. ej. Zorin/GNOME con "prefer-dark" o Windows en modo oscuro).
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme(Qt.ColorScheme.Dark if dark else Qt.ColorScheme.Light)

    app.setStyle("Fusion")

    if dark:
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Base, QColor(25, 25, 25))
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.ToolTipBase, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(150, 150, 150))
        palette.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
        palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        palette.setColor(QPalette.ColorRole.Link, QColor(link_color(True)))
        palette.setColor(QPalette.ColorRole.LinkVisited, QColor(link_color(True)))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
        palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.black)
        # Controles deshabilitados en gris para que se distingan de los activos.
        for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(127, 127, 127))
        app.setPalette(palette)
        app.setStyleSheet(_DARK_QSS)
    else:
        # Paleta clara explícita: la "estándar" de Fusion sigue el esquema del sistema
        # (Qt 6.5+), así que en un escritorio oscuro saldría oscura con el texto negro.
        palette = QPalette()
        palette.setColor(QPalette.ColorRole.Window, QColor(240, 240, 240))
        palette.setColor(QPalette.ColorRole.WindowText, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.Base, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.AlternateBase, QColor(245, 245, 245))
        palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(255, 255, 220))
        palette.setColor(QPalette.ColorRole.ToolTipText, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.Text, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(120, 120, 120))
        palette.setColor(QPalette.ColorRole.Button, QColor(240, 240, 240))
        palette.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.black)
        palette.setColor(QPalette.ColorRole.BrightText, Qt.GlobalColor.red)
        palette.setColor(QPalette.ColorRole.Link, QColor(link_color(False)))
        palette.setColor(QPalette.ColorRole.LinkVisited, QColor(link_color(False)))
        palette.setColor(QPalette.ColorRole.Highlight, QColor(48, 140, 198))
        palette.setColor(QPalette.ColorRole.HighlightedText, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Light, Qt.GlobalColor.white)
        palette.setColor(QPalette.ColorRole.Midlight, QColor(227, 227, 227))
        palette.setColor(QPalette.ColorRole.Mid, QColor(160, 160, 160))
        palette.setColor(QPalette.ColorRole.Dark, QColor(160, 160, 160))
        palette.setColor(QPalette.ColorRole.Shadow, QColor(105, 105, 105))
        for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
            palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(120, 120, 120))
        app.setPalette(palette)
        app.setStyleSheet(_LIGHT_QSS)
