# PyInstaller onedir for Linux x64: keeps QtWebEngineProcess, locales, shared libs and assets together.
from pathlib import Path
import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

source = Path(os.environ['TAKI_BUILD_SOURCE']).resolve()
datas = [
    (str(source / 'assets'), 'assets'),
    (str(source / 'extension' / 'taki-yt'), 'extension/taki-yt'),
    (str(source / 'THIRD_PARTY_NOTICES'), 'THIRD_PARTY_NOTICES'),
    (str(source / 'taki.png'), '.'),
]
for meta_file in ('LICENSE', 'NOTICE', 'THIRD_PARTY_NOTICES.md'):
    candidate = source / meta_file
    if candidate.is_file():
        datas.append((str(candidate), '.'))

binaries = []
hiddenimports = [
    'taki.app',
    'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebChannel',
    'keyring.backends.SecretService',
    'keyring.backends.chainer',
    'keyring.backends.fail',
]

for package in (
    'faster_whisper',
    'ctranslate2',
    'av',
    'onnxruntime',
    'tokenizers',
    'sounddevice',
    '_sounddevice_data',
):
    try:
        package_data, package_bins, package_imports = collect_all(package)
    except Exception:
        continue
    # Models never ship, except Silero's voice detector: faster-whisper needs it to transcribe.
    datas += [
        (src, dst)
        for src, dst in package_data
        if (package == 'faster_whisper' and Path(src).name.lower().startswith('silero_'))
        or (
            Path(src).suffix.lower() not in {'.onnx', '.pt', '.pth', '.safetensors', '.gguf'}
            and Path(src).name.lower() not in {'model.bin', 'pytorch_model.bin'}
        )
    ]
    binaries += package_bins
    hiddenimports += package_imports

hiddenimports += collect_submodules('taki')
hiddenimports += collect_submodules('ddgs')

analysis = Analysis(
    [str(source / 'taki_desktop.py')],
    pathex=[str(source)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'tkinter', 'pytest', 'IPython'],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name='Taki',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
collection = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    name='Taki',
)
