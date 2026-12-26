# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

project_root = Path(SPECPATH)

a = Analysis(
    [str(project_root / "semi_utils_gui.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=[(str(project_root / "gui_assets"), "gui_assets")],
    hiddenimports=[
        "entity.config", "entity.image_container", "entity.image_processor",
        "enums.constant", "utils", "gen_video",
        "dateutil.parser", "dateutil.tz", "yaml",
        "PIL._imaging", "PIL.Image", "PIL.ImageOps", "PIL.ImageFilter",
        "PIL.ImageFont", "PIL.ImageDraw", "PIL.PngImagePlugin", "PIL.JpegImagePlugin",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "scipy", "pandas", "IPython", "pytest"],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Semi-Utils",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(project_root / "logo.ico"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Semi-Utils",
)
