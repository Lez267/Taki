"""Identificación de componentes en Windows y Linux a partir de lo que publica cada sistema."""
import os
import struct
import subprocess
import time
import types
import unittest
from unittest.mock import patch

from taki import componentes, sistema_windows
from taki.sistema_monitor import MonitorSistema


def modulo_ram(tamano_mb, tipo, velocidad, configurada, fabricante=b"Samsung", mecanismo=17):
    cuerpo = bytearray(0x28)
    cuerpo[0], cuerpo[1] = mecanismo, len(cuerpo)
    struct.pack_into("<H", cuerpo, 0x0C, min(tamano_mb, 0x7FFF))
    struct.pack_into("<I", cuerpo, 0x1C, tamano_mb if tamano_mb >= 0x7FFF else 0)
    cuerpo[0x12], cuerpo[0x17] = tipo, 1
    struct.pack_into("<H", cuerpo, 0x15, velocidad)
    struct.pack_into("<H", cuerpo, 0x20, configurada)
    return bytes(cuerpo) + fabricante + b"\0\0"


class NombresTests(unittest.TestCase):
    def test_cpu_names_lose_only_the_noise(self):
        casos = {
            "13th Gen Intel(R) Core(TM) i5-13450HX": "Intel Core i5-13450HX",
            "Intel(R) Core(TM) i7-8550U CPU @ 1.80GHz": "Intel Core i7-8550U",
            "AMD Ryzen 7 5800H with Radeon Graphics": "AMD Ryzen 7 5800H",
            "AMD Ryzen 5 5600X 6-Core Processor             ": "AMD Ryzen 5 5600X",
        }
        for original, esperado in casos.items():
            with self.subTest(original):
                self.assertEqual(componentes.limpiar_cpu(original), esperado)

    def test_lspci_uses_the_commercial_name(self):
        gpus = componentes.interpretar_lspci(
            "00:02.0 VGA compatible controller: Intel Corporation Raptor Lake-S UHD Graphics (rev 04)\n"
            "01:00.0 VGA compatible controller: NVIDIA Corporation GB207M [GeForce RTX 5050 Max-Q / Mobile] (rev a1)\n"
            "03:00.0 VGA compatible controller: Advanced Micro Devices, Inc. [AMD/ATI] Navi 23 [Radeon RX 6600] (rev c7)\n"
            "04:00.0 Audio device: NVIDIA Corporation Device 22eb\n")
        self.assertEqual([(g["nombre"], g["dedicada"]) for g in gpus], [
            ("Intel Raptor Lake-S UHD Graphics", False),
            ("NVIDIA GeForce RTX 5050 Max-Q / Mobile", True),
            ("AMD Radeon RX 6600", True)])

    def test_computer_name_skips_manufacturer_placeholders(self):
        self.assertEqual(componentes._modelo_equipo("LENOVO", "83JE", "LOQ 15IRX10", ""), "LENOVO LOQ 15IRX10")
        self.assertEqual(componentes._modelo_equipo("System manufacturer", "System Product Name", "", "ASUS B550"), "ASUS B550")
        self.assertEqual(componentes._modelo_equipo("HP", "HP Victus 15", "", ""), "HP Victus 15")


