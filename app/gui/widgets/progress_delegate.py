"""
Función: Mini barra de progreso en las filas de capítulo del árbol.

Delegado de QTreeWidget que, en las filas que tienen datos de progreso (capítulos y
carpetas), reserva un hueco a la derecha y dibuja una barra con el porcentaje visto.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

from PyQt6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem
from PyQt6.QtGui import QColor, QPainter, QPalette
from PyQt6.QtCore import Qt, QRect

from app.gui.styles import COMPLETED_GREEN
from app.utils.i18n import tr

# Rol donde el gestor del árbol guarda la tupla (vistos, total) de cada capítulo.
PROGRESS_ROLE = Qt.ItemDataRole.UserRole + 1

BAR_WIDTH = 46
BAR_HEIGHT = 6
MARGIN = 6

# =================================================
# CLASE PROGRESSDELEGATE
# =================================================

class ProgressDelegate(QStyledItemDelegate):

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index):
        progress = index.data(PROGRESS_ROLE)
        if not progress or not progress[1]:
            super().paint(painter, option, index)
            return

        done, total = progress
        reserved = BAR_WIDTH + 2 * MARGIN

        # 1. Texto normal, pero sin invadir el hueco de la barra (se recorta con "...").
        text_option = QStyleOptionViewItem(option)
        text_option.rect = QRect(option.rect.left(), option.rect.top(),
                                 max(0, option.rect.width() - reserved), option.rect.height())
        super().paint(painter, text_option, index)

        # 2. Barra: fondo + parte vista.
        bar = QRect(option.rect.right() - BAR_WIDTH - MARGIN,
                    option.rect.center().y() - BAR_HEIGHT // 2, BAR_WIDTH, BAR_HEIGHT)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = option.palette.color(QPalette.ColorRole.Mid)
        track.setAlpha(110)
        painter.setBrush(track)
        painter.drawRoundedRect(bar, 3, 3)
        if done:
            filled = QRect(bar)
            filled.setWidth(max(BAR_HEIGHT, round(bar.width() * done / total)))
            painter.setBrush(QColor(COMPLETED_GREEN))
            painter.drawRoundedRect(filled, 3, 3)
        painter.restore()

    # Texto de ayuda al pasar el ratón: "3 de 10 vistos (30 %)".
    @staticmethod
    def tooltip_for(done: int, total: int) -> str:
        pct = round(100 * done / total) if total else 0
        return tr("{done} de {total} vistos ({pct} %)", done=done, total=total, pct=pct)
