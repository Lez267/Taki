"""Offline transport contracts: no credentials, network, or audio devices."""
import io
import json
import unittest
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from taki.elevenlabs import ClienteElevenLabs, ErrorElevenLabs


class Respuesta(io.BytesIO):
    def __init__(self, body, content_type="audio/mpeg"):
        super().__init__(body)
        self.headers = {"Content-Type": content_type}
        self.status = 200


class Transporte:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request, timeout))
        if self.error:
            raise self.error
        return self.response


class ElevenLabsTests(unittest.TestCase):
    def test_sintesis_emite_contrato_oficial_y_devuelve_mp3(self):
        transport = Transporte(Respuesta(b"ID3audio"))
        client = ClienteElevenLabs(opener=transport)
        audio = client.sintetizar("Hola México", "Voice_123", "test-secret")
        self.assertEqual(audio, b"ID3audio")
        request, timeout = transport.calls[0]
        self.assertEqual(request.full_url, "https://api.elevenlabs.io/v1/text-to-speech/Voice_123?output_format=mp3_44100_128")
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.get_header("Xi-api-key"), "test-secret")
        self.assertEqual(json.loads(request.data), {"text": "Hola México", "model_id": "eleven_multilingual_v2"})
        self.assertGreater(timeout, 0)
        self.assertLessEqual(timeout, 30)

    def test_lista_voces_paginada_solo_expone_campos_necesarios(self):
        payload = {"voices": [{"voice_id": "voice123", "name": "Lucía", "preview_url": "https://ignored.example"}], "has_more": True, "next_page_token": "next/+="}
        transport = Transporte(Respuesta(json.dumps(payload).encode(), "application/json"))
        client = ClienteElevenLabs(opener=transport)
        self.assertEqual(client.listar_voces("test-secret", cursor="page/+", page_size=100), {"voces": [{"voice_id": "voice123", "nombre": "Lucía"}], "hay_mas": True, "siguiente": "next/+="})
        request, _ = transport.calls[0]
        self.assertEqual(urlsplit(request.full_url).path, "/v2/voices")
        self.assertEqual(parse_qs(urlsplit(request.full_url).query), {"page_size": ["100"], "next_page_token": ["page/+"]})
        self.assertEqual(request.method, "GET")

    def test_rechaza_path_injection_y_entradas_fuera_de_limites_sin_red(self):
        transport = Transporte()
        client = ClienteElevenLabs(opener=transport)
        for voice in ("../secret", "x?key=y", "x/y", "a" * 129, ""):
            with self.subTest(voice=voice), self.assertRaises(ValueError):
                client.sintetizar("Hola", voice, "test-secret")
        for size in (0, 101, True, "10"):
            with self.subTest(size=size), self.assertRaises(ValueError):
                client.listar_voces("test-secret", page_size=size)
        self.assertEqual(transport.calls, [])

    def test_errores_de_red_y_http_no_filtran_clave_ni_cuerpo(self):
        for error in (HTTPError("https://api.elevenlabs.io", 401, "test-secret", {}, io.BytesIO(b"private raw provider body")), URLError("test-secret")):
            with self.subTest(error=type(error).__name__):
                client = ClienteElevenLabs(opener=Transporte(error=error))
                with self.assertRaises(ErrorElevenLabs) as raised:
                    client.sintetizar("private text", "voice123", "test-secret")
                rendered = str(raised.exception)
                self.assertNotIn("test-secret", rendered)
                self.assertNotIn("private", rendered)
                self.assertIsNone(raised.exception.__cause__)

    def test_rechaza_cuerpo_no_audio_o_vacio(self):
        for body, kind in ((b'{"error":"secret"}', "application/json"), (b"", "audio/mpeg")):
            client = ClienteElevenLabs(opener=Transporte(Respuesta(body, kind)))
            with self.subTest(kind=kind), self.assertRaises(ErrorElevenLabs):
                client.sintetizar("Hola", "voice123", "test-secret")

    def test_respuestas_json_malformadas_no_filtran_cuerpo(self):
        for body in (b"private provider secret", b'{"voices":false}', b'{"voices":[{"voice_id":"../bad","name":"private"}]}'):
            client = ClienteElevenLabs(opener=Transporte(Respuesta(body, "application/json")))
            with self.subTest(body=body), self.assertRaises(ErrorElevenLabs) as raised:
                client.listar_voces("unit-secret")
            self.assertNotIn("private", str(raised.exception))

    def test_respuesta_audio_acotada_no_devuelve_un_cuerpo_excesivo(self):
        class ExcessiveResponse(Respuesta):
            def read(self, amount):
                return b"x" * amount
        client = ClienteElevenLabs(opener=Transporte(ExcessiveResponse(b"")))
        with self.assertRaises(ErrorElevenLabs):
            client.sintetizar("Hola", "voice123", "unit-secret")

    def test_transportador_real_no_sigue_redirecciones(self):
        client = ClienteElevenLabs()
        from urllib.request import HTTPRedirectHandler
        redirect = next(h for h in client._opener.handlers if isinstance(h, HTTPRedirectHandler))
        self.assertIsNone(redirect.redirect_request(None, None, 302, "Found", {}, "https://other.example"))


if __name__ == "__main__":
    unittest.main()
