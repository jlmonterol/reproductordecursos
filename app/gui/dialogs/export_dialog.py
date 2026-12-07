"""
Función: Ventana para exportar los apuntes.

Permite elegir el alcance (solo el audio/vídeo actual, todo el curso o todos los
cursos) y el formato: CSV (texto limpio, se abre bien en Excel), HTML o Markdown
(estos dos conservan el formato y los enlaces).

"""

# =================================================
# IMPORTACIONES NECESARIAS
# =================================================

import os
import csv
import html
import datetime

from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QGroupBox,
                             QRadioButton, QPushButton, QFileDialog, QMessageBox)
from PyQt6.QtCore import Qt
from app.data.data_manager import DataManager
from app.utils.helpers import safe_relpath, clean_title_text
from app.utils.notes_format import (note_to_plain_text, note_to_markdown,
                                    note_to_html_fragment, is_note_empty)

# Formatos disponibles: clave -> (texto del filtro del diálogo de guardado, extensión).
EXPORT_FORMATS = {
    "csv": ("CSV - Excel (*.csv)", ".csv"),
    "html": ("Página web (*.html)", ".html"),
    "md": ("Markdown (*.md)", ".md"),
}

# =================================================
# CLASE EXPORTNOTESDIALOG (EXPORTACIÓN)
# =================================================

# Diálogo que permite al usuario elegir el alcance y el formato de la exportación de sus apuntes:

# Alcance: 1. Solo el vídeo actual. 2. Todo el curso actual. 3. Todos los cursos (Global).
# Formato: CSV, HTML o Markdown.

