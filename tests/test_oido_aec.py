"""Pruebas de perfiles adaptativos de Whisper y cancelación de eco PipeWire AEC."""
import unittest
from unittest.mock import MagicMock

from taki.aec import CanceladorEcoPipeWire, aec_disponible
from taki.oido import Oido, resolver_perfil_oido


class OidoPerfilesYAecTests(unittest.TestCase):
    def test_perfil_auto_se_adapta_al_hardware(self):
        modesta = resolver_perfil_oido("auto", hardware={"cpus": 4, "ram_gb": 4.0, "cuda": False})
        self.assertEqual((modesta["modelo"], modesta["dispositivo"]), ("base", "cpu"))

        media = resolver_perfil_oido("auto", hardware={"cpus": 10, "ram_gb": 15.3, "cuda": False})
        self.assertEqual((media["modelo"], media["dispositivo"]), ("small", "cpu"))

        gpu = resolver_perfil_oido("auto", hardware={"cpus": 8, "ram_gb": 16.0, "cuda": True})
        self.assertEqual((gpu["modelo"], gpu["dispositivo"]), ("large-v3-turbo", "cuda"))

    def test_perfiles_manuales_respetan_eleccion(self):
        hw_cpu = {"cpus": 10, "ram_gb": 15.3, "cuda": False}
        self.assertEqual(resolver_perfil_oido("ligero", hardware=hw_cpu)["modelo"], "base")
        self.assertEqual(resolver_perfil_oido("equilibrado", hardware=hw_cpu)["modelo"], "small")
        self.assertEqual(resolver_perfil_oido("preciso", hardware=hw_cpu)["modelo"], "large-v3-turbo")

        hw_low = {"cpus": 4, "ram_gb": 6.0, "cuda": False}
        self.assertEqual(resolver_perfil_oido("preciso", hardware=hw_low)["modelo"], "small")

    def test_oido_recarga_modelo_y_conmuta_aec_en_caliente(self):
        aec_mock = MagicMock()
        aec_mock.fuente = "taki_aec_source"
        aec_mock.estado.return_value = {"disponible": True, "activo": True, "fuente": "taki_aec_source", "motivo": "OK"}

        ear = Oido(perfil="ligero", cancelacion_eco=False, contexto_musical="Khea, Bizarrap", aec=aec_mock)
        self.assertEqual(ear.modelo_nombre, "base")
        self.assertNotIn("Bizarrap", ear._construir_prompt())
        self.assertIn("Taki", ear._construir_prompt())
        ear._whisper = object()

        ear.configurar_microfono(perfil="equilibrado", cancelacion_eco=True)
        self.assertEqual(ear.modelo_nombre, "small")
        self.assertIsNone(ear._whisper)
        aec_mock.activar.assert_called_once()
        self.assertEqual(ear.fuente_aec_activa(), "taki_aec_source")

        ear.configurar_microfono(cancelacion_eco=False)
        aec_mock.desactivar.assert_called_once()
        self.assertEqual(ear.fuente_aec_activa(), "")
        ear.cerrar()
        aec_mock.cerrar.assert_called_once()

    def test_configuracion_pipewire_aec_usa_supresion_ruido_sin_agc(self):
        from taki.aec import _PIPEWIRE_AEC_CONF
        self.assertIn("webrtc.noise_suppression = true", _PIPEWIRE_AEC_CONF)
        self.assertIn("webrtc.gain_control = false", _PIPEWIRE_AEC_CONF)
        self.assertIn("webrtc.extended_filter = false", _PIPEWIRE_AEC_CONF)
        self.assertIn("webrtc.high_pass_filter = true", _PIPEWIRE_AEC_CONF)

    def test_aec_en_windows_reporta_no_disponible_sin_error(self):
        ok, motivo = aec_disponible(sistema="Windows")
        self.assertFalse(ok)
        self.assertIn("PipeWire", motivo)
        mgr = CanceladorEcoPipeWire(sistema="Windows")
        self.assertFalse(mgr.activar())
        self.assertFalse(mgr.activo)
        mgr.cerrar()


if __name__ == "__main__":
    unittest.main()
