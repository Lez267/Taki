"""Portable Linux release-boundary tests; never import the live assistant or Qt."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "build_linux.py"


class LinuxPackagingTests(unittest.TestCase):
    def builder(self):
        self.assertTrue(SCRIPT.is_file(), "Linux release builder is missing")
        spec = importlib.util.spec_from_file_location("linux_builder", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_build_is_explicitly_linux_x64_only(self):
        builder = self.builder()
        builder.check_platform(platform_name="linux", machine="x86_64")
        with self.assertRaisesRegex(RuntimeError, "Linux x86_64"):
            builder.check_platform(platform_name="win32", machine="AMD64")
        with self.assertRaisesRegex(RuntimeError, "Linux x86_64"):
            builder.check_platform(platform_name="linux", machine="aarch64")

    def test_linux_spec_bundles_assets_extension_and_notices(self):
        spec_path = ROOT / "packaging/linux/taki.spec"
        self.assertTrue(spec_path.is_file(), "Linux PyInstaller spec is missing")
        spec_text = spec_path.read_text(encoding="utf-8")
        self.assertIn("extension/taki-yt", spec_text)
        self.assertIn("THIRD_PARTY_NOTICES", spec_text)
        self.assertIn("LICENSE", spec_text)
        self.assertNotIn("'piper'", spec_text)

    def test_linux_installer_script_is_user_local(self):
        install_script = ROOT / "packaging/linux/install.sh"
        self.assertTrue(install_script.is_file(), "Linux install.sh helper is missing")
        content = install_script.read_text(encoding="utf-8")
        self.assertIn(".local/share/taki/app", content)
        self.assertIn("--uninstall", content)
        self.assertNotIn("sudo", content)

    def test_linux_audit_allows_internal_so_symlink_and_rejects_escape_or_secrets(self):
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "Taki"
            lib_dir = bundle / "_internal" / "PySide6" / "Qt" / "lib"
            lib_dir.mkdir(parents=True)
            real_so = lib_dir / "libQt6QuickEffects.so.6"
            real_so.write_bytes(b"elf")
            internal_link = bundle / "_internal" / "libQt6QuickEffects.so.6"
            internal_link.symlink_to(Path("PySide6/Qt/lib/libQt6QuickEffects.so.6"))
            qt_private = bundle / "_internal/PySide6/Qt/qml/Qt5Compat/GraphicalEffects/private/FastGlow.qml"
            qt_private.parent.mkdir(parents=True, exist_ok=True)
            qt_private.write_text("import QtQuick 2.0")
            builder.audit_linux_bundle(bundle)

            outside = root / "outside.txt"
            outside.write_text("outside")
            escape_link = bundle / "_internal" / "escape.so"
            escape_link.symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "escaping"):
                builder.audit_linux_bundle(bundle)
            escape_link.unlink()

            secret = bundle / "_internal" / ".env"
            secret.write_text("SECRET=1")
            with self.assertRaisesRegex(ValueError, "forbidden"):
                builder.audit_linux_bundle(bundle)


if __name__ == "__main__":
    unittest.main()
