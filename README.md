# 🎓 Reproductor de Cursos

> Aplicación de escritorio para estudiar cursos en vídeo o audio de **cualquier temática** (programación, diseño, animación, idiomas, música, ciencias…), con apuntes, ejercicios, cuestionarios, calendario de estudio y temporizador Pomodoro. Funciona en **Windows** y **Linux**.

**Versión 2.8.1** · 22 de diciembre de 2026 · Autor: Jose Luis Montero Laguado

📖 **Manual de uso:** [español](manual/manual_es.html) · [English](manual/manual_en.html) (descarga el archivo y ábrelo en el navegador)

## 📄 Descripción

El **Reproductor de Cursos** es una aplicación de escritorio desarrollada en Python que mejora la experiencia de aprendizaje autodidacta. A diferencia de un reproductor convencional, reúne todo lo necesario para estudiar sin salir de ella: el curso organizado por capítulos, los apuntes de cada vídeo, los ejercicios y prácticas, las evaluaciones y el seguimiento del tiempo de estudio.

Nació para los cursos de programación, pero cada curso puede tener su propia temática y su propia aplicación de prácticas (VS Code, Blender, Photoshop, Krita, Inkscape, Acrobat…).

## ✨ Características principales

### 📺 Reproducción
* Motor de **[VLC](https://www.videolan.org/vlc/)**: vídeo (`.mp4`, `.mkv`, `.avi`, `.wmv`) y audio (`.mp3`, `.m4a`, `.oga`, `.wav`).
* Control de velocidad, repetición, reproducción continua, pantalla completa real y panel lateral ocultable.
* **Continuar donde lo dejé**: recuerda la posición de cada vídeo y lo marca como visto automáticamente.
* Barras de progreso por curso y por capítulo.

### 📚 Biblioteca de cursos
* Escanea una o varias carpetas raíz y muestra todos los cursos con su imagen, descripción (`info.txt`) y progreso.
* **Configuración propia de cada curso**: temática (Animación, Ciencias, Diseño gráfico, Fotografía, Gestión, Humanidades, Idiomas, Modelado 3D, Música, Ofimática, Programación, Sistemas operativos, Terminal, Vídeo y edición, u otra que escribas), aplicación de prácticas y carpetas de ejercicios.
* Admite distintas organizaciones de curso: capítulos en carpetas, todos los vídeos en la raíz con una sola carpeta de ejercicios, o tests en una carpeta común.
* **Reescanear** actualiza también los cursos añadidos sueltos.
* Colecciones de audios agrupadas por año.

### 📝 Apuntes
* Editor de texto enriquecido por vídeo/audio: negrita, cursiva, subrayado, colores, resaltado, viñetas, enumeración, enlaces y **marcas de tiempo** que llevan al momento exacto del vídeo.
* Guardado automático configurable y protección contra borrados accidentales.
* **Versiones anteriores** de cada apunte, con opción de restaurarlas.
* Exportación a **HTML**, **Markdown** o **CSV (Excel)**: del vídeo actual, del curso o de todos los cursos.

### 🛠️ Ejercicios y prácticas
* Copia los ejercicios de un capítulo a tu carpeta de trabajo y los abre con la aplicación del curso.
* **Buscar aplicación**: elige entre las aplicaciones instaladas (menú Inicio de Windows o menú del escritorio en Linux), con nombre e icono, y **aplicaciones sugeridas** según los tipos de archivo del curso.
* **"¿Cómo quieres abrir…?"** para los archivos relacionados de cada capítulo: con la aplicación del curso o con la habitual del equipo, con opción de recordar la elección por extensión.

### ✅ Cuestionarios/Evaluaciones
* Exámenes en archivos `.test` (JSON) con validación de respuestas, sonidos de acierto y error y resultado final.
* Todos los tests de un curso se agrupan en "Cuestionarios/Evaluaciones".

### 📅 Estudio
* Registro del tiempo real de estudio por día.
* Ventana **Estudio**: calendario coloreado según lo estudiado, estadísticas por día, semana, mes, trimestre, semestre y año, y planificación.
* **Temporizador Pomodoro** configurable (estudio, descanso y ciclos).

### 🔎 Búsqueda
* Busca en nombres de vídeos y secciones, apuntes y descripciones: en el vídeo actual, en el curso abierto o en toda la biblioteca.

### ⚙️ General
* Interfaz en **español** e **inglés**.
* Tema **claro** y **oscuro**.
* **Copia de seguridad** (`.rcbackup`) para trasladar los datos a otro equipo.
* Datos guardados en SQLite, con migración automática desde versiones anteriores.

## 🛠️ Tecnologías utilizadas

* **[Python 3.14](https://www.python.org/):** lenguaje base.
* **[PyQt6](https://pypi.org/project/PyQt6/):** interfaz gráfica (Qt 6).
* **[python-vlc](https://pypi.org/project/python-vlc/) y [VLC](https://www.videolan.org/vlc/):** reproducción de vídeo y audio con libVLC.
* **SQLite (`sqlite3`):** almacenamiento de progreso, apuntes y estadísticas.
* **`ctypes`:** acceso a la API de Windows (menú Inicio, asociaciones de archivos).
* **[PyInstaller](https://pyinstaller.org/):** ejecutables de un solo archivo para Windows y Linux.
* **[Claude Code](https://claude.com/claude-code) (modelo Claude Opus 5.5) de [Anthropic](https://www.anthropic.com/):** asistente de desarrollo con inteligencia artificial utilizado en la programación, las pruebas, la adaptación a Linux y la documentación del proyecto.

## 🚀 Ejecutar desde el código fuente (Windows)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

En Windows, VLC se toma de la carpeta `vlc/` del proyecto, que no se incluye en el repositorio: copia ahí `libvlc.dll`, `libvlccore.dll` y las carpetas `plugins` y `locale` de una instalación de VLC de 64 bits.

Los datos del usuario se guardan en `%LOCALAPPDATA%\JLMLSoft`.

## 🪟 Generar el ejecutable de Windows

Con el entorno virtual activado y las dependencias de `requirements.txt` instaladas:

```powershell
pyinstaller --clean --noconfirm --distpath dist --workpath build/windows ReproductorCursos-windows.spec
```

El ejecutable queda en `dist/ReproductorCursos2.exe` e incluye VLC: no hace falta instalar nada más.

## 🐧 Ejecutar en Linux (Zorin OS 18 / Ubuntu 24.04 o superior)

La carpeta `vlc/` del proyecto solo contiene las DLL de Windows; en Linux se usa el VLC del sistema.

1. Instalar las dependencias del sistema (VLC, la biblioteca que necesita Qt 6 para X11 y el soporte de entornos virtuales):

   ```bash
   sudo apt install vlc libxcb-cursor0 python3-venv python3-pip
   ```

2. Crear un entorno virtual **propio de Linux** e instalar los paquetes. La carpeta `.venv` es la de Windows y no sirve en Linux; si el proyecto está en un disco compartido con Windows, no la borres y usa `.venv-linux`:

   ```bash
   cd ReproductorCursos/PyQt6
   python3 -m venv .venv-linux
   source .venv-linux/bin/activate
   pip install -r requirements.txt
   ```

3. Ejecutar (con el entorno activado):

   ```bash
   python main.py
   ```

**CachyOS / Arch / Manjaro:** el paso 1 es distinto (no existe `apt`, y el paquete `vlc` ya no incluye todos los plugins; sin `vlc-plugins-all` el vídeo puede quedarse en negro). Python ya trae `venv`:

```bash
sudo pacman -S --needed vlc vlc-plugins-all xcb-util-cursor python
```

Los pasos 2 y 3 son iguales.

Notas:
* Ejecuta siempre con `python main.py`, no haciendo doble clic sobre `main.py` ni con `sh main.py`: el intérprete de órdenes intentaría leer el código Python como un script y mostraría errores como `No se ha encontrado la orden «»`.
* Zorin 18 usa **Wayland** por defecto, donde VLC no puede dibujar el vídeo dentro de la ventana. La aplicación lo detecta y hace que Qt use X11 (XWayland) automáticamente. Para forzar otro modo, define `QT_QPA_PLATFORM` antes de ejecutar.
* Si falta alguna biblioteca o plugin de VLC, al arrancar se muestra en la terminal la orden exacta para instalarla según la distribución (`apt`, `pacman`, `dnf` o `zypper`).
* Los datos del usuario se guardan en `~/JLMLSoft`.

### Generar el ejecutable de Linux

Guía completa, paso a paso: [GENERAR_EJECUTABLE_LINUX.md](packaging/linux/GENERAR_EJECUTABLE_LINUX.md). En resumen, con el entorno virtual activado:

```bash
pip install -r requirements.txt
pyinstaller --clean --noconfirm --distpath dist/linux --workpath build/linux ReproductorCursos-linux.spec
bash packaging/linux/instalar.sh
```

El ejecutable queda en `dist/linux/ReproductorCursos`. El script lo copia a `~/ReproductorDeCursos` junto con su icono y crea el lanzador del menú de aplicaciones. En Linux el icono de un programa lo pone el lanzador `.desktop`, no el archivo. El equipo donde se use necesita tener VLC instalado.

## 🌐 Traducciones

Todos los textos visibles pasan por `tr("texto en español")` y sus traducciones están en `assets/i18n/`. Después de añadir o cambiar textos:

```bash
python tools/i18n_extract.py           # actualiza los catálogos
python tools/i18n_extract.py --check   # comprueba que no falte ninguna traducción
```

## 📂 Estructura del proyecto

```text
reproductordecursos/
├── app/
│   ├── config.py                     # Constantes globales: versión, extensiones admitidas, valores por defecto
│   ├── data/
│   │   └── data_manager.py           # Base de datos SQLite: progreso, apuntes, configuración y estadísticas
│   ├── gui/                          # Interfaz gráfica
│   │   ├── main_window.py            # Ventana principal: conecta paneles, menús y reproductor
│   │   ├── tree_manager.py           # Árbol de capítulos, vídeos y Cuestionarios/Evaluaciones
│   │   ├── exercise_actions.py       # Copiar y abrir ejercicios; "¿Cómo quieres abrir…?"
│   │   ├── styles.py                 # Temas claro y oscuro (QSS)
│   │   ├── app_icon.py               # Icono de la aplicación en Windows y Linux
│   │   ├── dialogs/                  # Ventanas
│   │   │   ├── about_dialog.py           # Acerca de
│   │   │   ├── app_picker_dialog.py      # Buscar aplicación instalada
│   │   │   ├── backup_dialog.py          # Exportar e importar copia de seguridad
│   │   │   ├── course_settings_dialog.py # Configurar curso
│   │   │   ├── export_dialog.py          # Exportar apuntes (HTML, Markdown, CSV)
│   │   │   ├── library_dialog.py         # Biblioteca de cursos
│   │   │   ├── message_dialogs.py        # Mensajes y preguntas reutilizables
│   │   │   ├── note_versions_dialog.py   # Versiones anteriores de un apunte
│   │   │   ├── options_dialog.py         # Opciones: idioma, aplicación, carpeta de trabajo, datos
│   │   │   ├── pomodoro_dialog.py        # Configuración del Pomodoro
│   │   │   ├── search_dialog.py          # Búsqueda
│   │   │   ├── study_dialog.py           # Estudio: calendario, estadísticas y planificación
│   │   │   └── test_dialog.py            # Cuestionarios/Evaluaciones
│   │   └── widgets/                  # Componentes reutilizables
│   │       ├── custom_labels.py          # Etiquetas que responden al clic
│   │       ├── exercise_widget.py        # Botones de las carpetas de ejercicios
│   │       ├── notes_editor.py           # Editor de apuntes con formato
│   │       ├── progress_delegate.py      # Barras de progreso del árbol
│   │       ├── study_charts.py           # Gráficas del calendario de estudio
│   │       └── video_widget.py           # Lienzo donde VLC dibuja el vídeo
│   ├── logic/                        # Lógica sin interfaz
│   │   ├── app_catalog.py            # Aplicaciones instaladas (Windows y Linux)
│   │   ├── app_suggestions.py        # Aplicaciones sugeridas según los archivos del curso
│   │   ├── backup.py                 # Copia de seguridad (.rcbackup)
│   │   ├── course_config.py          # Configuración propia de cada curso
│   │   ├── course_layout.py          # Localiza los tests según la organización del curso
│   │   ├── file_manager.py           # Copiar carpetas y abrir archivos con otras aplicaciones
│   │   ├── library.py                # Escáner de la biblioteca de cursos
│   │   ├── playback_memory.py        # Continuar donde lo dejé y visto automático
│   │   ├── player_ctrl.py            # Controlador de VLC
│   │   ├── pomodoro.py               # Temporizador Pomodoro
│   │   ├── scanner.py                # Lector de archivos .test
│   │   ├── search.py                 # Motor de búsqueda
│   │   ├── start_menu.py             # Menú Inicio y asociaciones de archivos de Windows
│   │   ├── study_stats.py            # Cálculos de las estadísticas de estudio
│   │   └── study_tracker.py          # Registro del tiempo de estudio
│   └── utils/                        # Utilidades
│       ├── helpers.py                # Formato de tiempos y nombres
│       ├── i18n.py                   # Traducción de la interfaz (tr)
│       ├── logger.py                 # Registro de mensajes
│       ├── notes_format.py           # Conversión de formatos de los apuntes
│       ├── paths.py                  # Rutas de recursos (código y ejecutable)
│       └── vlc_setup.py              # Preparación de VLC y entorno de las aplicaciones abiertas
├── assets/
│   ├── audio/                        # Sonidos del Pomodoro y de las evaluaciones
│   ├── i18n/                         # Textos en español (es.json) e inglés (en.json)
│   └── images/                       # Iconos SVG (tema claro y oscuro) y fondos
├── packaging/
│   └── linux/
│       ├── GENERAR_EJECUTABLE_LINUX.md   # Guía para generar e instalar el ejecutable de Linux
│       ├── ReproductorCursos.desktop     # Plantilla del lanzador del menú
│       ├── ReproductorCursos.png         # Icono para Linux
│       └── instalar.sh                   # Instala el ejecutable, el icono y el lanzador
├── tools/
│   └── i18n_extract.py               # Extrae y comprueba los textos traducibles
├── main.py                           # Punto de entrada de la aplicación
├── ReproductorCursos-windows.spec    # Receta de PyInstaller para Windows
├── ReproductorCursos-linux.spec      # Receta de PyInstaller para Linux
├── ReproductorCursos.ico             # Icono de la aplicación
├── requirements.txt                  # Dependencias de Python
└── README.md                         # Este documento
```

No se incluyen en el repositorio: `vlc/` (DLL de VLC para Windows), los entornos virtuales, `build/`, `dist/` y los cursos.

## ⚖️ Uso responsable

El uso adecuado de esta aplicación recae únicamente en el usuario, que se compromete a no difundir material protegido por derechos de autor, como cursos de pago.

## 📬 Contacto

Jose Luis Montero Laguado · [jlmonterol@outlook.com](mailto:jlmonterol@outlook.com) · [github.com/jlmonterol/reproductordecursos](https://github.com/jlmonterol/reproductordecursos)
