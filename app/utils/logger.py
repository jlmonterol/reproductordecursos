"""
Función: Configuración del registro de mensajes (logging).

Sustituye los print() repartidos por el código. Los mensajes se muestran en la
consola y se guardan en 'reproductor.log' (junto al archivo de datos del usuario),
lo que permite pedir ese archivo cuando alguien reporta un error.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import logging
from logging.handlers import RotatingFileHandler

LOG_FILE_NAME = "reproductor.log"

# =================================================
# FUNCIÓN SETUP_LOGGING
# =================================================

# Configura el registro una sola vez. El archivo rota al llegar a 1 MB (se conservan 2 copias).

def setup_logging(log_dir: str, level: int = logging.INFO) -> None:
    root = logging.getLogger()
    if root.handlers:
        return  # Ya configurado.

    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    root.addHandler(console)

    try:
        os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(os.path.join(log_dir, LOG_FILE_NAME),
                                           maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        file_handler.setFormatter(fmt)
        root.addHandler(file_handler)
    except OSError as e:
        root.warning("No se pudo crear el archivo de registro en %s: %s", log_dir, e)
