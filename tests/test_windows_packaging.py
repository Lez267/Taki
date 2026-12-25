"""Portable release-boundary tests; never import the live assistant or Qt."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "build_windows.py"


class WindowsPackagingTests(unittest.TestCase):
    def builder(self):
        self.assertTrue(SCRIPT.is_file(), "Windows release builder is missing")
        spec = importlib.util.spec_from_file_location("windows_builder", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_project_manifest_cannot_pick_up_private_or_new_assets(self):
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            (source / "taki").mkdir()
            (source / "taki" / "__init__.py").write_text("")
            (source / "taki_desktop.py").write_text("print('entry')")
            for relative in builder.PUBLIC_ASSETS:
                target = source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("public asset")
            for relative in (".env", "datos/google_token.json", "assets/private.png", "taki/.env", "models/voice.onnx"):
                target = source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("private sentinel")
            files = {str(path.relative_to(source)).replace("\\", "/") for path in builder.project_files(source)}
            self.assertIn("taki_desktop.py", files)
            self.assertIn("assets/taki3d.html", files)
            self.assertFalse(files & {".env", "datos/google_token.json", "assets/private.png", "taki/.env", "models/voice.onnx"})

    def test_manifest_rejects_symlink_escape(self):
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            (source / "taki").mkdir()
            try:
                (source / "taki_desktop.py").symlink_to(SCRIPT)
            except OSError:
                self.skipTest("Runner does not allow creating symbolic links")
            with self.assertRaisesRegex(ValueError, "symlink"):
                builder.project_files(source)

    def test_bundle_audit_rejects_user_data_and_model_weights(self):
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "Taki.exe").write_bytes(b"not an actual executable")
            qt_private_linux = bundle / "_internal/PySide6/Qt/qml/Qt5Compat/GraphicalEffects/private/FastGlow.qml"
            qt_private_linux.parent.mkdir(parents=True, exist_ok=True)
            qt_private_linux.write_text("import QtQuick 2.0")
            qt_private_win = bundle / "_internal/PySide6/qml/Qt5Compat/GraphicalEffects/private/FastGlow.qml"
            qt_private_win.parent.mkdir(parents=True, exist_ok=True)
            qt_private_win.write_text("import QtQuick 2.0")
            builder.audit_bundle(bundle)
            for relative in ("_internal/.env", "_internal/datos/history.json", "_internal/private/secret.txt", "_internal/google_token.json", "_internal/voice.onnx"):
                target = bundle / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("private sentinel")
                with self.assertRaisesRegex(ValueError, "forbidden"):
                    builder.audit_bundle(bundle)
                target.unlink()

    def test_bundle_must_include_only_the_silero_voice_detector(self):
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            assets = bundle / "_internal/faster_whisper/assets"
            assets.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError, "Silero"):
                builder.require_voice_detector(bundle)
            detector = assets / "silero_vad_v6.onnx"
            detector.touch()
            with self.assertRaisesRegex(RuntimeError, "Silero"):  # Vacío equivale a ausente.
                builder.require_voice_detector(bundle)
            detector.write_bytes(b"model")
            builder.require_voice_detector(bundle)
            builder.audit_bundle(bundle)
            for relative in ("_internal/faster_whisper/assets/voice.onnx", "_internal/silero_vad_v6.onnx",
                             "_internal/faster_whisper/assets/silero_vad.pt", "_internal/otro/faster_whisper/assets/silero_vad_v6.onnx"):
                target = bundle / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"model")
                with self.subTest(relative=relative), self.assertRaisesRegex(ValueError, "forbidden"):
                    builder.audit_bundle(bundle)
                target.unlink()

    def test_specs_collect_the_voice_detector_and_no_other_model(self):
        import os
        import sys
        from types import ModuleType
        from unittest import mock

        def collect_all(package):
            names = ("silero_vad_v6.onnx", "voice.onnx", "weights.pt", "model.bin", "data.txt")
            return [(f"/site/{package}/assets/{name}", f"{package}/assets") for name in names], [], []

        hooks = ModuleType("PyInstaller.utils.hooks")
        hooks.collect_all, hooks.collect_submodules = collect_all, lambda package: []
        modules = {"PyInstaller": ModuleType("PyInstaller"), "PyInstaller.utils": ModuleType("PyInstaller.utils"),
                   "PyInstaller.utils.hooks": hooks}
        for system in ("windows", "linux"):
            analysis = mock.Mock()
            namespace = {"Analysis": analysis, "PYZ": mock.Mock(), "EXE": mock.Mock(), "COLLECT": mock.Mock()}
            spec = ROOT / f"packaging/{system}/taki.spec"
            with mock.patch.dict(sys.modules, modules), mock.patch.dict(os.environ, {"TAKI_BUILD_SOURCE": str(ROOT)}):
                exec(compile(spec.read_text(encoding="utf-8"), str(spec), "exec"), namespace)
            collected = [source for source, _ in analysis.call_args.kwargs["datas"] if source.startswith("/site/")]
            with self.subTest(system=system):
                self.assertEqual([source for source in collected if not source.endswith("data.txt")],
                                 ["/site/faster_whisper/assets/silero_vad_v6.onnx"])
                self.assertIn("/site/onnxruntime/assets/data.txt", collected)

    def test_notices_include_the_silero_license(self):
        import json
        builder = self.builder()
        with tempfile.TemporaryDirectory() as temporary:
            notices = Path(temporary) / "THIRD_PARTY_NOTICES"
            builder.write_notices(notices)
            self.assertIn("Silero Team", (notices / "silero-vad/LICENSE.txt").read_text(encoding="utf-8"))
            inventory = json.loads((notices / "inventory.json").read_text(encoding="utf-8"))
            self.assertIn("silero-vad", [item["name"] for item in inventory])

    def test_unsafe_version_cannot_enter_installer_definitions(self):
        builder = self.builder()
        self.assertEqual(builder.validate_version("1.2.3"), "1.2.3")
        for version in ('1.0\" /DInjected=yes', "../bad", "1.2", "1.2.3\n"):
            with self.assertRaises(ValueError):
                builder.validate_version(version)

    def test_build_is_explicitly_windows_only(self):
        builder = self.builder()
        with self.assertRaisesRegex(RuntimeError, "Windows x64"):
            builder.check_platform(platform_name="linux", machine="x86_64", python_version=(3, 12))

    def test_installer_uses_per_user_install_and_opt_in_startup(self):
        path = ROOT / "packaging/windows/taki.iss"
        self.assertTrue(path.is_file(), "Per-user installer is missing")
        source = path.read_text(encoding="utf-8-sig")
        self.assertIn("PrivilegesRequired=lowest", source)
        self.assertIn("{localappdata}\\Programs\\Taki", source)
        self.assertIn('Name: "startup";', source)
        self.assertIn('Flags: unchecked', source)
        self.assertNotIn("google_credentials", source)
        self.assertNotIn("[UninstallDelete]", source)
        self.assertIn("--initial-view escritorio", source)
        self.assertNotIn("--view escritorio", source)
        self.assertIn('Name: "{userstartup}\\Taki.lnk"; Tasks: not startup', source)

    def test_pyinstaller_spec_bundles_youtube_extension_and_notices(self):
        spec_path = ROOT / "packaging/windows/taki.spec"
        self.assertTrue(spec_path.is_file(), "PyInstaller spec is missing")
        spec_text = spec_path.read_text(encoding="utf-8")
        self.assertIn("extension/taki-yt", spec_text)
        self.assertIn("LICENSE", spec_text)
        self.assertIn("NOTICE", spec_text)
        self.assertIn("THIRD_PARTY_NOTICES.md", spec_text)
        self.assertNotIn("'piper'", spec_text)

    def test_atomic_json_write_fsyncs_writable_descriptor_for_windows(self):
        import json
        import os
        from unittest import mock
        from taki.persistencia import escribir_json_atomico

        modos = []
        fsync_real = os.fsync

        def _check_fsync(fd):
            try:
                import fcntl
                modos.append(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE)
            except ImportError:
                modos.append(None)
            return fsync_real(fd)

        with tempfile.TemporaryDirectory() as temporary:
            destino = Path(temporary) / "escritorio.json"
            with mock.patch("taki.persistencia.os.fsync", side_effect=_check_fsync):
                escribir_json_atomico(destino, {"vista": "ambos", "ok": True})
            self.assertEqual(json.loads(destino.read_text(encoding="utf-8")), {"vista": "ambos", "ok": True})
            self.assertEqual(len(modos), 1)
            if modos[0] is not None:
                self.assertIn(modos[0], (os.O_WRONLY, os.O_RDWR))
            restantes = list(Path(temporary).glob("*.tmp"))
            self.assertEqual(restantes, [])

    def test_frozen_desktop_stdio_initializes_all_streams_and_separates_engine_log(self):
        import sys
        from unittest import mock
        import taki_desktop

        with tempfile.TemporaryDirectory() as temporary:
            datos = Path(temporary) / "datos"
            for argv, expected_name in (
                (["Taki.exe", "--initial-view", "ambos"], "taki.log"),
                (["Taki.exe", "--engine", "--ui"], "taki-engine.log"),
            ):
                with self.subTest(argv=argv):
                    with mock.patch.object(sys, "stdin", None), \
                         mock.patch.object(sys, "stdout", None), \
                         mock.patch.object(sys, "stderr", None):
                        taki_desktop.configurar_stdio_empaquetado(datos, argv)
                        try:
                            self.assertIsNotNone(sys.stdin)
                            self.assertIsNotNone(sys.stdout)
                            self.assertIsNotNone(sys.stderr)
                            self.assertEqual(Path(sys.stdout.name).name, expected_name)
                            self.assertIs(sys.stdout, sys.stderr)
                        finally:
                            if sys.stdout is not None:
                                sys.stdout.close()
                            if sys.stdin is not None:
                                sys.stdin.close()


if __name__ == "__main__":
    unittest.main()