class MemoriaTests(unittest.TestCase):
    def test_smbios_reads_type_and_real_speed_and_ignores_empty_slots(self):
        tabla = (modulo_ram(4096, 0x22, 9999, 9999, mecanismo=16) + modulo_ram(16384, 0x22, 5600, 4800)
                 + modulo_ram(0, 2, 0, 0) + modulo_ram(49152, 0x22, 5600, 5200) + b"\x7f\x04\0\0\0\0")
        self.assertEqual(componentes.interpretar_smbios(tabla), {
            "tipo": "DDR5", "velocidad_mts": 4800, "fabricante": "Samsung", "modulos": 2, "ranuras": 3})

    def test_truncated_or_empty_smbios_is_harmless(self):
        tabla = modulo_ram(16384, 0x1A, 3200, 3200)
        for corte in range(0, len(tabla) - 1):
            self.assertEqual(componentes.interpretar_smbios(tabla[:corte]), {})

    def test_udev_reports_the_same_without_root(self):
        texto = ("E:MEMORY_ARRAY_NUM_DEVICES=2\nE:MEMORY_DEVICE_0_SIZE=17179869184\nE:MEMORY_DEVICE_0_TYPE=DDR5\n"
                 "E:MEMORY_DEVICE_0_SPEED_MTS=5600\nE:MEMORY_DEVICE_0_CONFIGURED_SPEED_MTS=4800\n"
                 "E:MEMORY_DEVICE_0_MANUFACTURER=Samsung\nE:MEMORY_DEVICE_1_PRESENT=0\nE:MEMORY_DEVICE_1_TYPE=Unknown\n")
        self.assertEqual(componentes.interpretar_udev_ram(texto), {
            "tipo": "DDR5", "velocidad_mts": 4800, "fabricante": "Samsung", "modulos": 1, "ranuras": 2})


class WindowsTests(unittest.TestCase):
    REGISTRO = {
        r"HARDWARE\DESCRIPTION\System\CentralProcessor\0": {"ProcessorNameString": "13th Gen Intel(R) Core(TM) i5-13450HX"},
        r"HARDWARE\DESCRIPTION\System\BIOS": {"SystemManufacturer": "LENOVO", "SystemProductName": "83JE", "SystemVersion": "LOQ 15IRX10"},
        r"SOFTWARE\Microsoft\Windows NT\CurrentVersion": {"ProductName": "Windows 10 Home", "DisplayVersion": "24H2", "CurrentBuild": "26100"},
        sistema_windows._CLASE_PANTALLA + r"\0000": {"DriverDesc": "Intel(R) UHD Graphics", "MatchingDeviceId": r"PCI\VEN_8086&DEV_A78B",
                                                      "HardwareInformation.qwMemorySize": 128 * 1024**2},
        sistema_windows._CLASE_PANTALLA + r"\0001": {"DriverDesc": "NVIDIA GeForce RTX 5050 Laptop GPU", "MatchingDeviceId": r"pci\ven_10de&dev_2d98",
                                                      "HardwareInformation.qwMemorySize": (8 * 1024**3).to_bytes(8, "little")},
        sistema_windows._CLASE_PANTALLA + r"\0002": {"DriverDesc": "Monitor virtual", "MatchingDeviceId": r"root\virtual"},
    }

    def test_registry_identifies_the_computer(self):
        with patch.object(sistema_windows, "_registro", side_effect=lambda ruta, *_: self.REGISTRO.get(ruta, {})), \
             patch.object(sistema_windows, "tabla_smbios", return_value=modulo_ram(16384, 0x22, 5600, 4800)), \
             patch.object(sistema_windows, "disco", side_effect=RuntimeError), \
             patch("taki.componentes.platform.system", return_value="Windows"):
            pc = componentes.leer_componentes("C:\\")
        self.assertEqual((pc["cpu"], pc["equipo"], pc["sistema"]),
                         ("Intel Core i5-13450HX", "LENOVO LOQ 15IRX10", "Windows 11 Home 24H2"))
        self.assertEqual([(g["nombre"], g["dedicada"], g["vram_total_gb"]) for g in pc["gpus"]],
                         [("NVIDIA GeForce RTX 5050 Laptop GPU", True, 8.0), ("Intel(R) UHD Graphics", False, 0.1)])
        self.assertEqual((pc["ram"]["tipo"], pc["disco"]), ("DDR5", {}))

    def test_storage_answers(self):
        crudo = bytearray(40) + b"NVMe\0Micron 2400\0"
        struct.pack_into("<II", crudo, 12, 40, 45)
        struct.pack_into("<I", crudo, 28, 17)
        self.assertEqual(sistema_windows.interpretar_disco(bytes(crudo)), {"modelo": "Micron 2400", "bus": "NVMe"})
        temperatura = bytearray(40)
        struct.pack_into("<H", temperatura, 12, 1)
        struct.pack_into("<h", temperatura, 26, 41)
        self.assertEqual(sistema_windows.interpretar_temperatura_disco(bytes(temperatura)), 41.0)
        self.assertIsNone(sistema_windows.interpretar_temperatura_disco(b""))

    def test_fixed_thermal_zone_is_not_shown_as_a_temperature(self):
        self.assertIsNone(sistema_windows.temperatura_zonas([3010]))
        self.assertEqual(sistema_windows.temperatura_zonas([3010, 3312]), 58.1)

    def test_gpu_usage_adds_processes_and_takes_the_busiest_engine(self):
        motor = "pid_{}_luid_0x0_0x1_phys_0_eng_{}_engtype_{}"
        self.assertEqual(sistema_windows.uso_por_motores([
            (motor.format(1, 0, "3D"), 20.0), (motor.format(2, 0, "3D"), 15.5), (motor.format(1, 1, "Copy"), 30.0)]), 35.5)
        self.assertIsNone(sistema_windows.uso_por_motores([]))


