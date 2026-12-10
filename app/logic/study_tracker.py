"""
Función: Mide el tiempo real de estudio (reproducción) de cada vídeo/audio y lo guarda por día.

Es la base del futuro calendario de estudio: la ventana principal le avisa cuando cambia el medio
o cuando se reproduce/pausa, y cada cierto tiempo llama a flush() para guardar lo acumulado
(así, si la aplicación se cierra de golpe, como mucho se pierden unos segundos).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import time
from typing import Callable, Optional, Tuple

# =================================================
# CLASE STUDYTRACKER
# =================================================

class StudyTracker:

    # Nunca se suman más de estos segundos de una vez (protege contra suspensiones del equipo o relojes que saltan).
    MAX_STEP_SECONDS = 120.0
    # Por debajo de esto no se escribe en la base de datos (se acumula para la siguiente vez).
    MIN_SAVE_SECONDS = 1.0

    # 'save' recibe (ruta_del_curso, ruta_relativa, segundos); normalmente DataManager.add_study_time.
    def __init__(self, save: Callable[[str, str, float], None], clock: Callable[[], float] = time.monotonic):
        self._save = save
        self._clock = clock
        self._key: Optional[Tuple[str, str]] = None
        self._since: Optional[float] = None   # Momento en que empezó la reproducción actual (None = pausado).
        self._pending = 0.0                    # Segundos medidos que aún no se han guardado.

    def _accumulate(self, now: float):
        if self._since is not None:
            self._pending += min(max(now - self._since, 0.0), self.MAX_STEP_SECONDS)
            self._since = now

    # Cambia el medio que se está midiendo (guarda antes lo del anterior). Sin curso o sin archivo, no se mide nada.
    def set_media(self, course_path: str, rel_path: str):
        self.flush(force=True)
        playing = self._since is not None
        self._key = (course_path, rel_path) if course_path and rel_path else None
        self._since = self._clock() if playing else None

    def set_playing(self, playing: bool):
        now = self._clock()
        if playing:
            if self._since is None:
                self._since = now
        else:
            self._accumulate(now)
            self._since = None

    # Olvida el medio y lo pendiente sin guardarlo (tras importar una copia, los datos viejos no deben escribirse).
    def discard(self):
        self._key = None
        self._since = None
        self._pending = 0.0

    # Guarda lo acumulado. 'force' guarda aunque sea menos de MIN_SAVE_SECONDS (al cambiar de medio o cerrar).
    def flush(self, force: bool = False):
        self._accumulate(self._clock())
        if self._key is None:
            self._pending = 0.0
            return
        if self._pending >= self.MIN_SAVE_SECONDS or (force and self._pending > 0):
            seconds, self._pending = self._pending, 0.0
            self._save(self._key[0], self._key[1], seconds)
