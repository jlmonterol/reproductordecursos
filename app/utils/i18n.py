"""
Función: Traducción de la interfaz (español / inglés).

Todos los textos visibles pasan por tr("texto en español"). El texto en español es la
clave: así el código se lee igual que antes y, si a un idioma le falta una traducción,
se muestra el texto original en lugar de una clave vacía.

Los catálogos están en assets/i18n/<idioma>.json ({"texto en español": "traducción"}).
El idioma se elige en Opciones y se aplica al reiniciar la aplicación.
Para regenerar/comprobar los catálogos: python tools/i18n_extract.py

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import json
import logging
from typing import Dict

from app.utils.paths import resource_path

log = logging.getLogger(__name__)

# Idiomas disponibles: código -> nombre que se muestra en Opciones (cada uno en su idioma).
LANGUAGES = {"es": "Español", "en": "English"}
DEFAULT_LANGUAGE = "es"

_current_language = DEFAULT_LANGUAGE
_catalog: Dict[str, str] = {}


def catalog_path(language: str) -> str:
    return resource_path(os.path.join("assets", "i18n", f"{language}.json"))


# =================================================
# FUNCIÓN SET_LANGUAGE (CARGAR CATÁLOGO)
# =================================================

# Se llama una vez al arrancar (main.py), antes de crear cualquier ventana.

def set_language(language: str) -> str:
    global _current_language, _catalog
    if language not in LANGUAGES:
        language = DEFAULT_LANGUAGE
    _current_language = language
    _catalog = {}
    if language != DEFAULT_LANGUAGE:
        try:
            with open(catalog_path(language), "r", encoding="utf-8") as f:
                data = json.load(f)
            # Las traducciones vacías se ignoran (se mostrará el texto original).
            _catalog = {k: v for k, v in data.items() if isinstance(v, str) and v}
        except (OSError, ValueError) as e:
            log.warning("No se pudo cargar el catálogo de idioma '%s': %s", language, e)
    return language


def current_language() -> str:
    return _current_language


# =================================================
# FUNCIÓN TR (TRADUCIR)
# =================================================

# tr("Se encontraron {n} cursos", n=3) -> "3 courses found" (en inglés) / "Se encontraron 3 cursos" (en español).

def tr(text: str, /, **kwargs) -> str:  # "/": así se puede usar {text} como variable del texto.
    translated = _catalog.get(text, text)
    if kwargs:
        try:
            return translated.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text.format(**kwargs)
    return translated
