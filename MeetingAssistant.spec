# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('.env', '.')],
    hiddenimports=['PyQt5.sip', 'soundfile', 'sounddevice', 'groq', 'openai', 'google', 'google.genai', 'PIL', 'PyPDF2', 'docx', 'cropper',
                   'local_ocr', 'winsdk', 'winsdk.windows.media.ocr', 'winsdk.windows.graphics.imaging',
                   'winsdk.windows.storage.streams', 'winsdk.windows.globalization'],
    excludeimports=['winsdk.windows.ui', 'winsdk.windows.media.playback', 'winsdk.windows.networking',
                    'winsdk.windows.media.speechrecognition', 'winsdk.windows.media.speechsynthesis'],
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
    name='MeetingAssistant',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
