"""Persistent voice settings use only an injected credential store in tests."""
import json
import tempfile
import unittest
from pathlib import Path

from taki.voz_config import ErrorConfiguracionVoz, ServicioVoz, AlmacenCredenciales


class AlmacenFalso:
    def __init__(self):
        self.key = None
    def obtener(self):
        return self.key
    def guardar(self, key):
        self.key = key
    def borrar(self):
        self.key = None


class VozFalsa:
    engine = "edge"
    voice = "es-MX-JorgeNeural"
    rate = "+5%"
    pitch = "-3Hz"
    elevenlabs_voice_id = ""
    def __init__(self):
        self.applied = None
        self.spoken = []
    def aplicar_configuracion(self, opciones, api_key="", cliente_elevenlabs=None):
        self.applied = dict(opciones)
        self.applied_key = api_key
        self.client = cliente_elevenlabs
    def hablar(self, text):
        self.spoken.append(text)


class ClienteFalso:
    def __init__(self):
        self.calls = []
    def listar_voces(self, key, **kwargs):
        self.calls.append((key, kwargs))
        return {"voces": [{"voice_id": "voice123", "nombre": "Lucía"}], "hay_mas": False, "siguiente": None}


class ConfiguracionVozTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "voz.json"
        self.store = AlmacenFalso()
        self.voz = VozFalsa()
        self.client = ClienteFalso()
        self.service = ServicioVoz(self.voz, self.path, almacen=self.store, cliente=self.client)

    def test_guardar_clave_en_almacen_sin_serializarla_y_recuperar_opciones(self):
        result = self.service.actualizar({"engine": "elevenlabs", "elevenlabs_voice_id": "voice123", "api_key": "unit-secret"})
        self.assertTrue(result["api_key_guardada"])
        self.assertNotIn("api_key", result)
        self.assertNotIn("unit-secret", self.path.read_text())
        self.assertEqual(self.store.key, "unit-secret")
        self.assertEqual(self.voz.applied_key, "unit-secret")
        next_service = ServicioVoz(VozFalsa(), self.path, almacen=self.store, cliente=self.client)
        self.assertEqual(next_service.configuracion()["engine"], "elevenlabs")
        self.assertEqual(next_service.configuracion()["elevenlabs_voice_id"], "voice123")
        self.assertEqual(self.client.calls, [])
        self.assertEqual(self.voz.spoken, [])

    def test_borrar_clave_y_cambiar_a_edge_sin_llamadas_ocultas(self):
        self.service.actualizar({"api_key": "unit-secret"})
        result = self.service.actualizar({"engine": "edge", "borrar_api_key": True})
        self.assertFalse(result["api_key_guardada"])
        self.assertIsNone(self.store.key)
        self.assertEqual(self.voz.applied_key, "")
        self.assertEqual(self.client.calls, [])

    def test_validacion_no_persiste_ni_cambia_estado_parcial(self):
        original = self.service.configuracion()
        for changes in ({"engine": "unknown"}, {"rate": "+999%"}, {"rate": None}, {"rate": 5}, {"pitch": []}, {"pitch": "x"}, {"elevenlabs_voice_id": "../x"}, {"api_key_guardada": True}, {"api_key": None}, {"api_key": "x\r\nInjected: y"}, {"engine": "elevenlabs"}, {"borrar_api_key": "yes"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.service.actualizar(changes)
            self.assertEqual(self.service.configuracion(), original)
            self.assertFalse(self.path.exists())

    def test_almacen_roto_no_cae_a_archivo_plaintext(self):
        def broken(key):
            raise RuntimeError("unit-secret")
        self.store.guardar = broken
        with self.assertRaises(ErrorConfiguracionVoz) as raised:
            self.service.actualizar({"api_key": "unit-secret"})
        self.assertNotIn("unit-secret", str(raised.exception))
        self.assertFalse(self.path.exists())
        self.assertFalse(self.service.configuracion()["api_key_guardada"])

    def test_listar_y_probar_solo_por_solicitud_explicita(self):
        self.service.actualizar({"engine": "elevenlabs", "elevenlabs_voice_id": "voice123", "api_key": "unit-secret"})
        self.assertEqual(self.service.listar_voces({"page_size": 50})["voces"][0]["nombre"], "Lucía")
        self.assertEqual(self.client.calls, [("unit-secret", {"cursor": None, "page_size": 50})])
        self.assertEqual(self.service.probar({"texto": "Hola Taki"}), {"ok": True})
        self.assertEqual(self.voz.spoken, ["Hola Taki"])

    def test_archivo_persistido_no_puede_inyectar_una_clave(self):
        self.path.write_text(json.dumps({"engine": "edge", "api_key": "injected-secret", "voice": "es-MX-DaliaNeural"}))
        service = ServicioVoz(VozFalsa(), self.path, almacen=self.store, cliente=self.client)
        self.assertNotIn("injected-secret", json.dumps(service.configuracion()))
        self.assertFalse(service.configuracion()["api_key_guardada"])

    def test_almacen_os_rechaza_backend_de_texto_plano(self):
        class PlainBackend:
            __module__ = "keyrings.alt.file"
        with self.assertRaises(ErrorConfiguracionVoz):
            AlmacenCredenciales(backend=PlainBackend())


class VozRuntimeTests(unittest.TestCase):
    def test_elevenlabs_usa_clave_y_voz_guardadas_en_la_ruta_compartida(self):
        from taki.voz import Voz
        from unittest.mock import patch
        class Client:
            def sintetizar(self, text, identifier, key):
                self.request = (text, identifier, key)
                return b"ID3fake"
        client = Client()
        voice = Voz()
        voice.aplicar_configuracion({"engine": "elevenlabs", "voice": voice.voice, "rate": voice.rate, "pitch": voice.pitch, "elevenlabs_voice_id": "voice123"}, api_key="unit-secret", cliente_elevenlabs=client)
        played = []
        with patch.object(voice, "_reproducir_archivo", side_effect=lambda path: played.append(path.read_bytes())):
            with voice.preparar("**Hola**") as play:
                self.assertIsNotNone(play)
                play()
        self.assertEqual(client.request, ("Hola", "voice123", "unit-secret"))
        self.assertEqual(played, [b"ID3fake"])

    def test_error_elevenlabs_no_usa_edge_como_respaldo(self):
        from taki.voz import Voz
        from taki.elevenlabs import ErrorElevenLabs
        from unittest.mock import patch
        class Client:
            def sintetizar(self, *args):
                raise ErrorElevenLabs("Sin créditos")
        voice = Voz()
        voice.aplicar_configuracion({"engine": "elevenlabs", "voice": voice.voice, "rate": voice.rate, "pitch": voice.pitch, "elevenlabs_voice_id": "voice123"}, api_key="unit-secret", cliente_elevenlabs=Client())
        with patch.object(voice, "_generar_mp3") as edge, patch.object(voice, "_reproducir_archivo") as play:
            self.assertFalse(voice.hablar("Hola"))
        edge.assert_not_called()
        play.assert_not_called()

    def test_cambiar_configuracion_durante_sintesis_descarta_audio_anterior(self):
        from taki.voz import Voz
        from unittest.mock import patch
        voice = Voz()
        class Client:
            def sintetizar(self, text, identifier, key):
                self.request = (identifier, key)
                voice.aplicar_configuracion({"engine": "edge", "voice": "es-MX-DaliaNeural", "rate": "+5%", "pitch": "-3Hz", "elevenlabs_voice_id": "other123"}, api_key="other-secret", cliente_elevenlabs=self)
                return b"ID3old"
        client = Client()
        voice.aplicar_configuracion({"engine": "elevenlabs", "voice": voice.voice, "rate": voice.rate, "pitch": voice.pitch, "elevenlabs_voice_id": "voice123"}, api_key="unit-secret", cliente_elevenlabs=client)
        with patch.object(voice, "_generar_mp3") as edge, patch.object(voice, "_reproducir_archivo") as play:
            self.assertFalse(voice.hablar("Hola"))
        self.assertEqual(client.request, ("voice123", "unit-secret"))
        edge.assert_not_called()
        play.assert_not_called()


if __name__ == "__main__":
    unittest.main()
