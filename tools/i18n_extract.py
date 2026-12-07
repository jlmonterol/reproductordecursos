"""
Función: Extrae los textos traducibles del código y actualiza los catálogos de idioma.

Recorre app/ y main.py buscando llamadas tr("texto en español") (con el módulo 'ast', así que
no le afectan comillas, saltos de línea ni concatenaciones) y además las constantes que se
traducen al mostrarse (sugerencias de temática, colores del editor, formatos de exportación...).

    python tools/i18n_extract.py          -> actualiza assets/i18n/es.json y en.json
    python tools/i18n_extract.py --check  -> solo comprueba; termina con error si falta alguna traducción

- es.json es la identidad (texto -> mismo texto): sirve de referencia de todas las claves.
- en.json conserva las traducciones existentes, añade las claves nuevas vacías ("") y quita las que ya no se usan.
  Una traducción vacía se muestra en español, así que la aplicación nunca se queda sin texto.

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
I18N_DIR = ROOT / "assets" / "i18n"
SOURCES = [ROOT / "app", ROOT / "main.py"]
TARGET_LANGUAGES = ["en"]

# Constantes cuyo texto se traduce al mostrarse con tr(variable).
# Para tuplas (nombre, valor) o diccionarios de tuplas se toma el primer elemento de texto.
TRANSLATED_CONSTANTS = {"SUBJECT_SUGGESTIONS", "TEXT_COLORS", "HIGHLIGHT_COLORS", "EXPORT_FORMATS",
                        "NO_DESCRIPTION", "PUBLISH_DATE", "PERIOD_NAMES"}


# =================================================
# EXTRACCIÓN
# =================================================

def _first_text(node):
    """Primer texto de una constante, tupla o lista (para ("Rojo", "#d32f2f") devuelve "Rojo")."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, (ast.Tuple, ast.List)) and node.elts:
        return _first_text(node.elts[0])
    return None


def _constant_texts(value):
    if isinstance(value, ast.Constant):
        yield _first_text(value)
    elif isinstance(value, (ast.List, ast.Tuple)):
        for elt in value.elts:
            yield _first_text(elt)
    elif isinstance(value, ast.Dict):
        for v in value.values:
            yield _first_text(v)


def extract_keys():
    keys = {}  # dict para conservar el orden de aparición
    files = []
    for src in SOURCES:
        files.extend(sorted(src.rglob("*.py")) if src.is_dir() else [src])

    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                keys.setdefault(node.args[0].value, path.relative_to(ROOT).as_posix())
            elif isinstance(node, ast.Assign):
                names = {t.id for t in node.targets if isinstance(t, ast.Name)}
                if names & TRANSLATED_CONSTANTS:
                    for text in _constant_texts(node.value):
                        if text:
                            keys.setdefault(text, path.relative_to(ROOT).as_posix())
    return keys


# =================================================
# ACTUALIZACIÓN DE CATÁLOGOS
# =================================================

def _load(path):
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main(check_only=False):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # La consola de Windows (cp1252) no admite todos los caracteres.
    keys = extract_keys()
    print(f"{len(keys)} textos traducibles encontrados.")
    ok = True

    if not check_only:
        _save(I18N_DIR / "es.json", {k: k for k in keys})

    for lang in TARGET_LANGUAGES:
        path = I18N_DIR / f"{lang}.json"
        old = _load(path)
        new = {k: old.get(k, "") for k in keys}
        missing = [k for k, v in new.items() if not v]
        obsolete = [k for k in old if k not in keys]

        for k in missing:
            print(f"  [{lang}] FALTA: {k!r}  ({keys[k]})")
        for k in obsolete:
            print(f"  [{lang}] obsoleta: {k!r}")
        print(f"[{lang}] {len(new) - len(missing)}/{len(new)} traducidos, "
              f"{len(missing)} sin traducir, {len(obsolete)} obsoletos.")

        if missing or (check_only and obsolete):
            ok = False
        if not check_only:
            _save(path, new)

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(check_only="--check" in sys.argv))
