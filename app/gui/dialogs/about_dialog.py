"""
Función: Ventana que muestra la información de "Acerca de" (mensaje, versión y fecha de publicación).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from PyQt6.QtCore import Qt
from app.config import APP_VERSION, PUBLISH_DATE, REPO_GITHUB
from app.gui.styles import link_color
from app.utils.i18n import tr

# =================================================
# CLASE ABOUTDIALOG (VENTANA ACERCA DE)
# =================================================

# Diálogo modal sencillo que muestra la información del desarrollador, la versión de la aplicación y un mensaje de agradecimiento.

class AboutDialog(QDialog):

    # =================================================
    # CONSTRUCTOR (__INIT__)
    # =================================================

    def __init__(self, parent=None, dark_mode=False):
        super().__init__(parent)
        self.dark_mode = dark_mode
        self.setup_ui()

    # =================================================
    # CONFIGURACIÓN DE INTERFAZ (SETUP_UI)
    # =================================================

    # Construye los elementos visuales: etiquetas de texto y botón de aceptar.
    # Elimina el botón de ayuda de la barra de título para limpieza visual.

    def setup_ui(self):
        self.setWindowTitle(tr("Acerca de: Reproductor de Cursos"))
        self.setMinimumWidth(380)

        # Eliminar el botón de ayuda (?) de la barra de título
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        layout = QVBoxLayout(self)
        layout.addSpacing(15)

        body_text = tr(
            "Esta aplicación ha sido desarrollada con Python utilizando la biblioteca PyQt6 y "
            "la librería multimedia VLC. Su propósito es exclusivamente académico, orientado "
            "a cursos digitales, y nació originalmente de una idea surgida en cursos de programación.\n\n"
            "No persigue fines de lucro; su objetivo es ofrecer una herramienta práctica para "
            "reproducir los videos de manera dinámica y agradable.\n\n"
            "El uso adecuado de este aplicativo recae únicamente en el usuario, quien se "
            "compromete a no difundir material protegido por derechos de autor, como cursos "
            "de pago.\n\n"
            "Gracias por utilizarla, por dedicar unos minutos a leer este mensaje y, sobre todo, "
            "por tu interés en aprender a programar.\n\n"
            "¡ Saludos !"
        )

        lbl_body = QLabel(body_text)
        lbl_body.setWordWrap(True)
        lbl_body.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(lbl_body)
        layout.addSpacing(10)

        # Color del enlace según el tema (oscuro o claro) para que resalte
        color = link_color(self.dark_mode)

        # Usamos HTML para formatear.
        sig_text = (
            tr("Versión {version}", version=APP_VERSION) + "<br><br>" +
            tr(PUBLISH_DATE) + "<br><br>" +
            f"<a href='{REPO_GITHUB}' style='color: {color}; text-decoration: none;'>{REPO_GITHUB}</a>"
        )

        lbl_sig = QLabel(sig_text)
        lbl_sig.setAlignment(Qt.AlignmentFlag.AlignRight)

        # Esta peermite que al dar clic se abra el navegador web.
        lbl_sig.setOpenExternalLinks(True)

        lbl_sig.setStyleSheet("font-weight: bold;")
        layout.addWidget(lbl_sig)
        layout.addSpacing(20)

        # Botón
        btn_layout = QHBoxLayout()
        btn_ok = QPushButton(tr("Aceptar"))
        btn_ok.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ok.clicked.connect(self.accept)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_ok)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)

