"""
Función: Ventana "Estudio": calendario, estadísticas y planificación del tiempo de estudio.

- Calendario: el mes en cuadrícula, coloreado según lo estudiado cada día; al pulsar un día
  se ve el detalle (cursos, vídeos/audios, vistos, tests y tiempo manual).
- Estadísticas: por día, semana, mes, trimestre, semestre o año, con gráfica de barras,
  indicadores (total, media, rachas, vistos, metas cumplidas) y tiempo por curso.
- Planificación: meta diaria por día de la semana y fecha objetivo para terminar cada curso.

No es modal: puede quedarse abierta mientras se reproduce (la ventana principal la refresca).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import html
import datetime
from typing import List

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QComboBox, QTabWidget,
    QWidget, QTextBrowser, QFrame, QSpinBox, QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QDateEdit, QLineEdit, QDialogButtonBox, QInputDialog, QScrollArea, QSplitter, QStyle
)
from PyQt6.QtCore import Qt, QLocale, pyqtSignal
from PyQt6.QtGui import QBrush, QColor

from app.data.data_manager import DataManager
from app.logic import study_stats as st
from app.gui.widgets.study_charts import MonthHeatmap, BarChart, HBarList, locale, qdate, GOAL_COLOR
from app.gui.dialogs.message_dialogs import ask_confirmation
from app.gui.styles import COMPLETED_GREEN
from app.utils.i18n import tr

TAB_CALENDAR, TAB_STATS, TAB_PLAN = range(3)

# Periodos de las estadísticas con su nombre visible (mismo orden que study_stats.PERIODS).
PERIOD_NAMES = ("Día", "Semana", "Mes", "Trimestre", "Semestre", "Año")

PLAN_COL_COURSE, PLAN_COL_PROGRESS, PLAN_COL_TARGET, PLAN_COL_NEED, PLAN_COL_PACE, PLAN_COL_STATUS = range(6)


def _capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]


def _media_name(rel_path: str) -> str:
    return os.path.splitext(os.path.basename(rel_path))[0]


def _number(value: float) -> str:
    return locale().toString(float(value), "f", 1)


# =================================================
# DIÁLOGO: AÑADIR TIEMPO MANUAL
# =================================================

class ManualTimeDialog(QDialog):

    def __init__(self, parent, courses: List[dict], day: datetime.date, course_path: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("Añadir tiempo de estudio"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        layout = QGridLayout(self)

        layout.addWidget(QLabel(tr("Día:")), 0, 0)
        self.date_edit = QDateEdit(qdate(day))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setMaximumDate(qdate(datetime.date.today()))
        layout.addWidget(self.date_edit, 0, 1, 1, 3)

        layout.addWidget(QLabel(tr("Tiempo:")), 1, 0)
        self.spin_hours = QSpinBox()
        self.spin_hours.setRange(0, 16)
        self.spin_hours.setSuffix(tr(" h"))
        self.spin_minutes = QSpinBox()
        self.spin_minutes.setRange(0, 59)
        self.spin_minutes.setSingleStep(5)
        self.spin_minutes.setSuffix(tr(" min"))
        self.spin_minutes.setValue(30)
        layout.addWidget(self.spin_hours, 1, 1)
        layout.addWidget(self.spin_minutes, 1, 2)

        layout.addWidget(QLabel(tr("Curso:")), 2, 0)
        self.cmb_course = QComboBox()
        self.cmb_course.addItem(tr("General (sin curso)"), "")
        for c in courses:
            self.cmb_course.addItem(c["name"], c["path"])
        index = self.cmb_course.findData(course_path)
        self.cmb_course.setCurrentIndex(max(0, index))
        layout.addWidget(self.cmb_course, 2, 1, 1, 3)

        layout.addWidget(QLabel(tr("Nota:")), 3, 0)
        self.txt_note = QLineEdit()
        self.txt_note.setPlaceholderText(tr("Ej.: prácticas en Blender, lectura del capítulo 3..."))
        layout.addWidget(self.txt_note, 3, 1, 1, 3)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons, 4, 0, 1, 4)
        self.resize(420, self.sizeHint().height())

    @property
    def seconds(self) -> int:
        return (self.spin_hours.value() * 60 + self.spin_minutes.value()) * 60

    @property
    def day(self) -> str:
        return self.date_edit.date().toString("yyyy-MM-dd")


# =================================================
# DIÁLOGO: FECHA OBJETIVO
# =================================================

class TargetDateDialog(QDialog):

    def __init__(self, parent, course_name: str, initial: datetime.date):
        super().__init__(parent)
        self.setWindowTitle(tr("Fecha objetivo"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(tr("¿Para cuándo quieres terminar «{name}»?", name=course_name)))
        self.date_edit = QDateEdit(qdate(initial))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setMinimumDate(qdate(datetime.date.today()))
        layout.addWidget(self.date_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def day(self) -> str:
        return self.date_edit.date().toString("yyyy-MM-dd")


# =================================================
# CLASE STUDYDIALOG
# =================================================

class StudyDialog(QDialog):

    # Se emite cuando cambian datos que afectan a la línea "Hoy" de la ventana principal (metas o tiempo manual).
    data_changed = pyqtSignal()

    def __init__(self, parent, data_manager: DataManager, current_course: str = ""):
        super().__init__(parent)
        self.data_manager = data_manager
        self.today = datetime.date.today()
        self.selected_day = self.today
        self.month_ref = self.today.replace(day=1)
        self.period_ref = self.today
        self.courses = data_manager.get_library_courses()

        self.setWindowTitle(tr("Estudio: calendario y estadísticas"))
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)
        self.resize(1000, 660)
        self._setup_ui(current_course)
        self.refresh()

    # =================================================
    # INTERFAZ
    # =================================================

    def _setup_ui(self, current_course: str):
        layout = QVBoxLayout(self)

        # Filtro de curso (vale para el calendario y las estadísticas).
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Curso:")))
        self.cmb_course = QComboBox()
        self._fill_course_combo()
        self.cmb_course.setMinimumWidth(320)
        self.cmb_course.setToolTip(tr("Muestra el tiempo de todos los cursos o solo el de uno. Las metas se comparan con el total."))
        self.cmb_course.currentIndexChanged.connect(lambda *_: self.refresh())
        top.addWidget(self.cmb_course)
        top.addStretch()
        layout.addLayout(top)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_calendar_tab(), tr("Calendario"))
        self.tabs.addTab(self._build_stats_tab(), tr("Estadísticas"))
        self.tabs.addTab(self._build_plan_tab(), tr("Planificación"))
        self.tabs.setStyleSheet("QTabBar::tab { min-width: 130px; min-height: 28px; padding: 0 14px; font-weight: bold; }")
        layout.addWidget(self.tabs, 1)

        bottom = QHBoxLayout()
        bottom.addStretch()
        btn_close = QPushButton(tr("Cerrar"))
        btn_close.clicked.connect(self.close)
        bottom.addWidget(btn_close)
        layout.addLayout(bottom)

    # Botón de navegación: "◀" y "▶" se dibujan con las flechas del sistema (el carácter sale diminuto en algunas fuentes).
    def _nav_button(self, text: str, tooltip: str, slot) -> QPushButton:
        arrows = {"◀": QStyle.StandardPixmap.SP_ArrowLeft, "▶": QStyle.StandardPixmap.SP_ArrowRight}
        if text in arrows:
            btn = QPushButton()
            btn.setIcon(self.style().standardIcon(arrows[text]))
            btn.setFixedWidth(44)
        else:
            btn = QPushButton(text)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(slot)
        return btn

    # ---------- Pestaña Calendario

    def _build_calendar_tab(self) -> QWidget:
        page = QWidget()
        splitter = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 6, 6, 0)
        nav = QHBoxLayout()
        nav.addWidget(self._nav_button("◀", tr("Mes anterior"), lambda: self._move_month(-1)))
        self.lbl_month = QLabel()
        self.lbl_month.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_month.setStyleSheet("font-size: 13pt; font-weight: bold;")
        nav.addWidget(self.lbl_month, 1)
        nav.addWidget(self._nav_button("▶", tr("Mes siguiente"), lambda: self._move_month(1)))
        nav.addWidget(self._nav_button(tr("Hoy"), tr("Volver al mes actual"), self._go_today))
        lv.addLayout(nav)

        self.heatmap = MonthHeatmap()
        self.heatmap.day_clicked.connect(self._on_day_clicked)
        lv.addWidget(self.heatmap, 1)

        self.lbl_month_summary = QLabel()
        lv.addWidget(self.lbl_month_summary)
        legend = QLabel(tr("Verde más intenso = más cerca de la meta del día (o de 1 h si no hay meta). "
                           "Borde naranja discontinuo = día con meta."))
        legend.setWordWrap(True)
        legend.setStyleSheet("color: gray;")
        lv.addWidget(legend)
        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(6, 6, 0, 0)
        self.txt_day = QTextBrowser()
        self.txt_day.setOpenLinks(False)
        rv.addWidget(self.txt_day, 1)
        buttons = QHBoxLayout()
        self.btn_add_manual = QPushButton(tr("Añadir tiempo manual..."))
        self.btn_add_manual.setToolTip(tr("Para lo estudiado fuera del reproductor: prácticas, lecturas, ejercicios..."))
        self.btn_add_manual.clicked.connect(self._add_manual)
        self.btn_remove_manual = QPushButton(tr("Quitar tiempo manual..."))
        self.btn_remove_manual.setToolTip(tr("Quita un tiempo añadido a mano en el día seleccionado."))
        self.btn_remove_manual.clicked.connect(self._remove_manual)
        for b in (self.btn_add_manual, self.btn_remove_manual):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        rv.addLayout(buttons)
        splitter.addWidget(right)
        splitter.setSizes([560, 400])

        QVBoxLayout(page).addWidget(splitter)
        return page

    # ---------- Pestaña Estadísticas

    def _build_stats_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)

        nav = QHBoxLayout()
        self.cmb_period = QComboBox()
        for name in PERIOD_NAMES:
            self.cmb_period.addItem(tr(name))
        self.cmb_period.setCurrentIndex(st.PERIODS.index("week"))
        self.cmb_period.currentIndexChanged.connect(lambda *_: self._load_stats())
        nav.addWidget(self.cmb_period)
        nav.addWidget(self._nav_button("◀", tr("Periodo anterior"), lambda: self._move_period(-1)))
        self.lbl_period = QLabel()
        self.lbl_period.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_period.setStyleSheet("font-size: 12pt; font-weight: bold;")
        nav.addWidget(self.lbl_period, 1)
        nav.addWidget(self._nav_button("▶", tr("Periodo siguiente"), lambda: self._move_period(1)))
        nav.addWidget(self._nav_button(tr("Hoy"), tr("Volver al periodo actual"), self._period_today))
        v.addLayout(nav)

        # Indicadores.
        tiles = QHBoxLayout()
        self.kpi = {}
        for key, caption, tip in (
            ("total", tr("Tiempo total"), tr("Tiempo estudiado en el periodo (reproducción + tiempo manual).")),
            ("average", tr("Media por día estudiado"), tr("Tiempo total entre los días en que estudiaste.")),
            ("streak", tr("Racha actual / mejor"), tr("Días seguidos estudiando al menos 1 minuto (de todos los cursos).")),
            ("done", tr("Vistos"), tr("Vídeos/audios marcados como vistos en el periodo.")),
            ("goals", tr("Metas cumplidas"), tr("Días con meta en que llegaste a ella (sin contar días futuros).")),
        ):
            frame = QFrame()
            frame.setFrameShape(QFrame.Shape.StyledPanel)
            frame.setToolTip(tip)
            fv = QVBoxLayout(frame)
            value = QLabel("—")
            value.setStyleSheet("font-size: 15pt; font-weight: bold;")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = QLabel(caption)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: gray;")
            fv.addWidget(value)
            fv.addWidget(label)
            tiles.addWidget(frame)
            self.kpi[key] = value
        v.addLayout(tiles)

        self.bar_chart = BarChart()
        v.addWidget(self.bar_chart, 3)
        legend = QLabel(tr("Azul: tiempo estudiado · Verde: meta cumplida · Línea naranja: meta"))
        legend.setStyleSheet("color: gray;")
        v.addWidget(legend)

        v.addWidget(QLabel("<b>" + tr("Tiempo por curso") + "</b>"))
        self.course_bars = HBarList()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.course_bars)
        v.addWidget(scroll, 2)
        return page

    # ---------- Pestaña Planificación

    def _build_plan_tab(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)

        box_goals = QGroupBox(tr("Meta diaria (minutos de estudio)"))
        gl = QGridLayout(box_goals)
        goals = self.data_manager.get_study_goals()
        self.goal_spins: List[QSpinBox] = []
        for i in range(7):
            name = _capitalize(locale().dayName(i + 1, QLocale.FormatType.LongFormat))
            lbl = QLabel(name)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin = QSpinBox()
            spin.setRange(0, 720)
            spin.setSingleStep(15)
            spin.setSuffix(tr(" min"))
            spin.setSpecialValueText(tr("Sin meta"))
            spin.setValue(goals[i])
            spin.valueChanged.connect(self._on_goals_changed)
            gl.addWidget(lbl, 0, i)
            gl.addWidget(spin, 1, i)
            self.goal_spins.append(spin)
        self.lbl_week_goal = QLabel()
        gl.addWidget(self.lbl_week_goal, 2, 0, 1, 7)
        v.addWidget(box_goals)

        box_targets = QGroupBox(tr("Fecha objetivo por curso"))
        tv = QVBoxLayout(box_targets)
        self.plan_table = QTableWidget(0, 6)
        self.plan_table.setHorizontalHeaderLabels([tr("Curso"), tr("Progreso"), tr("Fecha objetivo"),
                                                   tr("Necesitas (vistos)"), tr("Tu ritmo (vistos)"), tr("Estado")])
        self.plan_table.verticalHeader().setVisible(False)
        self.plan_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.plan_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.plan_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.plan_table.setAlternatingRowColors(True)
        header = self.plan_table.horizontalHeader()
        header.setSectionResizeMode(PLAN_COL_COURSE, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.plan_table.itemSelectionChanged.connect(self._update_plan_buttons)
        self.plan_table.itemDoubleClicked.connect(lambda *_: self._set_target())
        tv.addWidget(self.plan_table, 1)

        buttons = QHBoxLayout()
        self.btn_set_target = QPushButton(tr("Fijar fecha objetivo..."))
        self.btn_set_target.clicked.connect(self._set_target)
        self.btn_clear_target = QPushButton(tr("Quitar fecha"))
        self.btn_clear_target.clicked.connect(self._clear_target)
        hint = QLabel(tr("Se calcula con los vídeos/audios marcados como vistos, no con el tiempo. Tu ritmo = vistos en los últimos {n} días.", n=st.PACE_DAYS))
        hint.setStyleSheet("color: gray;")
        for b in (self.btn_set_target, self.btn_clear_target):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            buttons.addWidget(b)
        buttons.addStretch()
        buttons.addWidget(hint)
        tv.addLayout(buttons)
        v.addWidget(box_targets, 1)
        return page

    # =================================================
    # CARGA DE DATOS
    # =================================================

    @property
    def course_filter(self) -> str:
        return self.cmb_course.currentData() or ""

    # Con un curso filtrado las metas no se muestran (son del total de estudio).
    def _goals(self) -> List[int]:
        return [0] * 7 if self.course_filter else self.data_manager.get_study_goals()

    # Lista del filtro de cursos, conservando el curso elegido.
    def _fill_course_combo(self):
        current = self.cmb_course.currentData() or ""
        self.cmb_course.blockSignals(True)
        self.cmb_course.clear()
        self.cmb_course.addItem(tr("Todos los cursos"), "")
        for c in self.courses:
            self.cmb_course.addItem(c["name"], c["path"])
        self.cmb_course.setCurrentIndex(max(0, self.cmb_course.findData(current)))
        self.cmb_course.blockSignals(False)

    # Recarga todo (lo llama también la ventana principal mientras se reproduce).
    # Los cursos se vuelven a leer: su progreso cambia al marcar vídeos como vistos con la ventana abierta.
    def refresh(self):
        self.today = datetime.date.today()
        self.courses = self.data_manager.get_library_courses()
        self._fill_course_combo()
        self._load_calendar()
        self._load_day_detail()
        self._load_stats()
        self._load_plan()

    # ---------- Calendario

    def _load_calendar(self):
        start = self.month_ref
        end = st.period_range("month", start)[1]
        by_day = self.data_manager.get_study_time_by_day(st.iso(start), st.iso(end), self.course_filter or None)
        self.heatmap.set_month(start.year, start.month)
        self.heatmap.set_data(by_day, self._goals(), self.today)
        self.heatmap.set_selected(self.selected_day)
        self.lbl_month.setText(_capitalize(locale().toString(qdate(start), "MMMM yyyy")))
        total = sum(by_day.values())
        days = sum(1 for s in by_day.values() if s >= st.MIN_STREAK_SECONDS)
        self.lbl_month_summary.setText(tr("Este mes: <b>{time}</b> en {days} días estudiados",
                                          time=st.format_duration(total), days=days))

    def _move_month(self, steps: int):
        self.month_ref = st.shift_period("month", self.month_ref, steps)
        self._load_calendar()

    def _go_today(self):
        self.month_ref = self.today.replace(day=1)
        self.selected_day = self.today
        self._load_calendar()
        self._load_day_detail()

    def _on_day_clicked(self, day: datetime.date):
        self.selected_day = day
        self._load_day_detail()

    # Detalle del día seleccionado en HTML.
    def _load_day_detail(self):
        day = st.iso(self.selected_day)
        course = self.course_filter or None
        entries = self.data_manager.get_study_entries(day, day, course)
        completed = self.data_manager.get_completed_entries(day, day, course)
        tests = self.data_manager.get_test_entries(day, day, course)
        total = sum(e["seconds"] for e in entries)
        goal = st.goal_for_day(self._goals(), self.selected_day)

        parts = [f"<h3>{html.escape(_capitalize(locale().toString(qdate(self.selected_day), QLocale.FormatType.LongFormat)))}</h3>"]
        line = tr("Tiempo estudiado: <b>{time}</b>", time=st.format_duration(total))
        if goal:
            ok = total >= goal
            mark = f"<span style='color:{COMPLETED_GREEN if ok else GOAL_COLOR}'>{'✔' if ok else '✘'}</span>"
            line += " · " + tr("meta: {time}", time=st.format_duration(goal)) + " " + mark
        parts.append(f"<p>{line}</p>")

        if not entries and not completed and not tests:
            parts.append("<p style='color:gray'>" + tr("No hay estudio registrado este día.") + "</p>")

        for name, path, seconds in st.course_breakdown(entries):
            parts.append(f"<p><b>{html.escape(name)}</b> — {st.format_duration(seconds)}</p><ul>")
            for e in sorted((e for e in entries if (e["course_path"] or "") == path), key=lambda e: -e["seconds"]):
                if e["manual"]:
                    label = "✍ " + tr("Tiempo manual") + (f": <i>{html.escape(e['note'])}</i>" if e["note"] else "")
                else:
                    label = html.escape(_media_name(e["rel_path"]))
                parts.append(f"<li>{label} — {st.format_duration(e['seconds'])}</li>")
            parts.append("</ul>")

        if completed:
            parts.append("<p><b>" + tr("Marcados como vistos ({n})", n=len(completed)) + "</b></p><ul>")
            for c in completed:
                parts.append(f"<li style='color:{COMPLETED_GREEN}'>✔ {html.escape(_media_name(c['rel_path']))} "
                             f"<span style='color:gray'>({html.escape(c['course_name'])})</span></li>")
            parts.append("</ul>")
        if tests:
            parts.append("<p><b>" + tr("Cuestionarios/Evaluaciones realizados") + "</b></p><ul>")
            for t in tests:
                parts.append(f"<li>📝 {html.escape(_media_name(t['test_key']))}: <b>{t['percent']:.0f} %</b> "
                             f"<span style='color:gray'>({html.escape(t['course_name'])})</span></li>")
            parts.append("</ul>")
        self.txt_day.setHtml("".join(parts))
        self.btn_add_manual.setEnabled(self.selected_day <= self.today)
        self.btn_remove_manual.setEnabled(any(e["manual"] for e in entries))

    # ---------- Tiempo manual

    def _add_manual(self):
        dlg = ManualTimeDialog(self, self.courses, self.selected_day, self.course_filter)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.seconds > 0:
            self.data_manager.add_manual_study(dlg.day, dlg.seconds, dlg.cmb_course.currentData() or "",
                                               dlg.txt_note.text().strip())
            self.selected_day = datetime.date.fromisoformat(dlg.day)
            self.month_ref = self.selected_day.replace(day=1)
            self.refresh()
            self.data_changed.emit()

    def _remove_manual(self):
        day = st.iso(self.selected_day)
        manual = [e for e in self.data_manager.get_study_entries(day, day, self.course_filter or None) if e["manual"]]
        if not manual:
            return
        labels = [f"{st.format_duration(e['seconds'])} — {e['course_name'] or tr('General')}"
                  + (f" — {e['note']}" if e["note"] else "") for e in manual]
        if len(manual) == 1:
            chosen = 0
            if not ask_confirmation(self, tr("Quitar tiempo manual"), tr("¿Quitar este tiempo?\n\n{item}", item=labels[0])):
                return
        else:
            text, ok = QInputDialog.getItem(self, tr("Quitar tiempo manual"), tr("Tiempo a quitar:"), labels, 0, False)
            if not ok:
                return
            chosen = labels.index(text)
        self.data_manager.delete_manual_study(manual[chosen]["id"])
        self.refresh()
        self.data_changed.emit()

    # ---------- Estadísticas

    @property
    def period(self) -> str:
        return st.PERIODS[self.cmb_period.currentIndex()]

    def _move_period(self, steps: int):
        self.period_ref = st.shift_period(self.period, self.period_ref, steps)
        self._load_stats()

    def _period_today(self):
        self.period_ref = self.today
        self._load_stats()

    def _period_title(self, kind: str, start: datetime.date, end: datetime.date) -> str:
        loc = locale()
        if kind == "day":
            return _capitalize(loc.toString(qdate(start), QLocale.FormatType.LongFormat))
        if kind == "week":
            return tr("Semana del {start} al {end}", start=loc.toString(qdate(start), "d MMM"),
                      end=loc.toString(qdate(end), "d MMM yyyy"))
        if kind == "month":
            return _capitalize(loc.toString(qdate(start), "MMMM yyyy"))
        if kind == "quarter":
            return tr("Trimestre {n} de {year}", n=(start.month - 1) // 3 + 1, year=start.year)
        if kind == "semester":
            return tr("Semestre {n} de {year}", n=(start.month - 1) // 6 + 1, year=start.year)
        return str(start.year)

    def _bucket_label(self, kind: str, start: datetime.date) -> str:
        loc = locale()
        if kind in ("day", "week"):
            return f"{loc.dayName(start.isoweekday(), QLocale.FormatType.ShortFormat)} {start.day}"
        if kind == "month":
            return str(start.day)
        if kind == "quarter":
            return loc.toString(qdate(start), "d MMM")
        return loc.monthName(start.month, QLocale.FormatType.ShortFormat)

    def _load_stats(self):
        kind = self.period
        start, end = st.period_range(kind, self.period_ref)
        buckets = st.period_buckets(kind, self.period_ref)
        course = self.course_filter or None
        goals = self._goals()
        chart_start, chart_end = buckets[0][0], buckets[-1][1]
        by_day = self.data_manager.get_study_time_by_day(st.iso(min(start, chart_start)),
                                                         st.iso(max(end, chart_end)), course)

        self.lbl_period.setText(self._period_title(kind, start, end))
        values = [st.sum_range(by_day, a, b) for a, b in buckets]
        bucket_goals = [st.goal_for_range(goals, a, b) for a, b in buckets]
        labels = [self._bucket_label(kind, a) for a, _ in buckets]
        tips = [self._period_title("day", a, b) if a == b else
                f"{locale().toString(qdate(a), 'd MMM')} – {locale().toString(qdate(b), 'd MMM yyyy')}"
                for a, b in buckets]
        highlight = next((i for i, (a, b) in enumerate(buckets) if a <= self.period_ref <= b), -1) if kind == "day" else -1
        self.bar_chart.set_data(values, bucket_goals, labels, tips, highlight)

        # Indicadores del periodo.
        total = st.sum_range(by_day, start, end)
        studied_days = sum(1 for d in st.days_between(start, end) if by_day.get(st.iso(d), 0) >= st.MIN_STREAK_SECONDS)
        self.kpi["total"].setText(st.format_duration(total))
        self.kpi["average"].setText(st.format_duration(total / studied_days) if studied_days else "—")
        history = self.data_manager.get_study_time_by_day("0000-01-01", st.iso(self.today))
        current, best = st.streaks(history, self.today)
        self.kpi["streak"].setText(tr("{current} / {best} días", current=current, best=best))
        self.kpi["done"].setText(str(len(self.data_manager.get_completed_entries(st.iso(start), st.iso(end), course))))
        met, planned = st.goal_compliance(by_day, goals, start, end, self.today)
        self.kpi["goals"].setText(tr("{met} de {planned}", met=met, planned=planned) if planned else "—")

        entries = self.data_manager.get_study_entries(st.iso(start), st.iso(end), course)
        rows = [(name, seconds) for name, _, seconds in st.course_breakdown(entries)]
        self.course_bars.set_data(rows, tr("Sin tiempo de estudio en este periodo."))

    # ---------- Planificación

    def _on_goals_changed(self):
        goals = [s.value() for s in self.goal_spins]
        self.data_manager.set_study_goals(goals)
        self._update_week_goal_label()
        self._load_calendar()
        self._load_day_detail()
        self._load_stats()
        self.data_changed.emit()

    def _update_week_goal_label(self):
        total = sum(s.value() for s in self.goal_spins) * 60
        self.lbl_week_goal.setText(tr("Total semanal: <b>{time}</b>", time=st.format_duration(total)) if total
                                   else tr("Sin metas: el calendario colorea los días respecto a 1 hora."))

    def _load_plan(self):
        self._update_week_goal_label()
        selected = self._selected_plan_path()
        targets = self.data_manager.get_course_targets()
        recent_start = st.iso(self.today - datetime.timedelta(days=st.PACE_DAYS - 1))
        self.plan_table.setRowCount(0)
        for c in self.courses:
            row = self.plan_table.rowCount()
            self.plan_table.insertRow(row)
            name_item = QTableWidgetItem(c["name"])
            name_item.setData(Qt.ItemDataRole.UserRole, c["path"])
            name_item.setToolTip(c["path"])
            self.plan_table.setItem(row, PLAN_COL_COURSE, name_item)
            total, done = c["total_media"], c["done"]
            pct = round(100 * done / total) if total else 0
            self.plan_table.setItem(row, PLAN_COL_PROGRESS, QTableWidgetItem(f"{done} / {total} ({pct} %)"))

            target = st.parse_day(targets.get(os.path.abspath(c["path"]), ""))
            recent = len(self.data_manager.get_completed_entries(recent_start, st.iso(self.today), c["path"]))
            pace_text = tr("{n} al día", n=_number(recent / st.PACE_DAYS))
            cells = ["—", "—", pace_text, ""]
            color = None
            if target:
                plan = st.target_plan(total, done, target, self.today, recent)
                cells[0] = locale().toString(qdate(target), QLocale.FormatType.ShortFormat)
                status = plan["status"]
                if status == "done":
                    cells[3], color = tr("✔ Terminado"), COMPLETED_GREEN
                elif status == "overdue":
                    cells[3], color = tr("Fecha pasada ({n} pendientes)", n=plan["remaining"]), "#d64545"
                else:
                    cells[1] = tr("{n} al día ({days} días)", n=_number(plan["per_day"]), days=plan["days_left"])
                    if status == "on_track":
                        cells[3], color = tr("✔ Vas bien"), COMPLETED_GREEN
                    else:
                        cells[3], color = tr("⚠ Vas atrasado"), GOAL_COLOR
                if plan["finish"] and status in ("on_track", "behind"):
                    cells[3] += "  " + tr("(a tu ritmo: {date})",
                                          date=locale().toString(qdate(plan["finish"]), QLocale.FormatType.ShortFormat))
            for col, text in zip((PLAN_COL_TARGET, PLAN_COL_NEED, PLAN_COL_PACE, PLAN_COL_STATUS), cells):
                item = QTableWidgetItem(text)
                if col == PLAN_COL_STATUS and color:
                    item.setForeground(QBrush(QColor(color)))
                self.plan_table.setItem(row, col, item)
            if c["path"] == selected:
                self.plan_table.selectRow(row)
        self._update_plan_buttons()

    def _selected_plan_path(self) -> str:
        rows = self.plan_table.selectionModel().selectedRows() if self.plan_table.selectionModel() else []
        if not rows:
            return ""
        return self.plan_table.item(rows[0].row(), PLAN_COL_COURSE).data(Qt.ItemDataRole.UserRole) or ""

    def _update_plan_buttons(self):
        path = self._selected_plan_path()
        self.btn_set_target.setEnabled(bool(path))
        self.btn_clear_target.setEnabled(bool(path) and os.path.abspath(path) in self.data_manager.get_course_targets())

    def _set_target(self):
        path = self._selected_plan_path()
        if not path:
            return
        name = next((c["name"] for c in self.courses if c["path"] == path), path)
        current = st.parse_day(self.data_manager.get_course_targets().get(os.path.abspath(path), ""))
        initial = current if current and current >= self.today else self.today + datetime.timedelta(days=30)
        dlg = TargetDateDialog(self, name, initial)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.data_manager.set_course_target(path, dlg.day)
            self._load_plan()

    def _clear_target(self):
        path = self._selected_plan_path()
        if path:
            self.data_manager.set_course_target(path, "")
            self._load_plan()
