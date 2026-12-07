"""
Función: Cálculos del calendario de estudio (sin interfaz, para poder probarlos).

Periodos (día, semana, mes, trimestre, semestre y año), sus barras para las gráficas,
totales, metas cumplidas, rachas de días seguidos, reparto por curso y el ritmo
necesario para terminar un curso en una fecha objetivo.

Los días se manejan como datetime.date y, en los diccionarios de tiempos, como
texto "AAAA-MM-DD" (igual que en la base de datos).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import math
import datetime
from typing import Dict, Iterable, List, Optional, Tuple

from app.utils.i18n import tr, current_language

Day = datetime.date

# Periodos de las estadísticas, en orden.
PERIODS = ("day", "week", "month", "quarter", "semester", "year")

# Un día cuenta para la racha si se estudió al menos este tiempo.
MIN_STREAK_SECONDS = 60

# Días que se miran hacia atrás para calcular el ritmo actual de un curso.
PACE_DAYS = 14


def iso(day: Day) -> str:
    return day.isoformat()


def parse_day(text: str) -> Optional[Day]:
    try:
        return datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def days_between(start: Day, end: Day) -> Iterable[Day]:
    for n in range((end - start).days + 1):
        yield start + datetime.timedelta(days=n)


# =================================================
# PERIODOS
# =================================================

def _month_end(year: int, month: int) -> Day:
    first_next = Day(year + month // 12, month % 12 + 1, 1)
    return first_next - datetime.timedelta(days=1)


# Primer y último día del periodo que contiene 'ref'. La semana empieza el lunes.
def period_range(kind: str, ref: Day) -> Tuple[Day, Day]:
    if kind == "day":
        return ref, ref
    if kind == "week":
        start = ref - datetime.timedelta(days=ref.weekday())
        return start, start + datetime.timedelta(days=6)
    if kind == "month":
        return ref.replace(day=1), _month_end(ref.year, ref.month)
    if kind in ("quarter", "semester"):
        size = 3 if kind == "quarter" else 6
        first_month = (ref.month - 1) // size * size + 1
        return Day(ref.year, first_month, 1), _month_end(ref.year, first_month + size - 1)
    if kind == "year":
        return Day(ref.year, 1, 1), Day(ref.year, 12, 31)
    raise ValueError(kind)


# Devuelve un día del periodo situado 'steps' periodos antes (negativo) o después (positivo).
def shift_period(kind: str, ref: Day, steps: int) -> Day:
    if kind == "day":
        return ref + datetime.timedelta(days=steps)
    if kind == "week":
        return ref + datetime.timedelta(weeks=steps)
    months = {"month": 1, "quarter": 3, "semester": 6, "year": 12}[kind] * steps
    index = ref.year * 12 + ref.month - 1 + months
    return Day(index // 12, index % 12 + 1, 1)


# Tramos de la gráfica de barras de un periodo: [(inicio, fin), ...].
# Semana y mes: un tramo por día. Trimestre: por semana. Semestre y año: por mes.
# El día se muestra dentro de su semana (así se ve en contexto).
def period_buckets(kind: str, ref: Day) -> List[Tuple[Day, Day]]:
    start, end = period_range("week" if kind == "day" else kind, ref)
    if kind in ("day", "week", "month"):
        return [(d, d) for d in days_between(start, end)]
    if kind == "quarter":
        buckets = []
        cursor = start
        while cursor <= end:
            week_end = min(cursor + datetime.timedelta(days=6 - cursor.weekday()), end)
            buckets.append((cursor, week_end))
            cursor = week_end + datetime.timedelta(days=1)
        return buckets
    buckets = []
    cursor = start
    while cursor <= end:
        month_end = _month_end(cursor.year, cursor.month)
        buckets.append((cursor, month_end))
        cursor = month_end + datetime.timedelta(days=1)
    return buckets


# =================================================
# TOTALES, METAS Y RACHAS
# =================================================

def sum_range(by_day: Dict[str, float], start: Day, end: Day) -> float:
    a, b = iso(start), iso(end)
    return sum(s for d, s in by_day.items() if a <= d <= b)


# Meta (en segundos) de un día según los minutos por día de la semana (lunes..domingo).
def goal_for_day(goals: List[int], day: Day) -> float:
    return (goals[day.weekday()] if goals else 0) * 60.0


def goal_for_range(goals: List[int], start: Day, end: Day) -> float:
    return sum(goal_for_day(goals, d) for d in days_between(start, end))


# Días con meta y cuántos se cumplieron, entre 'start' y 'end' (sin contar días futuros).
def goal_compliance(by_day: Dict[str, float], goals: List[int], start: Day, end: Day, today: Day) -> Tuple[int, int]:
    met = planned = 0
    for d in days_between(start, min(end, today)):
        goal = goal_for_day(goals, d)
        if goal > 0:
            planned += 1
            if by_day.get(iso(d), 0) >= goal:
                met += 1
    return met, planned


# Racha actual y mejor racha (días seguidos estudiando). Si hoy aún no se ha estudiado, la racha de ayer sigue viva.
def streaks(by_day: Dict[str, float], today: Day) -> Tuple[int, int]:
    studied = sorted(d for d in (parse_day(k) for k, s in by_day.items() if s >= MIN_STREAK_SECONDS) if d and d <= today)
    best = run = 0
    previous = None
    for d in studied:
        run = run + 1 if previous and (d - previous).days == 1 else 1
        best = max(best, run)
        previous = d
    current = 0
    cursor = today if iso(today) in {iso(d) for d in studied} else today - datetime.timedelta(days=1)
    studied_set = set(studied)
    while cursor in studied_set:
        current += 1
        cursor -= datetime.timedelta(days=1)
    return current, best


# Tiempo por curso, de mayor a menor: [(nombre, ruta, segundos)]. El tiempo manual sin curso va como "General".
def course_breakdown(entries: List[dict]) -> List[Tuple[str, str, float]]:
    totals: Dict[str, List] = {}
    for e in entries:
        key = e.get("course_path") or ""
        name = e.get("course_name") or (tr("General") if not key else key)
        totals.setdefault(key, [name, key, 0.0])[2] += e["seconds"]
    return sorted((tuple(v) for v in totals.values()), key=lambda t: -t[2])


# =================================================
# FECHA OBJETIVO DE UN CURSO
# =================================================

# Ritmo necesario para acabar un curso en 'target' y si el ritmo actual (vistos en los últimos PACE_DAYS días) alcanza.
# status: "done" (terminado), "overdue" (fecha pasada), "on_track" (vas bien), "behind" (vas atrasado).
def target_plan(total: int, done: int, target: Day, today: Day, recent_done: int) -> dict:
    remaining = max(0, total - done)
    days_left = (target - today).days + 1      # Hoy también cuenta.
    pace = recent_done / PACE_DAYS
    plan = {"remaining": remaining, "days_left": max(0, days_left), "per_day": 0.0, "pace": pace, "finish": None}
    if pace > 0 and remaining:
        plan["finish"] = today + datetime.timedelta(days=math.ceil(remaining / pace) - 1)
    if remaining == 0:
        plan["status"] = "done"
    elif days_left <= 0:
        plan["status"] = "overdue"
    else:
        plan["per_day"] = remaining / days_left
        plan["status"] = "on_track" if pace >= plan["per_day"] else "behind"
    return plan


# =================================================
# FORMATO
# =================================================

# Duración legible: "1 h 05 min", "2 h", "45 min", "30 s".
def format_duration(seconds: float) -> str:
    seconds = int(round(seconds or 0))
    if seconds < 60:
        return tr("{n} s", n=seconds)
    minutes = seconds // 60
    if minutes < 60:
        return tr("{n} min", n=minutes)
    if minutes % 60 == 0:
        return tr("{h} h", h=minutes // 60)
    return tr("{h} h {m:02d} min", h=minutes // 60, m=minutes % 60)


# Duración corta para los ejes de las gráficas: "45m", "2h", "1,5h".
def format_axis(seconds: float) -> str:
    if seconds < 3600:
        return tr("{n}m", n=int(round(seconds / 60)))
    hours = seconds / 3600
    text = f"{hours:.1f}".rstrip("0").rstrip(".") if hours < 10 else str(int(round(hours)))
    if current_language() == "es":
        text = text.replace(".", ",")
    return tr("{n}h", n=text)
