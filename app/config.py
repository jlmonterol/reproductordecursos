"""
Función: Archivo de constantes globales.

Define valores que se usan en toda la app, como el nombre de la aplicación, versión,
extensiones de archivo permitidas (mp4, mkv, mp3...), colores por defecto y nombres
de carpetas de datos.

"""

# =================================================
# CONSTANTES GLOBALES DE LA APLICACIÓN
# =================================================

# Metadatos de la aplicación
APP_NAME = "Reproductor de Cursos v2.8.1"
APP_VERSION = "2.8.1"
PUBLISH_DATE = "22 de Diciembre del 2026"
AUTHOR = "Jose Luis Montero Laguado"
CONTACT_EMAIL = "jlmonterol@outlook.com"
# Asunto pre-codificado del enlace mailto: del pie de la ventana principal (los espacios son %20)
FOOTER_EMAIL_SUBJECT = "Muchas%20gracias%20por%20compartir%20el%20Reproductor%20de%20Cursos"
COPYRIGHT_YEAR = "2026"
REPO_GITHUB = "https://github.com/jlmonterol/reproductordecursos"

# =================================================
# EXTENSIONES SOPORTADAS
# =================================================

# Tuplas de extensiones soportadas (Se pueden adicionar más si es necesario, recordar que VLC debe soportarlas)
VIDEO_EXTS = ('.mp4', '.wmv', '.avi', '.mkv')
AUDIO_EXTS = ('.m4a', '.mp3', '.oga', '.wav')

# =================================================
# CONFIGURACIÓN POR DEFECTO
# =================================================

DEFAULT_THEME = "light"
DEFAULT_VOLUME = 80
POMODORO_DEFAULT_MINUTES = 25
# Los apuntes se guardan solos tras este tiempo sin escribir (milisegundos).
NOTES_AUTOSAVE_MS = 2000
# Cada cuánto se guarda el tiempo de estudio acumulado (milisegundos).
STUDY_SAVE_MS = 15000

# =================================================
# RUTAS DE DATOS (PERSISTENCIA)
# =================================================

# Nombres de carpetas y archivos para guardar la configuración del usuario en AppData.

DATA_FOLDER_NAME = "JLMLSoft"
DATA_FILE_NAME = "user_data.data"   # JSON de versiones anteriores (se migra automáticamente)
DB_FILE_NAME = "user_data.db"       # Base de datos SQLite actual