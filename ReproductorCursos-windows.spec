# -*- mode: python ; coding: utf-8 -*-
# Ejecutable de Windows (un solo archivo). Generar con:
#     pyinstaller --clean --noconfirm --distpath dist --workpath build/windows ReproductorCursos-windows.spec
# Incluye la carpeta vlc/ (DLLs de VLC): el equipo donde se use no necesita tener VLC instalado.

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('ReproductorCursos.ico', '.'), ('assets', 'assets'), ('vlc', 'vlc')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ReproductorCursos2',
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
    codesign_identity=None,
    entitlements_file=None,
    icon=['ReproductorCursos.ico'],
)
