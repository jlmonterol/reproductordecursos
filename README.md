# 🎓 Reproductor de Cursos

> Una herramienta de reproducción de video optimizada para estudiantes de programación, con gestión de notas, temporizador Pomodoro y control de playlists.

## 📄 Descripción

El **Reproductor de Cursos** es una aplicación de escritorio desarrollada en Python que busca mejorar la experiencia de aprendizaje autodidacta. A diferencia de los reproductores convencionales, esta herramienta integra funcionalidades específicas para el estudio, permitiendo al usuario mantener el foco, organizar su material de estudio y tomar notas sin salir de la aplicación.

## ✨ Características Principales

* **📺 Reproducción Multimedia Robusta:** Basado en el motor de VLC para una reproducción fluida de múltiples formatos. (https://www.videolan.org/vlc/)
* **🍅 Técnica Pomodoro:** Temporizador integrado para gestionar ciclos de estudio y descanso.
* **📝 Notas y Ejercicios:** Módulo para redactar y guardar notas asociadas a los cursos.
* **📂 Gestión de Playlists:** Visualización de cursos en estructura de árbol (carpetas y videos).
* **🎨 Interfaz Personalizable:** Soporte para modo Claro y Oscuro.
* **⚡ Control de Velocidad:** Ajuste de velocidad de reproducción para optimizar el tiempo de visualización.

## 🛠️ Tecnologías Utilizadas

Este proyecto ha sido construido utilizando las siguientes herramientas y librerías de Python:

* **[Python 3.x](https://www.python.org/):** Lenguaje base.
* **[PyQt6](https://pypi.org/project/PyQt6/):** Framework para la Interfaz Gráfica de Usuario (GUI).
* **[python-vlc](https://pypi.org/project/python-vlc/):** Binding de Python para la librería libVLC.
* **Sistema de Archivos:** Gestión nativa de rutas y archivos (`os`, `sys`, `pathlib`).
* **

## 🪟 Generar el ejecutable de Windows

Con el entorno virtual activado y las dependencias de `requirements.txt` instaladas:

```powershell
pyinstaller --noconfirm --distpath dist --workpath build/windows ReproductorCursos-windows.spec
```

El ejecutable queda en `dist/ReproductorCursos2.exe` e incluye VLC: no hace falta instalar nada más.

## 🐧 Ejecutar en Linux (Zorin OS 18 / Ubuntu 24.04 o superior)

La carpeta `vlc/` del proyecto solo contiene las DLLs de Windows; en Linux se usa el VLC del sistema.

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

Guía completa, paso a paso: [GENERAR_EJECUTABLE_LINUX.md](packaging/linux/GENERAR_EJECUTABLE_LINUX.md). En resumen:

Con el entorno virtual activado:

```bash
pip install pyinstaller
pyinstaller --noconfirm --distpath dist/linux --workpath build/linux ReproductorCursos-linux.spec
bash packaging/linux/instalar.sh
```

El ejecutable queda en `dist/linux/ReproductorCursos`. El script lo copia a `~/ReproductorDeCursos` junto con su icono y crea el lanzador del menú de aplicaciones. En Linux el icono de un programa lo pone el lanzador `.desktop`, no el archivo. El equipo donde se use necesita tener VLC instalado.

## 📂 Estructura del Proyecto

A continuación se detalla la organización de los archivos fuente:

reproductordecursos/  
├── app/  
│   ├── data/                   # Gestión de datos (JSON) y modelos  
│   ├── gui/                    # Interfaz Gráfica  
│   │   ├── dialogs/            # Ventanas emergentes (Acerca de, Pomodoro, Exportar, Opciones y Cuestionario/Evaluación)  
│   │   ├── widgets/            # Componentes reutilizables (Video, Notas)  
│   │   ├── main_window.py      # Ventana principal  
│   │   ├── styles.py           # Estilos visuales  
│   │   └── tree_manager.py     # Gestor del árbol de navegación  
│   ├── logic/                  # Lógica de Negocio (Controlador VLC, Archivos)  
│   ├── utils/                  # Utilidades y configuración de rutas  
│   ├── config.py               # Constantes y configuración global  
│   └── __init__.py  
├── assets/                     # Recursos Estáticos  
│   ├── audio/                  # Sonidos de notificación  
│   └── images/                 # Iconos y recursos gráficos  
├── main.py                     # Punto de entrada de la aplicación  
├── requirements.txt            # Lista de dependencias  
├── ReproductorCursos.ico       # Icono del proyecto  
└── README.md                   # Documentación del proyecto  
