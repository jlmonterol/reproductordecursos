"""
Función: Gráficas del calendario de estudio, dibujadas con QPainter (sin librerías externas).

- MonthHeatmap: un mes en cuadrícula; cada día se colorea según el tiempo estudiado
  (más intenso cuanto más cerca de la meta del día). Emite day_clicked al pulsar un día.
- BarChart: barras verticales de tiempo con la meta de cada barra como línea discontinua.
- HBarList: barras horizontales (tiempo por curso).

Los colores salen de la paleta activa, así que se adaptan solos al tema claro u oscuro.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import datetime
import calendar
from typing import Dict, List, Optional, Tuple

from PyQt6.QtWidgets import QWidget, QToolTip, QSizePolicy
from PyQt6.QtGui import QPainter, QColor, QPen, QPalette, QFontMetrics, QMouseEvent
from PyQt6.QtCore import Qt, QRectF, QPointF, pyqtSignal, QLocale, QSize, QDate

from app.gui.styles import ACCENT_BLUE, COMPLETED_GREEN
from app.logic.study_stats import format_axis, format_duration, goal_for_day, iso
from app.utils.i18n import current_language

# Color de la meta (línea discontinua y bordes de días con meta).
GOAL_COLOR = "#f0a030"


def _text_color(widget: QWidget) -> QColor:
    return widget.palette().color(QPalette.ColorRole.WindowText)


def _muted(widget: QWidget, alpha: int = 90) -> QColor:
    color = QColor(_text_color(widget))
    color.setAlpha(alpha)
    return color


def locale() -> QLocale:
    return QLocale(current_language())


def qdate(day: datetime.date) -> QDate:
    return QDate(day.year, day.month, day.day)


# =================================================
# CLASE MONTHHEATMAP (CALENDARIO MENSUAL)
# =================================================

class MonthHeatmap(QWidget):

    day_clicked = pyqtSignal(object)   # datetime.date

    HEADER_H = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        today = datetime.date.today()
        self.year, self.month = today.year, today.month
        self.by_day: Dict[str, float] = {}
        self.goals: List[int] = [0] * 7
        self.today = today
        self.selected: Optional[datetime.date] = today
        self._cells: List[Tuple[QRectF, datetime.date]] = []
        self.setMinimumSize(420, 300)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_month(self, year: int, month: int):
        self.year, self.month = year, month
        self.update()

    def set_data(self, by_day: Dict[str, float], goals: List[int], today: datetime.date):
        self.by_day, self.goals, self.today = by_day, goals, today
        self.update()

    def set_selected(self, day: Optional[datetime.date]):
        self.selected = day
        self.update()

    # Intensidad 0..4 del color de un día: respecto a su meta o, sin meta, respecto a 1 hora.
    def _level(self, day: datetime.date) -> int:
        seconds = self.by_day.get(iso(day), 0)
        if seconds < 60:
            return 0
        reference = goal_for_day(self.goals, day) or 3600.0
        ratio = seconds / reference
        return 4 if ratio >= 1 else 3 if ratio >= 0.66 else 2 if ratio >= 0.33 else 1

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(self.year, self.month)
        w = self.width() / 7
        h = (self.height() - self.HEADER_H) / len(weeks)
        loc = locale()

        # Cabecera con los días de la semana.
        p.setPen(_muted(self, 170))
        for col in range(7):
            name = loc.dayName(col + 1, QLocale.FormatType.ShortFormat)
            p.drawText(QRectF(col * w, 0, w, self.HEADER_H), Qt.AlignmentFlag.AlignCenter, name)

        green = QColor(COMPLETED_GREEN)
        empty = _muted(self, 25)
        self._cells = []
        for row, week in enumerate(weeks):
            for col, day in enumerate(week):
                if day.month != self.month:
                    continue
                rect = QRectF(col * w + 3, self.HEADER_H + row * h + 3, w - 6, h - 6)
                self._cells.append((rect, day))

                level = self._level(day)
                fill = QColor(green) if level else empty
                if level:
                    fill.setAlpha((70, 120, 175, 235)[level - 1])
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawRoundedRect(rect, 6, 6)

                # Borde: seleccionado > hoy > día con meta (discontinuo).
                if day == self.selected:
                    p.setPen(QPen(QColor(ACCENT_BLUE), 3))
                elif day == self.today:
                    p.setPen(QPen(_text_color(self), 2))
                elif goal_for_day(self.goals, day) > 0:
                    goal_pen = QColor(GOAL_COLOR)
                    goal_pen.setAlpha(150)
                    p.setPen(QPen(goal_pen, 1.2, Qt.PenStyle.DashLine))
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 6, 6)

                # Número del día y tiempo estudiado.
                strong = level >= 3
                p.setPen(QColor("white") if strong else _text_color(self))
                font = p.font()
                font.setBold(day == self.today)
                p.setFont(font)
                p.drawText(rect.adjusted(6, 4, -6, -4), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, str(day.day))
                seconds = self.by_day.get(iso(day), 0)
                if seconds >= 60 and rect.height() > 34:
                    font.setBold(False)
                    p.setFont(font)
                    p.drawText(rect.adjusted(4, 4, -6, -4), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                               format_axis(seconds))
        p.end()

    def _day_at(self, pos: QPointF) -> Optional[datetime.date]:
        for rect, day in self._cells:
            if rect.contains(pos):
                return day
        return None

    def mousePressEvent(self, event: QMouseEvent):
        day = self._day_at(event.position())
        if day and event.button() == Qt.MouseButton.LeftButton:
            self.set_selected(day)
            self.day_clicked.emit(day)

    def mouseMoveEvent(self, event: QMouseEvent):
        day = self._day_at(event.position())
        if day:
            text = locale().toString(qdate(day), QLocale.FormatType.LongFormat) + "\n" + \
                   format_duration(self.by_day.get(iso(day), 0))
            goal = goal_for_day(self.goals, day)
            if goal:
                text += " / " + format_duration(goal)
            QToolTip.showText(event.globalPosition().toPoint(), text, self)
        else:
            QToolTip.hideText()


# =================================================
# CLASE BARCHART (BARRAS VERTICALES)
# =================================================

class BarChart(QWidget):

    LEFT, BOTTOM, TOP = 44, 26, 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: List[float] = []
        self.goals: List[float] = []
        self.labels: List[str] = []
        self.tooltips: List[str] = []
        self.highlight = -1
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_data(self, values, goals, labels, tooltips=None, highlight: int = -1):
        self.values, self.goals, self.labels = list(values), list(goals), list(labels)
        self.tooltips = list(tooltips or labels)
        self.highlight = highlight
        self.update()

    # Máximo "redondo" del eje: 15 min, 30 min, 1 h, 2 h...
    @staticmethod
    def _nice_max(value: float) -> float:
        for step in (900, 1800, 3600, 7200, 3 * 3600, 4 * 3600, 6 * 3600, 8 * 3600, 12 * 3600, 24 * 3600):
            if value <= step:
                return step
        top = 24 * 3600
        while top < value:
            top *= 2
        return top

    def _plot_rect(self) -> QRectF:
        return QRectF(self.LEFT, self.TOP, max(1, self.width() - self.LEFT - 8),
                      max(1, self.height() - self.TOP - self.BOTTOM))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot_rect()
        count = len(self.values)
        top = self._nice_max(max(self.values + self.goals + [1]))

        # Líneas de guía y eje vertical.
        fm = QFontMetrics(p.font())
        for i in range(5):
            y = plot.bottom() - plot.height() * i / 4
            p.setPen(QPen(_muted(self, 35 if i else 110), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(_muted(self, 170))
            p.drawText(QRectF(0, y - 8, self.LEFT - 6, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, format_axis(top * i / 4))
        if not count:
            p.end()
            return

        slot = plot.width() / count
        bar_w = max(2.0, min(48.0, slot * 0.68))
        # Etiquetas del eje X: se saltan algunas si no caben.
        widest = max((fm.horizontalAdvance(t) for t in self.labels), default=0) + 6
        every = max(1, int(widest // slot) + 1)

        for i, value in enumerate(self.values):
            x = plot.left() + slot * i + (slot - bar_w) / 2
            goal = self.goals[i] if i < len(self.goals) else 0
            if value > 0:
                height = plot.height() * value / top
                color = QColor(COMPLETED_GREEN if goal and value >= goal else ACCENT_BLUE)
                if self.highlight >= 0 and i != self.highlight:
                    color.setAlpha(120)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(color)
                p.drawRoundedRect(QRectF(x, plot.bottom() - height, bar_w, height), 3, 3)
            if goal > 0:
                y = plot.bottom() - plot.height() * goal / top
                p.setPen(QPen(QColor(GOAL_COLOR), 2, Qt.PenStyle.DashLine))
                p.drawLine(QPointF(x - 3, y), QPointF(x + bar_w + 3, y))
            if i % every == 0 and i < len(self.labels):
                font = p.font()
                font.setBold(i == self.highlight)
                p.setFont(font)
                p.setPen(_text_color(self) if i == self.highlight else _muted(self, 170))
                p.drawText(QRectF(plot.left() + slot * i - 20, plot.bottom() + 4, slot + 40, self.BOTTOM - 4),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.labels[i])
        p.end()

    def mouseMoveEvent(self, event: QMouseEvent):
        plot = self._plot_rect()
        count = len(self.values)
        x = event.position().x()
        if not count or not (plot.left() <= x <= plot.right()):
            QToolTip.hideText()
            return
        i = min(count - 1, int((x - plot.left()) / (plot.width() / count)))
        text = f"{self.tooltips[i]}\n{format_duration(self.values[i])}"
        if i < len(self.goals) and self.goals[i]:
            text += " / " + format_duration(self.goals[i])
        QToolTip.showText(event.globalPosition().toPoint(), text, self)


# =================================================
# CLASE HBARLIST (BARRAS HORIZONTALES)
# =================================================

class HBarList(QWidget):

    ROW_H = 26

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: List[Tuple[str, float]] = []
        self.empty_text = ""

    def set_data(self, rows: List[Tuple[str, float]], empty_text: str = ""):
        self.rows, self.empty_text = rows, empty_text
        self.setMinimumHeight(max(self.ROW_H, len(rows) * self.ROW_H) + 4)
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(300, max(self.ROW_H, len(self.rows) * self.ROW_H) + 4)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.rows:
            p.setPen(_muted(self, 150))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            p.end()
            return
        fm = QFontMetrics(p.font())
        name_w = min(self.width() * 0.38, max(fm.horizontalAdvance(n) for n, _ in self.rows) + 10)
        value_w = max(fm.horizontalAdvance(format_duration(s)) for _, s in self.rows) + 12
        bar_space = max(10.0, self.width() - name_w - value_w - 8)
        top = max(s for _, s in self.rows) or 1
        for i, (name, seconds) in enumerate(self.rows):
            y = i * self.ROW_H + 2
            p.setPen(_text_color(self))
            p.drawText(QRectF(0, y, name_w - 6, self.ROW_H), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       fm.elidedText(name, Qt.TextElideMode.ElideRight, int(name_w - 6)))
            width = max(3.0, bar_space * seconds / top)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT_BLUE))
            p.drawRoundedRect(QRectF(name_w, y + 6, width, self.ROW_H - 12), 3, 3)
            p.setPen(_muted(self, 200))
            p.drawText(QRectF(name_w + width + 6, y, value_w + 20, self.ROW_H),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, format_duration(seconds))
        p.end()
