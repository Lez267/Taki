"""Native shell boundaries: geometry, trusted URLs, ownership and safe demo."""
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class IslaTests(unittest.TestCase):
    def test_geometry_centers_on_selected_monitor_and_caps_untrusted_sizes(self):
        from taki.isla import island_geometry
        self.assertEqual(island_geometry((1920, 40, 1280, 900), 480, 140), (2320, 52, 480, 140))
        self.assertEqual(island_geometry((-800, 0, 800, 600), 50000, 50000), (-800, 12, 800, 588))
        self.assertEqual(island_geometry((0, 0, 180, 50), -1, -4), (0, 0, 180, 50))

    def test_geometry_top_flush_sticks_to_top_edge_for_notch(self):
        from taki.isla import island_geometry
        self.assertEqual(
            island_geometry((0, 32, 1920, 1048), 296, 48, top_flush=True),
            (812, 32, 296, 48),
        )
        self.assertEqual(
            island_geometry((1920, 0, 1280, 720), 624, 680, top_flush=True),
            (2248, 0, 624, 680),
        )

    def test_manual_position_is_clamped_to_selected_monitor(self):
        from taki.isla import island_geometry
        self.assertEqual(island_geometry((-800,40,800,600),480,200,{'posicion':'manual','posicion_x':99,'posicion_y':20}),(-701,60,480,200))
        self.assertEqual(island_geometry((1920,0,1280,720),480,200,{'posicion':'manual','posicion_x':9999,'posicion_y':9999}),(2720,520,480,200))

    def test_url_accepts_only_explicit_loopback_island_and_normalizes_localhost(self):
        from taki.isla import island_url, panel_url
        self.assertEqual(island_url('http://localhost:8765'), 'http://127.0.0.1:8765/isla')
        self.assertEqual(island_url('http://[::1]:8765/isla?demo=1'), 'http://[::1]:8765/isla?demo=1')
        self.assertEqual(panel_url('http://127.0.0.1:8765/isla?demo=1'), 'http://127.0.0.1:8765/')
        for url in ('https://127.0.0.1:8765/isla', 'http://example.com:8765/isla',
                    'http://127.0.0.1.evil:8765/isla', 'http://user@127.0.0.1:8765/isla',
                    'file:///etc/passwd', 'http://127.0.0.1:8765/panel',
                    'http://127.0.0.1/isla', 'http://127.0.0.1:8765/isla#x',
                    'http://127.0.0.1:8765/isla?x=1'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                island_url(url)

    def test_owned_child_arguments_cannot_override_ui_port_or_inject_shell(self):
        from taki.isla import child_command
        self.assertEqual(child_command(9012, ['--silencio']),
                         [sys.executable, '-m', 'taki.app', '--ui', '--sin-ventana', '--puerto', '9012', '--silencio'])
        for extra in (['--puerto', '80'], ['--puerto=80'], ['--sin-ui'], ['--isla'], ['--pulsar'], ['--texto'],
                      ['--desconocida'], ['suelto'], ['--silencio; reboot'], ['--permisos'], ['--permisos', 'root'],
                      ['--permisos=root'], ['--silencio=1']):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                child_command(9012, extra)

    def test_engine_accepts_only_its_documented_options(self):
        from taki.isla import engine_options
        self.assertEqual(engine_options([]), [])
        self.assertEqual(engine_options(['--unificado', '--silencio', '--bajo-consumo']),
                         ['--unificado', '--silencio', '--bajo-consumo'])
        for extra in (['--permisos', 'consulta'], ['--permisos=consulta']):
            with self.subTest(extra=extra):
                self.assertEqual(engine_options(extra), ['--permisos', 'consulta'])

    def test_health_requires_proof_without_revealing_the_key(self):
        from taki import acceso
        from taki.isla import probe_health
        seen = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, str(self.headers)))
                reto = self.path.partition('reto=')[2]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({'taki': True, 'prueba': acceso.probar('owned-child', port, reto)}).encode())
            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        port = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'http://127.0.0.1:{port}'
            self.assertTrue(probe_health(origin, 'owned-child'))
            self.assertFalse(probe_health(origin, 'stale-other-child'))
            self.assertFalse(probe_health(origin, ''))
            port += 1  # La prueba de otro motor no sirve en este puerto.
            self.assertFalse(probe_health(origin, 'owned-child'))
            self.assertNotIn('owned-child', repr(seen))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_demo_server_serves_only_frontend_and_rejects_all_actions(self):
        from taki.isla import DemoServer
        with tempfile.TemporaryDirectory() as directory:
            assets = Path(directory)
            (assets / 'isla.html').write_text('<h1>Preview</h1>')
            (assets / 'isla.js').write_text('/* preview */')
            (assets / '.env').write_text('SECRET=not-public')
            with DemoServer(assets) as demo:
                conn = http.client.HTTPConnection('127.0.0.1', demo.port, timeout=2)
                for path, expected in (('/isla?demo=1', 200), ('/assets/isla.js', 200),
                                       ('/assets/.env', 404), ('/assets/../.env', 404),
                                       ('/estado', 404), ('/', 404)):
                    conn.request('GET', path)
                    response = conn.getresponse()
                    self.assertEqual(response.status, expected, path)
                    response.read()
                conn.request('POST', '/texto', body=b'{"texto":"do something"}')
                response = conn.getresponse()
                self.assertEqual(response.status, 405)
                response.read()
                conn.close()

    def test_quit_terminates_only_the_owned_child(self):
        from taki.isla import stop_child
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
        try:
            stop_child(child)
            self.assertIsNotNone(child.poll())
            stop_child(child)  # Already-exited processes remain safe to clean up.
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()

    def test_help_does_not_import_desktop_or_assistant_dependencies(self):
        result = subprocess.run([sys.executable, '-S', '-m', 'taki.isla', '--help'],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--demo', result.stdout)

    def test_child_popen_kwargs_avoids_partial_stdio_on_windows_and_frozen(self):
        from unittest import mock
        import taki.isla as isla

        with mock.patch.object(isla.os, 'name', 'nt'), \
             mock.patch.object(isla.subprocess, 'CREATE_NO_WINDOW', 0x08000000, create=True):
            kw = isla._child_popen_kwargs({'A': '1'})
        self.assertEqual(kw['stdin'], subprocess.DEVNULL)
        self.assertEqual(kw['stdout'], subprocess.DEVNULL)
        self.assertEqual(kw['stderr'], subprocess.DEVNULL)
        self.assertEqual(kw['creationflags'], 0x08000000)

        with mock.patch.object(isla.os, 'name', 'posix'), \
             mock.patch.object(isla.sys, 'frozen', True, create=True):
            kw_frozen = isla._child_popen_kwargs({'A': '1'})
        self.assertEqual(kw_frozen['stdin'], subprocess.DEVNULL)
        self.assertEqual(kw_frozen['stdout'], subprocess.DEVNULL)
        self.assertEqual(kw_frozen['stderr'], subprocess.DEVNULL)
        self.assertNotIn('creationflags', kw_frozen)

    def test_engine_errors_reach_the_log_named_in_the_message(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        import taki.isla as isla

        script = "import sys;print('conversación privada');sys.stderr.write('fallo del motor\\n');sys.exit(3)"
        with tempfile.TemporaryDirectory() as directory, \
             mock.patch.object(isla, 'DATOS_DIR', Path(directory)), \
             mock.patch.object(isla.sys, 'frozen', True, create=True), \
             mock.patch.object(isla, 'child_command', return_value=[sys.executable, '-c', script]):
            log = Path(directory) / 'taki-engine.log'
            log.write_bytes(b'x' * (isla.ENGINE_LOG_MAX_BYTES + 1))
            with self.assertRaises(RuntimeError) as error:
                isla.launch_child([], timeout=15)
            self.assertIn(str(log), str(error.exception))
            contenido = log.read_text(encoding='utf-8')
            self.assertIn('fallo del motor', contenido)
            self.assertNotIn('conversación privada', contenido)
            self.assertTrue((Path(directory) / 'taki-engine.log.1').is_file())
            if os.name == 'posix':
                self.assertEqual(log.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
