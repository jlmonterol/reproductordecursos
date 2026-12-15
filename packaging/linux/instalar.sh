#!/usr/bin/env bash
# Instala el Reproductor de Cursos para el usuario actual (no necesita sudo):
#   - Copia el ejecutable y su icono a ~/ReproductorDeCursos (o a la carpeta indicada como argumento).
#   - Crea el lanzador en el menú de aplicaciones con el icono del Reproductor de Cursos.
# Funciona desde el proyecto (packaging/linux) o desde el paquete dist/linux, donde el ejecutable
# está junto a este script.
# Uso:
#   bash instalar.sh [carpeta_destino]      Instala o actualiza.
#   bash instalar.sh --desinstalar          Quita el lanzador y el programa (no borra ~/JLMLSoft).
set -euo pipefail

ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LANZADOR="$HOME/.local/share/applications/ReproductorCursos.desktop"

if [ "${1:-}" = "--desinstalar" ]; then
    DESTINO="$(sed -n 's/^Icon=\(.*\)\/ReproductorCursos.png$/\1/p' "$LANZADOR" 2>/dev/null || true)"
    rm -f "$LANZADOR"
    if [ -n "$DESTINO" ] && [ -d "$DESTINO" ]; then
        rm -f "$DESTINO/ReproductorCursos" "$DESTINO/ReproductorCursos.png"
        rmdir "$DESTINO" 2>/dev/null || true
    fi
    update-desktop-database "$(dirname "$LANZADOR")" 2>/dev/null || true
    echo "Reproductor de Cursos desinstalado. Tu progreso y tus apuntes siguen en ~/JLMLSoft."
    exit 0
fi

# El ejecutable puede estar junto a este script (paquete) o en dist/linux (proyecto).
EJECUTABLE="$ORIGEN/ReproductorCursos"
[ -f "$EJECUTABLE" ] || EJECUTABLE="$ORIGEN/../../dist/linux/ReproductorCursos"
if [ ! -f "$EJECUTABLE" ]; then
    echo "No se encontró el ejecutable ReproductorCursos. Genéralo primero con:"
    echo "    pyinstaller --noconfirm --distpath dist/linux --workpath build/linux ReproductorCursos-linux.spec"
    exit 1
fi
if [ ! -f "$ORIGEN/ReproductorCursos.png" ] || [ ! -f "$ORIGEN/ReproductorCursos.desktop" ]; then
    echo "Faltan ReproductorCursos.png o ReproductorCursos.desktop junto a este script."
    exit 1
fi

# (Se guarda la lista en una variable: con "pipefail", "grep -q" daría un falso negativo.)
BIBLIOTECAS="$( (ldconfig -p || /sbin/ldconfig -p) 2>/dev/null || true)"
if ! grep -q "libvlc\.so" <<< "$BIBLIOTECAS"; then
    echo "Aviso: VLC no está instalado y el reproductor lo necesita. Instálalo con:"
    echo "    sudo apt install vlc libxcb-cursor0"
fi

DESTINO="${1:-$HOME/ReproductorDeCursos}"
DESTINO="$(mkdir -p "$DESTINO" && cd "$DESTINO" && pwd)"   # Ruta completa: Exec e Icon no admiten ~.

mkdir -p "$(dirname "$LANZADOR")"
install -m 755 "$EJECUTABLE" "$DESTINO/ReproductorCursos"
install -m 644 "$ORIGEN/ReproductorCursos.png" "$DESTINO/ReproductorCursos.png"

# Se conserva una copia del lanzador anterior, si existía.
[ -f "$LANZADOR" ] && cp "$LANZADOR" "$LANZADOR.bak"
sed "s|@DESTINO@|$DESTINO|g" "$ORIGEN/ReproductorCursos.desktop" > "$LANZADOR"
chmod 644 "$LANZADOR"
update-desktop-database "$(dirname "$LANZADOR")" 2>/dev/null || true

echo "Instalado en: $DESTINO"
echo "Lanzador:     $LANZADOR"
echo "Búscalo en el menú de aplicaciones como \"Reproductor de Cursos\"."
