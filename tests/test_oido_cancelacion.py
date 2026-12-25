import unittest
from unittest.mock import patch
from taki.oido import Oido

class OidoCancelacionTests(unittest.TestCase):
    def test_cancelacion_cierra_stream_sin_devolver_audio(self):
        ear=Oido();closed=[]
        self.assertTrue(callable(getattr(ear,'cancelar',None)))
        class Stream:
            def __init__(self,**kwargs):pass
            def __enter__(self):ear.cancelar();return self
            def __exit__(self,*args):closed.append(True)
        with patch('taki.oido.sd.InputStream',Stream):
            self.assertIsNone(ear.grabar_frase())
        self.assertEqual(closed,[True])

    def test_captura_primera_frase_sin_silencio_previo(self):
        import numpy as np
        from taki.oido import BLOCK_SIZE
        ear = Oido(umbral_silencio=0.015, duracion_silencio=0.3)
        voz = np.full((BLOCK_SIZE, 1), 0.08, dtype=np.float32)
        silencio = np.full((BLOCK_SIZE, 1), 0.001, dtype=np.float32)
        bloques = [voz] * 5 + [silencio] * 5

        class Stream:
            def __init__(self, **kwargs):
                self.cb = kwargs['callback']
            def __enter__(self):
                for b in bloques:
                    self.cb(b, len(b), None, None)
                return self
            def __exit__(self, *args):
                pass

        with patch('taki.oido.sd.InputStream', Stream):
            audio = ear.grabar_frase(max_segundos=3.0, espera_inicial=2.0)
        self.assertIsNotNone(audio)
        self.assertGreaterEqual(len(audio), BLOCK_SIZE * 5)

    def test_ganancia_y_sensibilidad_captan_voz_suave(self):
        import numpy as np
        from taki.oido import BLOCK_SIZE, sensibilidad_a_umbral
        self.assertEqual(sensibilidad_a_umbral(50), 0.015)
        self.assertLess(sensibilidad_a_umbral(90), 0.01)
        self.assertGreater(sensibilidad_a_umbral(10), 0.03)
        ear = Oido(duracion_silencio=0.3)
        ear.configurar_microfono(ganancia_pct=200, sensibilidad=80)
        voz_suave = np.full((BLOCK_SIZE, 1), 0.012, dtype=np.float32)
        silencio = np.full((BLOCK_SIZE, 1), 0.001, dtype=np.float32)
        bloques = [voz_suave] * 5 + [silencio] * 5

        class Stream:
            def __init__(self, **kwargs):
                self.cb = kwargs['callback']
            def __enter__(self):
                for b in bloques:
                    self.cb(b, len(b), None, None)
                return self
            def __exit__(self, *args):
                pass

        with patch('taki.oido.sd.InputStream', Stream):
            audio = ear.grabar_frase(max_segundos=3.0, espera_inicial=2.0)
        self.assertIsNotNone(audio)
        self.assertGreater(float(np.max(np.abs(audio))), 0.02)

    def test_transcribir_descarta_alucinaciones_de_ruido_y_alfabetos_ajenos(self):
        from types import SimpleNamespace
        import numpy as np
        oido = Oido()
        fake_segs = [
            SimpleNamespace(text="Jarvis, con el truca, rustom,καlo clicando.", no_speech_prob=0.25, avg_logprob=-0.4),
            SimpleNamespace(text="algo con ruido", no_speech_prob=0.82, avg_logprob=-0.3),
            SimpleNamespace(text="balbuceo incierto", no_speech_prob=0.1, avg_logprob=-1.45),
        ]
        oido._whisper = SimpleNamespace(transcribe=lambda *a, **k: (fake_segs, None))
        self.assertEqual(oido.transcribir(np.zeros(1600, dtype=np.float32)), "")

        good_segs = [SimpleNamespace(text="Taki, qué hora es", no_speech_prob=0.08, avg_logprob=-0.22)]
        oido._whisper = SimpleNamespace(transcribe=lambda *a, **k: (good_segs, None))
        self.assertEqual(oido.transcribir(np.zeros(1600, dtype=np.float32)), "Taki, qué hora es")

    def test_transcripcion_no_sugiere_artistas_ni_apps_y_protege_ordenes_cortas(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import numpy as np

        oido = Oido(nombre_asistente="Taki", contexto_musical="Álvaro Díaz, Peso Pluma")
        decoder = Mock(return_value=([], None))
        oido._whisper = SimpleNamespace(transcribe=decoder)
        oido.transcribir(np.zeros(1600, dtype=np.float32))

        kwargs = decoder.call_args.kwargs
        prompt = kwargs['initial_prompt']
        self.assertIn("Taki", prompt)
        self.assertIn("español", prompt)
        self.assertNotIn("Peso Pluma", prompt)
        self.assertNotIn("Álvaro Díaz", prompt)
        self.assertNotIn("Spotify", prompt)
        self.assertNotIn("YouTube", prompt)
        self.assertEqual(kwargs['beam_size'], 5)
        self.assertEqual(kwargs['temperature'], [0.0, 0.2])
        self.assertEqual(kwargs['vad_parameters']['threshold'], 0.38)
        self.assertEqual(kwargs['vad_parameters']['min_speech_duration_ms'], 180)

        # Descarta eco literal del prompt, pero conserva órdenes cotidianas reales
        self.assertTrue(oido._es_eco_de_prompt("Conversación en español con Taki.", prompt))
        self.assertTrue(oido._es_eco_de_prompt("hora, clima, pausa, play", prompt))
        self.assertFalse(oido._es_eco_de_prompt("Taki, qué hora es", prompt))
        self.assertFalse(oido._es_eco_de_prompt("Taki, pausa", prompt))
        self.assertFalse(oido._es_eco_de_prompt("Taki, ponle play a la canción", prompt))

        # Normaliza voces suaves (ej. atenuadas por AEC) sin amplificar silencio muerto
        t = np.linspace(0, 0.2, 3200, dtype=np.float32)
        voz_suave = 0.012 * np.sin(2 * np.pi * 220 * t)
        norm_voz = oido._normalizar_audio(voz_suave)
        self.assertGreater(float(np.max(np.abs(norm_voz))), 0.05)

        silencio = 0.0005 * np.sin(2 * np.pi * 60 * t)
        norm_sil = oido._normalizar_audio(silencio)
        self.assertLess(float(np.max(np.abs(norm_sil))), 0.002)