@unittest.skipUnless(os.name == "nt", "Consulta las API reales de Windows")
class WindowsRealTests(unittest.TestCase):
    def test_real_windows_answers_without_administrator(self):
        pc = componentes.leer_componentes("C:\\")
        self.assertTrue(pc["cpu"])
        self.assertIn("Windows", pc["sistema"])
        self.assertTrue(sistema_windows.tabla_smbios())
        self.assertTrue(sistema_windows.disco("C:\\").get("modelo"))
        contador = sistema_windows.ContadorRendimiento(r"\Processor(*)\% Processor Time")
        contador.leer()
        time.sleep(0.2)
        self.assertIn("_Total", dict(contador.leer()))
        self.assertIn("nombre", MonitorSistema().consultar()["gpu"])


class NvidiaTests(unittest.TestCase):
    def test_a_sleeping_card_is_retried_instead_of_forgotten(self):
        monitor = MonitorSistema()
        reloj = [100.0]
        respuestas = [subprocess.TimeoutExpired("nvidia-smi", 4)] * 4 + [
            "NVIDIA GeForce RTX 5050 Laptop GPU, 7, 48, 512, 8151, 572.83, 9.41\n"]
        with patch("taki.sistema_monitor.shutil.which", return_value="nvidia-smi"), \
             patch("taki.sistema_monitor.time", types.SimpleNamespace(monotonic=lambda: reloj[0])), \
             patch("taki.sistema_monitor.subprocess.check_output", side_effect=respuestas) as orden:
            for _ in range(4):
                self.assertIsNone(monitor._leer_nvidia(None))
                self.assertIsNone(monitor._leer_nvidia(None))  # En pausa: no vuelve a lanzar el proceso.
                reloj[0] += 61
            gpu = monitor._leer_nvidia(None)
        self.assertEqual(orden.call_count, 5)
        self.assertEqual((gpu["nombre"], gpu["temperatura_c"], gpu["controlador"], gpu["consumo_w"]),
                         ("NVIDIA GeForce RTX 5050 Laptop GPU", 48.0, "572.83", 9.4))

    def test_unreported_fields_stay_empty(self):
        monitor = MonitorSistema()
        with patch("taki.sistema_monitor.shutil.which", return_value="nvidia-smi"), \
             patch("taki.sistema_monitor.subprocess.check_output", return_value="NVIDIA T400, [N/A], 40, 100, 2048, 551.2, [N/A]\n"):
            gpu = monitor._leer_nvidia(None)
        self.assertEqual((gpu["porcentaje"], gpu["temperatura_c"], gpu["consumo_w"]), (None, 40.0, None))

    def test_same_card_is_not_listed_twice(self):
        self.assertTrue(MonitorSistema._misma_gpu("NVIDIA GeForce RTX 5050 Laptop GPU", "NVIDIA GeForce RTX 5050 Max-Q / Mobile"))
        self.assertFalse(MonitorSistema._misma_gpu("NVIDIA GeForce RTX 5050", "NVIDIA GeForce RTX 5060"))


if __name__ == "__main__":
    unittest.main()
