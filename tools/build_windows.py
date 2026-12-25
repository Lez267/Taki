"""Build the real Windows x64 onedir release, audit it, then compile Inno Setup.

This module uses only the standard library so manifest tests also run on Linux.
Run from a clean Windows Python 3.12 virtual environment; see docs/WINDOWS.md.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_ASSETS = (
    "assets/taki3d.html", "assets/taki3d.css", "assets/taki3d.js",
    "assets/isla.html", "assets/isla.js", "assets/isla.css",
    "assets/isla-tema.js", "assets/isla-tema.css",
    "assets/taki-star.js", "assets/taki-star.css",
    "assets/text-transition.js", "assets/text-transition.css",
    "assets/isla-widgets-transporte.js", "assets/isla-widgets-estado.js",
    "assets/isla-widgets-clima.js", "assets/isla-widgets-agenda.js",
    "assets/isla-widgets-musica.js", "assets/isla-widgets-sistema.js",
    "assets/isla-widgets.js", "assets/permisos-panel.js", "assets/three.module.min.js",
    "assets/voz-preferencias.js", "assets/voz-preferencias.css",
    "assets/escritorio-preferencias.js", "assets/escritorio-preferencias.css",
    "assets/perfil-preferencias.js",
    "assets/inter-latin-variable.woff2", "assets/liquid-glass.js",
    "assets/letras.js", "assets/letras.css", "assets/notch-tools.js", "assets/notch-tools.css",
    "extension/taki-yt/manifest.json", "extension/taki-yt/content.js",
    "extension/taki-yt/media-bridge.js",
    "extension/taki-yt/popup.html", "extension/taki-yt/popup.css",
    "extension/taki-yt/popup.js", "extension/taki-yt/icon.svg",
    "assets/gsap.min.js",
)
FORBIDDEN_NAMES = {".env", "google_credentials.json", "google_token.json", "credentials.json", "token.json"}
FORBIDDEN_DIRS = {"datos", "private", ".git", ".aws", ".codex", ".venv"}
MODEL_SUFFIXES = {".onnx", ".pt", ".pth", ".safetensors", ".gguf"}
# Única excepción: el detector de voz de Silero (MIT) que acompaña a faster-whisper.
# Sin él, la versión instalada no puede reconocer la voz.
VOICE_DETECTOR = re.compile(r"(?:_internal/)?faster_whisper/assets/silero_[a-z0-9_]+\.onnx")


def validate_version(value: str) -> str:
    if not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", value):
        raise ValueError("Version must be three numeric components, e.g. 0.1.0")
    if any(int(component) > 65535 for component in value.split(".")):
        raise ValueError("Version components must fit Windows version metadata")
    return value


def check_platform(*, platform_name=None, machine=None, python_version=None):
    platform_name = sys.platform if platform_name is None else platform_name
    machine = platform.machine() if machine is None else machine
    python_version = sys.version_info[:2] if python_version is None else python_version
    if platform_name != "win32" or machine.lower() not in {"amd64", "x86_64"} or tuple(python_version) != (3, 12):
        raise RuntimeError("Build requires Windows x64 and CPython 3.12 (no cross compilation).")
    if sys.maxsize <= 2**32:
        raise RuntimeError("Build requires Windows x64 Python, not a 32-bit interpreter.")


def project_files(root: Path) -> list[Path]:
    """Only reviewed public assets and package Python code may leave the checkout."""
    candidates = [root / "taki_desktop.py", *sorted((root / "taki").rglob("*.py")), *(root / item for item in PUBLIC_ASSETS)]
    for path in candidates:
        if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != root.parent):
            raise ValueError(f"Project manifest rejects symlink: {path}")
        if not path.is_file():
            raise FileNotFoundError(f"Missing release source: {path}")
        if any(part.lower() in FORBIDDEN_DIRS for part in path.relative_to(root).parts):
            raise ValueError(f"Project manifest rejects private path: {path}")
    return candidates


def is_forbidden_bundle_path(relative: Path) -> bool:
    """Return True if a relative path inside a frozen bundle is a secret, personal dir, or model weight."""
    parts_lower = tuple(part.lower() for part in relative.parts)
    names = set(parts_lower)
    name = relative.name.lower()
    # Allow Qt 6's built-in QML internal namespace on both Linux (PySide6/Qt/qml/.../private)
    # and Windows (PySide6/qml/.../private).
    is_qt_qml_private = any(
        parts_lower[: len(prefix)] == prefix
        for prefix in (
            ("_internal", "pyside6", "qt", "qml"),
            ("pyside6", "qt", "qml"),
            ("_internal", "pyside6", "qml"),
            ("pyside6", "qml"),
        )
    )
    forbidden_dirs = FORBIDDEN_DIRS - {"private"} if is_qt_qml_private else FORBIDDEN_DIRS
    return (
        bool(names & forbidden_dirs)
        or name in FORBIDDEN_NAMES
        or name.startswith(".env.")
        or (relative.suffix.lower() in MODEL_SUFFIXES and not is_voice_detector(relative))
        or name in {"model.bin", "pytorch_model.bin"}
    )


def is_voice_detector(relative: Path) -> bool:
    return VOICE_DETECTOR.fullmatch(relative.as_posix().lower()) is not None


def require_voice_detector(bundle: Path) -> None:
    """Fail the build when the voice detector is missing: speech recognition would not work."""
    if not any(is_voice_detector(path.relative_to(bundle)) and path.stat().st_size for path in bundle.rglob("*.onnx")):
        raise RuntimeError("Bundle is missing the Silero voice detector (faster_whisper/assets/silero_*.onnx)")


def audit_bundle(bundle: Path) -> None:
    """Fail closed on personal files and voice/Whisper weights, including hook data."""
    for path in bundle.rglob("*"):
        relative = path.relative_to(bundle)
        if path.is_symlink() or is_forbidden_bundle_path(relative):
            raise ValueError(f"Bundle contains forbidden personal/model path: {relative}")


def write_notices(destination: Path):
    """Preserve distribution license payloads and report missing license texts for review."""
    destination.mkdir(parents=True, exist_ok=True)
    report = []
    for distribution in sorted(importlib.metadata.distributions(), key=lambda item: item.metadata.get("Name", "").lower()):
        name = distribution.metadata.get("Name", "unknown")
        safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", name)
        target = destination / safe_name
        target.mkdir(exist_ok=True)
        metadata = distribution.read_text("METADATA") or distribution.read_text("PKG-INFO")
        if metadata is None:
            header_lines = [f"{key}: {value}" for key, value in distribution.metadata.items()]
            payload = distribution.metadata.get_payload()
            metadata = "\n".join(header_lines) + (f"\n\n{payload}" if isinstance(payload, str) and payload else "\n")
        (target / "METADATA.txt").write_text(metadata, encoding="utf-8", errors="replace")
        copied = []
        for relative in distribution.files or []:
            # Only metadata license files, never arbitrary source/package contents.
            parts = relative.parts
            is_metadata = any(part.endswith((".dist-info", ".egg-info")) for part in parts)
            if is_metadata and any("license" in part.lower() or "copying" in part.lower() or "notice" in part.lower() for part in parts):
                source = Path(distribution.locate_file(relative))
                if source.is_file():
                    out = target / Path(*parts[1:])
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, out)
                    copied.append(str(relative))
        report.append({"name": name, "version": distribution.version, "license_files": copied})
    # Silero VAD no es una distribución propia: su modelo viaja dentro de faster-whisper.
    silero = destination / "silero-vad"
    silero.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "packaging/licenses/silero-vad.txt", silero / "LICENSE.txt")
    report.append({"name": "silero-vad", "version": "bundled with faster-whisper", "license_files": ["LICENSE.txt"]})
    (destination / "inventory.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    shutil.copy2(ROOT / "packaging/windows/THIRD_PARTY_NOTICES.md", destination / "README.md")


def find_iscc(explicit: str | None) -> Path:
    candidates = [explicit, shutil.which("ISCC.exe")]
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(variable):
            candidates.append(str(Path(os.environ[variable]) / "Inno Setup 6/ISCC.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise RuntimeError("Inno Setup 6 ISCC.exe not found. Install Inno Setup or pass --iscc PATH.")


def build(args):
    check_platform()
    version = validate_version(args.version)
    iscc = find_iscc(args.iscc)
    for module in ("PyInstaller", "PySide6.QtWebEngineWidgets", "faster_whisper", "ctranslate2", "av", "sounddevice", "keyring", "winrt.windows.media.control", "pycaw"):
        try:
            found = importlib.util.find_spec(module)
        except (ModuleNotFoundError, ValueError):
            found = None
        if found is None:
            raise RuntimeError(f"Missing {module}; install requirements-build.txt in the build venv.")
    sources = project_files(ROOT)
    build_root = ROOT / "build/windows"
    if build_root.is_symlink() or (ROOT / "build").is_symlink():
        raise RuntimeError("Build directory must not be a symlink")
    # Only this tool's own outputs are cleaned. No user directories are touched.
    if build_root.exists():
        shutil.rmtree(build_root)
    stage = build_root / "source"
    for source in sources:
        target = stage / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    notice_dir = stage / "THIRD_PARTY_NOTICES"
    write_notices(notice_dir)
    for root_doc in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        doc_path = ROOT / root_doc
        if doc_path.is_file():
            shutil.copy2(doc_path, stage / root_doc)
    shutil.copy2(ROOT / "packaging/windows/artwork/taki.ico", stage / "taki.ico")
    (build_root / "source-manifest.json").write_text(json.dumps([str(path.relative_to(ROOT)).replace("\\", "/") for path in [*sources, ROOT / "packaging/windows/artwork/taki.ico"]], indent=2), encoding="utf-8")
    environment = os.environ.copy()
    environment["TAKI_BUILD_SOURCE"] = str(stage)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(build_root / "dist"), "--workpath", str(build_root / "pyinstaller"), str(ROOT / "packaging/windows/taki.spec")], cwd=stage, env=environment, check=True)
    bundle = build_root / "dist/Taki"
    audit_bundle(bundle)
    require_voice_detector(bundle)
    # Process exit codes, rather than PowerShell's GUI-process behavior, gate release.
    subprocess.run([str(bundle / "Taki.exe"), "--smoke-test"], cwd=bundle, check=True, timeout=90)
    output = build_root / "installer"
    output.mkdir()
    subprocess.run([str(iscc), f"/DAppVersion={version}", f"/DBundleDir={bundle}", f"/DOutputDir={output}", str(ROOT / "packaging/windows/taki.iss")], check=True)
    installer = output / f"TakiSetup-{version}.exe"
    if not installer.is_file():
        raise RuntimeError("Inno Setup reported success without expected installer")
    print(f"Built and smoke-tested on Windows: {installer}")
    print("Review THIRD_PARTY_NOTICES/inventory.json and distribution licenses before publishing.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="0.1.0")
    parser.add_argument("--iscc")
    args = parser.parse_args()
    try:
        build(args)
    except (RuntimeError, ValueError, FileNotFoundError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Windows build stopped: {error}\n")


if __name__ == "__main__":
    main()
