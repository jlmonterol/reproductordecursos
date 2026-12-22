# 🐧 Generar el ejecutable en Linux (Zorin OS 18)

Guía para crear el ejecutable del **Reproductor de Cursos** con su icono y su lanzador en el menú de aplicaciones.

El ejecutable de Linux **hay que generarlo en Linux**: PyInstaller no puede crearlo desde Windows.

## Archivos que intervienen

| Archivo | Para qué sirve |
|---|---|
| `ReproductorCursos-linux.spec` | Receta con la que PyInstaller crea el ejecutable |
| `packaging/linux/ReproductorCursos.png` | Icono de la aplicación |
| `packaging/linux/instalar.sh` | Copia el ejecutable y el icono a tu carpeta personal y **crea el `.desktop`** |
| `packaging/linux/ReproductorCursos.desktop` | Plantilla del lanzador (el script pone las rutas completas) |
| `dist/linux/ReproductorCursos` | El ejecutable (se genera en el paso 3) |

> En Linux el icono no va dentro del ejecutable, como en Windows: lo pone el lanzador `.desktop`. Es normal que el
> archivo `ReproductorCursos` se vea con un icono genérico en el explorador de archivos.

---

## Paso 1. Instalar lo necesario (solo la primera vez)

```bash
sudo apt update
sudo apt install vlc libxcb-cursor0 python3-venv python3-pip binutils desktop-file-utils
```

## Paso 2. Preparar el entorno de Python

Abre una terminal en la carpeta del proyecto (la que contiene `main.py`). Por ejemplo:

```bash
cd /mnt/Documentos/Documentos/Developers/Python/ReproductorCursos/PyQt6
```

Solo si **no existe** la carpeta `.venv-linux`, créala:

```bash
python3 -m venv .venv-linux
```

Activa el entorno e instala las dependencias (PyInstaller ya está incluido en `requirements.txt`):

```bash
source .venv-linux/bin/activate
pip install -r requirements.txt
```

La terminal debe mostrar `(.venv-linux)` al principio de la línea. La carpeta `.venv` es la de Windows: no la uses ni la borres.

Antes de seguir, comprueba que el programa funciona y que el título de la ventana muestra la versión correcta:

```bash
python main.py
```

## Paso 3. Generar el ejecutable

```bash
pyinstaller --clean --noconfirm --distpath dist/linux --workpath build/linux ReproductorCursos-linux.spec
```

`--clean` borra la caché de compilaciones anteriores: sin él, PyInstaller puede dar por bueno el
ejecutable anterior y no volver a compilar (se nota porque termina en menos de un segundo).

Al terminar debe aparecer `Build complete!`. El resultado es `dist/linux/ReproductorCursos`, que **reemplaza** al anterior.

## Paso 4. Instalarlo con su icono y su lanzador

Cierra el Reproductor de Cursos si está abierto y ejecuta (sin `sudo`):

```bash
bash packaging/linux/instalar.sh
```

El script:

1. Copia el ejecutable y el icono a `~/ReproductorDeCursos`.
2. Les da los permisos correctos.
3. Crea el lanzador `~/.local/share/applications/ReproductorCursos.desktop` (si ya había uno, guarda una copia `.bak`).

Para instalarlo en otra carpeta, indícala al final con su ruta completa:

```bash
bash packaging/linux/instalar.sh "$HOME/Aplicaciones/ReproductorDeCursos"
```

## Paso 5. Comprobar

Busca **Reproductor de Cursos** en el menú de Zorin y ábrelo. Comprueba que:

- El icono aparece en el menú y en la barra de tareas.
- El título de la ventana muestra la versión correcta.
- Un vídeo se reproduce con imagen y sonido.

---

## Crear el `.desktop` a mano (opcional)

El script ya lo hace; esto solo sirve si prefieres hacerlo tú. Crea el archivo
`~/.local/share/applications/ReproductorCursos.desktop` con este contenido y cambia `TU_USUARIO` por tu usuario de Linux:

```ini
[Desktop Entry]
Version=1.0
Type=Application
Name=Reproductor de Cursos
Comment=Aplicación para reproducir y gestionar cursos de Programación
Exec="/home/TU_USUARIO/ReproductorDeCursos/ReproductorCursos"
Icon=/home/TU_USUARIO/ReproductorDeCursos/ReproductorCursos.png
Terminal=false
Categories=Education;
StartupWMClass=ReproductorCursos
StartupNotify=true
```

- `Exec` e `Icon` necesitan rutas completas: no funcionan con `~` ni con `$HOME`.
- No cambies `StartupWMClass` ni el nombre del archivo: gracias a ellos la barra de tareas muestra el icono correcto.

Comprueba que está bien escrito (si no muestra nada, es correcto) y actualiza el menú:

```bash
desktop-file-validate ~/.local/share/applications/ReproductorCursos.desktop
update-desktop-database ~/.local/share/applications
```

## Llevarlo a otro equipo

Después del paso 3, copia también el script, el icono y la plantilla del lanzador junto al ejecutable:

```bash
cp packaging/linux/instalar.sh packaging/linux/ReproductorCursos.desktop packaging/linux/ReproductorCursos.png dist/linux/
tar -czf dist/ReproductorCursos-linux.tar.gz -C dist/linux ReproductorCursos instalar.sh ReproductorCursos.desktop ReproductorCursos.png
```

En el otro equipo, dentro de la carpeta donde esté el paquete:

```bash
sudo apt install vlc libxcb-cursor0
mkdir -p ReproductorCursos-instalador
tar -xzf ReproductorCursos-linux.tar.gz -C ReproductorCursos-instalador
bash ReproductorCursos-instalador/instalar.sh
```

No necesita Python, pero **sí VLC** (el script avisa si falta). El equipo debe ser de 64 bits (x86-64) y tener una
versión de Linux igual o más reciente que la del equipo donde se generó.

## Desinstalar

```bash
bash packaging/linux/instalar.sh --desinstalar
```

Quita el lanzador y el programa. Tu progreso y tus apuntes están en `~/JLMLSoft` y no se borran con esto.

## Si algo falla

| Problema | Solución |
|---|---|
| `pyinstaller: orden no encontrada` | Activa el entorno: `source .venv-linux/bin/activate` |
| `externally-managed-environment` al usar `pip` | El entorno no está activado: repite el paso 2 |
| `No existe .../dist/linux/ReproductorCursos` | Falta generar el ejecutable: repite el paso 3 |
| El programa no abre desde el menú | Ejecútalo en la terminal para ver el error: `~/ReproductorDeCursos/ReproductorCursos` |
| Error de `xcb` o `xcb-cursor` | `sudo apt install libxcb-cursor0` |
| Vídeo en negro o aviso de que falta VLC | `sudo apt install vlc` |
| El icono no aparece o es el antiguo | Cierra la sesión de Zorin y vuelve a entrar |
| `Permiso denegado` al abrirlo desde `dist/linux` | En un disco compartido con Windows puede no tener permiso de ejecución: usa el paso 4, que lo copia a tu carpeta personal |
