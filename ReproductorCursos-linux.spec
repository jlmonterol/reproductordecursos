# -*- mode: python ; coding: utf-8 -*-
# Ejecutable de Linux (un solo archivo). Generar con:
#     pyinstaller --clean --noconfirm --distpath dist/linux --workpath build/linux ReproductorCursos-linux.spec
# En Linux se usa el VLC del sistema, por eso NO se incluye la carpeta vlc/ (DLLs de Windows).

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('ReproductorCursos.ico', '.'), ('assets', 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
# libVLC se usa siempre la del sistema: si se empaquetara, al actualizar VLC no coincidiría con sus plugins.
a.binaries = [b for b in a.binaries if not b[0].startswith(('libvlc.so', 'libvlccore.so'))]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ReproductorCursos',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
)