class ExportNotesDialog(QDialog):

    # =================================================
    # CONSTRUCTOR (__INIT__)
    # =================================================

    def __init__(self, parent, data_manager: DataManager, current_course_path: str, current_video_path=None):
        super().__init__(parent)
        self.data_manager = data_manager
        self.course_path = current_course_path
        self.video_path = current_video_path
        self.dark_mode = (self.data_manager.get_theme() == "dark")
        self.setup_ui()

    # =================================================
    # CONFIGURACIÓN DE INTERFAZ (SETUP_UI)
    # =================================================

    def setup_ui(self):
        self.setWindowTitle("Exportación de apuntes")
        self.resize(460, 280)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        layout = QVBoxLayout(self)

        # --- Alcance --- #
        scope_box = QGroupBox("¿Qué apuntes desea exportar?")
        scope_layout = QVBoxLayout(scope_box)
        self.rb_current = QRadioButton("Únicamente los apuntes del presente audio/vídeo.")
        self.rb_course = QRadioButton("Todos los apuntes del presente curso.")
        self.rb_all = QRadioButton("Todos los apuntes del aplicativo (Global).")

        if self.video_path:
            self.rb_current.setChecked(True)
        else:
            self.rb_current.setEnabled(False)
            self.rb_course.setChecked(True)

        if not self.course_path:
            self.rb_course.setEnabled(False)
            self.rb_all.setChecked(True)

        for rb in (self.rb_current, self.rb_course, self.rb_all):
            scope_layout.addWidget(rb)
        layout.addWidget(scope_box)

        # --- Formato --- #
        format_box = QGroupBox("Formato del archivo")
        format_layout = QVBoxLayout(format_box)
        self.rb_csv = QRadioButton("CSV: texto sin formato, para abrir en Excel u hojas de cálculo.")
        self.rb_html = QRadioButton("HTML: conserva negritas, colores, listas y enlaces (se abre en el navegador).")
        self.rb_md = QRadioButton("Markdown: conserva el formato básico y los enlaces (Obsidian, Notion, GitHub...).")
        self.rb_csv.setChecked(True)
        for rb in (self.rb_csv, self.rb_html, self.rb_md):
            format_layout.addWidget(rb)
        layout.addWidget(format_box)
        layout.addStretch()

        # --- Botones centrados --- #
        btn_layout = QHBoxLayout()
        btn_export = QPushButton("Exportar")
        btn_export.clicked.connect(self.export_action)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)

        btn_layout.addStretch()
        btn_layout.addWidget(btn_export)
        btn_layout.addWidget(btn_cancel)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)
        self.apply_styles()

    # =================================================
    # APLICAR ESTILOS (APPLY_STYLES)
    # =================================================

    def apply_styles(self):
        if self.dark_mode:
            self.setStyleSheet("""
                QDialog { background-color: #353535; color: white; }
                QLabel, QRadioButton, QGroupBox { color: white; }
                QPushButton { background-color: #444; color: white; border: 1px solid #666; padding: 5px; }
            """)

    # =================================================
    # RECOPILAR APUNTES (_COLLECT_ROWS)
    # =================================================

    # Devuelve una lista de filas {course, chapter, file, note}, ordenada por curso, capítulo y archivo.
    # 'note' es el apunte tal como está guardado (HTML o texto plano antiguo).

    def _collect_rows(self):
        sources = []  # (ruta_curso, {ruta_relativa: apunte})

        if self.rb_current.isChecked() and self.video_path:
            rel = safe_relpath(self.video_path, self.course_path)
            note = self.data_manager.get_notes(self.course_path, rel)
            sources.append((self.course_path, {rel: note}))
        elif self.rb_course.isChecked():
            sources.append((self.course_path, self.data_manager.get_course_notes(self.course_path)))
        else:
            sources.extend(self.data_manager.get_all_notes().items())

        rows = []
        for course_path, notes in sources:
            course_name = os.path.basename(os.path.normpath(course_path))
            for rel, note in notes.items():
                if is_note_empty(note):
                    continue
                chapter_dir = os.path.dirname(rel)
                rows.append({
                    "course": course_name,
                    "chapter": clean_title_text(os.path.basename(chapter_dir)) if chapter_dir else "",
                    "file": clean_title_text(os.path.splitext(os.path.basename(rel))[0]),
                    "sort_key": (course_name.lower(), rel.lower()),
                    "note": note,
                })
        rows.sort(key=lambda r: r["sort_key"])
        return rows

    # =================================================
    # LÓGICA DE EXPORTACIÓN (EXPORT_ACTION)
    # =================================================

    # Recopila los datos según la opción seleccionada, abre un cuadro de diálogo para guardar archivo y escribe el formato elegido.

    def export_action(self):
        rows = self._collect_rows()
        if not rows:
            QMessageBox.information(self, "Información", "No hay apuntes para exportar.")
            return

        fmt = "html" if self.rb_html.isChecked() else "md" if self.rb_md.isChecked() else "csv"
        filter_text, ext = EXPORT_FORMATS[fmt]

        default_name = "Apuntes"
        if not self.rb_all.isChecked() and self.course_path:
            default_name = f"Apuntes - {os.path.basename(os.path.normpath(self.course_path))}"
        start_path = os.path.join(self.data_manager.get_last_open_dir(), default_name + ext)

        path, _ = QFileDialog.getSaveFileName(self, "Guardar apuntes", start_path, filter_text)
        if not path:
            return
        if not path.lower().endswith(ext):
            path += ext

        try:
            if fmt == "csv":
                self._write_csv(path, rows)
            elif fmt == "html":
                self._write_html(path, rows)
            else:
                self._write_markdown(path, rows)
            QMessageBox.information(self, "Éxito", "Exportación completada.")
            self.accept()
        except OSError as e:
            QMessageBox.critical(self, "Error", f"Fallo al guardar: {e}")

    # =================================================
    # ESCRITORES POR FORMATO
    # =================================================

    # CSV con BOM (utf-8-sig) para que Excel en Windows muestre bien las tildes y la ñ. Separador ';' (el que usa Excel con configuración regional en español).
    def _write_csv(self, path, rows):
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(["Curso", "Capítulo", "Archivo", "Apuntes"])
            for r in rows:
                writer.writerow([r["course"], r["chapter"], r["file"], note_to_plain_text(r["note"])])

    def _write_html(self, path, rows):
        parts = []
        last_course, last_chapter = None, None
        for r in rows:
            if r["course"] != last_course:
                parts.append(f"<h1>{html.escape(r['course'])}</h1>")
                last_course, last_chapter = r["course"], None
            if r["chapter"] and r["chapter"] != last_chapter:
                parts.append(f"<h2>{html.escape(r['chapter'])}</h2>")
                last_chapter = r["chapter"]
            parts.append(f"<h3>{html.escape(r['file'])}</h3>")
            parts.append(f'<div class="nota">{note_to_html_fragment(r["note"])}</div>')

        date_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        document = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Apuntes - Reproductor de Cursos</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; max-width: 900px; margin: 2em auto; padding: 0 1em; line-height: 1.5; }}
  h1 {{ border-bottom: 2px solid #3a8ee6; padding-bottom: .2em; }}
  h2 {{ color: #3a8ee6; margin-top: 1.6em; }}
  h3 {{ margin-bottom: .3em; }}
  .nota {{ border-left: 3px solid #ccc; padding-left: 1em; margin-bottom: 1.2em; }}
  .pie {{ color: #888; font-size: .85em; margin-top: 3em; }}
</style>
</head>
<body>
{chr(10).join(parts)}
<p class="pie">Exportado el {date_str} desde el Reproductor de Cursos.</p>
</body>
</html>
"""
        with open(path, 'w', encoding='utf-8') as f:
            f.write(document)

    def _write_markdown(self, path, rows):
        lines = []
        last_course, last_chapter = None, None
        for r in rows:
            if r["course"] != last_course:
                lines.append(f"# {r['course']}\n")
                last_course, last_chapter = r["course"], None
            if r["chapter"] and r["chapter"] != last_chapter:
                lines.append(f"## {r['chapter']}\n")
                last_chapter = r["chapter"]
            lines.append(f"### {r['file']}\n")
            lines.append(note_to_markdown(r["note"]) + "\n")

        with open(path, 'w', encoding='utf-8') as f:
            f.write("\n".join(lines))
