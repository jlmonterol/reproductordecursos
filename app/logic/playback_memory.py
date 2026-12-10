"""
Función: Reglas para "continuar donde lo dejé" y para marcar como visto automáticamente.

Sin interfaz (se prueban solas): qué posición merece guardarse, cuándo preguntar si se
continúa un vídeo/audio empezado y cuándo darlo por visto al avanzar la reproducción.

"""

# =================================================
# CONSTANTES
# =================================================

# Por debajo de esto no se ofrece continuar (apenas se había empezado).
MIN_RESUME_MS = 10_000
# Si quedaba menos de esto (o se pasó del 95 %), se considera terminado y se empieza desde el principio.
END_MARGIN_MS = 15_000
END_RATIO = 0.95

# Qué hacer al abrir un vídeo/audio empezado (ajuste "resume_mode" de Opciones).
RESUME_ASK, RESUME_ALWAYS, RESUME_NEVER = "ask", "always", "never"
RESUME_MODES = (RESUME_ASK, RESUME_ALWAYS, RESUME_NEVER)

# Marcar como visto automáticamente al llegar a este porcentaje (ajustable en Opciones).
DEFAULT_AUTO_COMPLETE_PERCENT = 90


# =================================================
# FUNCIONES
# =================================================

# Posición que se guarda para un medio: 0 si apenas se empezó o si ya estaba prácticamente terminado.
def position_to_save(position_ms: int, length_ms: int) -> int:
    if position_ms is None or position_ms < MIN_RESUME_MS:
        return 0
    if length_ms and length_ms > 0:
        if position_ms >= length_ms - END_MARGIN_MS or position_ms / length_ms >= END_RATIO:
            return 0
    return int(position_ms)


# True si al abrir un medio con esa posición guardada hay algo que continuar.
def can_resume(saved_ms: int) -> bool:
    return bool(saved_ms) and saved_ms >= MIN_RESUME_MS


# True si la reproducción ya llegó al porcentaje para darlo por visto.
def reached_auto_complete(position_ms: int, length_ms: int, percent: int) -> bool:
    if not length_ms or length_ms <= 0 or position_ms is None or position_ms < 0:
        return False
    return position_ms / length_ms * 100 >= max(1, min(100, percent))
