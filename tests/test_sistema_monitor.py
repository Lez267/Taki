"""Pruebas del monitor de hardware (CPU, temperatura, RAM, disco, GPU y batería/escritorio)."""
from __future__ import annotations

import http.client
import json
import types
import unittest
from unittest.mock import patch

from taki.sistema_monitor import MonitorSistema
from taki.ui import TakiUI


class TestMonitorSistema(unittest.TestCase):
    def test_portatil_con_sensores_y_cache(self):
        monitor = MonitorSistema(ttl=10.0)
        fake_temp = types.SimpleNamespace(label="Package id 0", current=64.4)
        fake_nvme = types.SimpleNamespace(label="Composite", current=43.2)
        fake_bat = types.SimpleNamespace(percent=76.5, power_plugged=False, secsleft=5400)
        fake_ram = types.SimpleNamespace(percent=50.0, used=8 * 1024**3, total=16 * 1024**3, available=8 * 1024**3)
        fake_disk = types.SimpleNamespace(percent=40.0, used=200 * 1024**3, total=500 * 1024**3, free=300 * 1024**3)
        fake_freq = types.SimpleNamespace(current=2850.0)

        with patch("taki.sistema_monitor.psutil.cpu_percent", side_effect=[0.0, 31.2, 44.0]), \
             patch("taki.sistema_monitor.psutil.cpu_count", side_effect=lambda logical=True: 8 if logical else 4), \
             patch("taki.sistema_monitor.psutil.cpu_freq", return_value=fake_freq), \
             patch("taki.sistema_monitor.psutil.virtual_memory", return_value=fake_ram), \
             patch("taki.sistema_monitor.psutil.disk_usage", return_value=fake_disk), \
             patch("taki.sistema_monitor.psutil.sensors_battery", return_value=fake_bat), \
             patch("taki.sistema_monitor.psutil.sensors_temperatures", return_value={"coretemp": [fake_temp], "nvme": [fake_nvme]}, create=True), \
             patch("taki.sistema_monitor.shutil.which", return_value=None):
            snap1 = monitor.consultar()
            snap2 = monitor.consultar()
            snap3 = monitor.consultar(forzar=True)

        self.assertEqual(snap1["cpu"]["porcentaje"], 31.2)
        self.assertEqual(snap1["cpu"]["temperatura_c"], 64.4)
        self.assertEqual(snap1["cpu"]["frecuencia_mhz"], 2850)
        self.assertEqual(snap1["disco"]["temperatura_c"], 43.2)
        self.assertTrue(snap1["bateria"]["presente"])
        self.assertEqual(snap1["bateria"]["porcentaje"], 76.5)
        self.assertEqual(snap1["bateria"]["minutos_restantes"], 90)
        # Caché respetado en snap2; forzar=True actualiza en snap3
        self.assertEqual(snap2["cpu"]["porcentaje"], 31.2)
        self.assertEqual(snap3["cpu"]["porcentaje"], 44.0)
        self.assertEqual(snap3["cpu"]["historial"], [31.2, 44.0])

    def test_pc_escritorio_sin_bateria_ni_sensores_temperatura(self):
        monitor = MonitorSistema(ttl=0.2)
        fake_ram = types.SimpleNamespace(percent=35.0, used=11 * 1024**3, total=32 * 1024**3, available=21 * 1024**3)
        fake_disk = types.SimpleNamespace(percent=60.0, used=600 * 1024**3, total=1000 * 1024**3, free=400 * 1024**3)

        with patch("taki.sistema_monitor.psutil.cpu_percent", return_value=14.0), \
             patch("taki.sistema_monitor.psutil.virtual_memory", return_value=fake_ram), \
             patch("taki.sistema_monitor.psutil.disk_usage", return_value=fake_disk), \
             patch("taki.sistema_monitor.psutil.sensors_battery", return_value=None), \
             patch("taki.sistema_monitor.hasattr", return_value=False), \
             patch("taki.sistema_monitor.shutil.which", return_value=None), \
             patch("taki.sistema_monitor.platform.system", return_value="Windows"):
            snap = monitor.consultar(forzar=True)

        self.assertFalse(snap["bateria"]["presente"])
        self.assertEqual(snap["bateria"]["modo"], "escritorio")
        self.assertIsNone(snap["bateria"]["porcentaje"])
        self.assertIsNone(snap["cpu"]["temperatura_c"])
        self.assertFalse(snap["gpu"]["disponible"])

    def test_gpu_nvidia_via_nvidia_smi(self):
        monitor = MonitorSistema(ttl=0.2)
        with patch("taki.sistema_monitor.shutil.which", side_effect=lambda cmd: "/usr/bin/nvidia-smi" if cmd == "nvidia-smi" else None), \
             patch("taki.sistema_monitor.subprocess.check_output", return_value="NVIDIA GeForce RTX 4070, 42, 61, 3072, 12288\n"):
            gpu = monitor._leer_gpu(None)

        self.assertTrue(gpu["disponible"])
        self.assertEqual(gpu["nombre"], "NVIDIA GeForce RTX 4070")
        self.assertEqual(gpu["porcentaje"], 42.0)
        self.assertEqual(gpu["temperatura_c"], 61.0)
        self.assertEqual(gpu["vram_usada_gb"], 3.0)
        self.assertEqual(gpu["vram_total_gb"], 12.0)

    def test_endpoint_http_sistema(self):
        sample = {"cpu": {"porcentaje": 19.5}, "bateria": {"presente": False, "modo": "escritorio"}}
        ui = TakiUI(
            meta="test",
            on_texto=lambda _: None,
            on_callar=lambda: None,
            get_sistema=lambda: sample,
            puerto=0,
        )
        ui.iniciar(abrir_ventana=False)
        try:
            conn = http.client.HTTPConnection("127.0.0.1", ui.puerto, timeout=3)
            conn.request("GET", "/sistema", headers={"X-Taki-Isla-Token": ui.clave})
            res = conn.getresponse()
            body = json.loads(res.read().decode("utf-8"))
            conn.close()
        finally:
            ui.cerrar()

        self.assertEqual(res.status, 200)
        self.assertEqual(body, sample)


if __name__ == "__main__":
    unittest.main()
