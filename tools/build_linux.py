"""Build the Linux x64 portable onedir release, audit it, smoke-test it, and archive .tar.gz.

This module uses only the standard library so manifest/audit tests can run anywhere.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.build_windows import (  # noqa: E402
    FORBIDDEN_DIRS,
    FORBIDDEN_NAMES,
    MODEL_SUFFIXES,
    PUBLIC_ASSETS,
    audit_bundle,
    is_forbidden_bundle_path,
    project_files,
    require_voice_detector,
    validate_version,
    write_notices,
)


def audit_linux_bundle(bundle: Path) -> None:
    """Audit Linux PyInstaller bundle: reject secrets/models and any symlink escaping the bundle.

    Unlike Windows DLLs, Linux PyInstaller bundles legitimately contain internal shared-library
    symlinks (e.g. _internal/libQt6*.so.6 -> _internal/PySide6/Qt/lib/libQt6*.so.6).
    We allow symlinks ONLY when they resolve strictly inside `bundle` and point to non-forbidden targets.
    """
    bundle_root = bundle.resolve()
    for path in bundle.rglob("*"):
        relative = path.relative_to(bundle)
        if is_forbidden_bundle_path(relative):
            raise ValueError(f"Bundle contains forbidden personal/model path: {relative}")
        if path.is_symlink():
            try:
                target = path.resolve(strict=True)
            except OSError as exc:
                raise ValueError(f"Bundle contains broken symlink: {relative}") from exc
            if not target.is_relative_to(bundle_root):
                raise ValueError(f"Bundle contains symlink escaping bundle: {relative}")
            target_rel = target.relative_to(bundle_root)
            if is_forbidden_bundle_path(target_rel):
                raise ValueError(f"Bundle symlink points to forbidden target: {relative}")


def check_platform(*, platform_name=None, machine=None):
    platform_name = sys.platform if platform_name is None else platform_name
    machine = platform.machine() if machine is None else machine
    if not str(platform_name).startswith("linux") or machine.lower() not in {"x86_64", "amd64"}:
        raise RuntimeError("Build requires Linux x86_64 (no cross compilation).")
    if sys.maxsize <= 2**32:
        raise RuntimeError("Build requires 64-bit Python on Linux.")


def build(args):
    check_platform()
    version = validate_version(args.version)
    for module in ("PyInstaller", "PySide6.QtWebEngineWidgets", "faster_whisper", "ctranslate2", "av", "sounddevice", "keyring"):
        try:
            found = importlib.util.find_spec(module)
        except (ModuleNotFoundError, ValueError):
            found = None
        if found is None:
            raise RuntimeError(f"Missing {module}; install requirements.txt, requirements-desktop.txt, and PyInstaller.")

    sources = project_files(ROOT)
    build_root = ROOT / "build/linux"
    if build_root.is_symlink() or (ROOT / "build").is_symlink():
        raise RuntimeError("Build directory must not be a symlink")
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
    icon_src = ROOT / "packaging/windows/artwork/taki.png"
    if not icon_src.is_file():
        raise FileNotFoundError(f"Missing icon asset: {icon_src}")
    shutil.copy2(icon_src, stage / "taki.png")

    (build_root / "source-manifest.json").write_text(
        json.dumps([str(path.relative_to(ROOT)).replace("\\", "/") for path in [*sources, icon_src]], indent=2),
        encoding="utf-8",
    )

    environment = os.environ.copy()
    environment["TAKI_BUILD_SOURCE"] = str(stage)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(build_root / "dist"),
            "--workpath",
            str(build_root / "pyinstaller"),
            str(ROOT / "packaging/linux/taki.spec"),
        ],
        cwd=stage,
        env=environment,
        check=True,
    )

    bundle = build_root / "dist/Taki"
    audit_linux_bundle(bundle)
    require_voice_detector(bundle)

    install_sh = ROOT / "packaging/linux/install.sh"
    if install_sh.is_file():
        shutil.copy2(install_sh, bundle / "install.sh")
        os.chmod(bundle / "install.sh", 0o755)
    for root_doc in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        doc_path = ROOT / root_doc
        if doc_path.is_file():
            shutil.copy2(doc_path, bundle / root_doc)

    if not args.skip_smoke:
        smoke_env = os.environ.copy()
        smoke_env.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
        cmd = [str(bundle / "Taki"), "--smoke-test"]
        if not smoke_env.get("DISPLAY") and not smoke_env.get("WAYLAND_DISPLAY") and shutil.which("xvfb-run"):
            smoke_env.setdefault("QT_QPA_PLATFORM", "xcb")
            smoke_env.setdefault("LIBGL_ALWAYS_SOFTWARE", "1")
            smoke_env.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --no-sandbox")
            cmd = ["xvfb-run", "-a", *cmd]
        subprocess.run(cmd, cwd=bundle, env=smoke_env, check=True, timeout=90)

    out_dir = build_root / "release"
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / f"Taki-Linux-x64-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(bundle, arcname=f"Taki-Linux-x64-{version}")

    if not archive.is_file():
        raise RuntimeError("Linux archive was not generated.")
    print(f"Built Linux x64 portable bundle: {archive}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", default="0.1.0")
    parser.add_argument("--skip-smoke", action="store_true")
    args = parser.parse_args()
    try:
        build(args)
    except (RuntimeError, ValueError, FileNotFoundError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Linux build stopped: {error}\n")


if __name__ == "__main__":
    main()
