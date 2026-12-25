import threading
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from taki import app

class SalidaTests(unittest.TestCase):
    def run_phrase(self, text):
        processed=[]
        ear=Mock(_whisper=object())
        ear.grabar_frase.side_effect=[object(), KeyboardInterrupt()]
        ear.transcribir.return_value=text
        with patch.object(app.console,'print'):
            app.modo_continuo(NS(wake_word='taki',follow_up_seconds=8), lambda *a:processed.append(a), NS(es_femenina=False), ear, None, True, {}, NS(activo=lambda k:False), threading.Event())
        return processed

    def test_consultas_con_salir_no_cierran(self):
        for text in ('Taki, explícame cómo salir de Vim','Taqui, qué significa apágate','Taki, quiero salir a caminar'):
            with self.subTest(text=text): self.assertEqual(len(self.run_phrase(text)),1)

    def test_ordenes_completas_si_cierran(self):
        for text in ('Taki, apágate.','Taqui, salir','Taki, adiós Taki'):
            with self.subTest(text=text): self.assertEqual(self.run_phrase(text),[])

class CancelacionEscuchaTests(unittest.TestCase):
    def test_cancelar_durante_grabacion_descarta_audio_antes_de_transcribir(self):
        state={'forzar_hasta':0.0,'cancelacion':0};processed=[]
        ear=Mock(_whisper=object())
        def capture(**kwargs):
            state['cancelacion']+=1
            return object()
        captures=iter([capture,None])
        def record(**kwargs):
            f=next(captures)
            if f is None:raise KeyboardInterrupt()
            return f(**kwargs)
        ear.grabar_frase.side_effect=record
        ear.transcribir.return_value='Taki, abre Spotify'
        with patch.object(app.console,'print'):
            app.modo_continuo(NS(wake_word='taki',follow_up_seconds=8),lambda *a:processed.append(a),NS(es_femenina=False),ear,None,True,state,NS(activo=lambda k:False),threading.Event())
        self.assertEqual(processed,[])
        ear.transcribir.assert_not_called()

    def test_cancelar_durante_transcripcion_descarta_orden(self):
        state={'forzar_hasta':0.0,'cancelacion':0};processed=[]
        ear=Mock(_whisper=object())
        ear.grabar_frase.side_effect=[object(),KeyboardInterrupt()]
        def transcribe(audio):
            state['cancelacion']+=1
            return 'Taki, abre Spotify'
        ear.transcribir.side_effect=transcribe
        with patch.object(app.console,'print'):
            app.modo_continuo(NS(wake_word='taki',follow_up_seconds=8),lambda *a:processed.append(a),NS(es_femenina=False),ear,None,True,state,NS(activo=lambda k:False),threading.Event())
        self.assertEqual(processed,[])

class PulsarTests(unittest.TestCase):
    def test_pulsar_transcribe_audio_y_procesa_sin_estado_global(self):
        ear=Mock();ear.grabar_manual.return_value=object();ear.transcribir.return_value='Qué hora es'
        processed=[]
        with patch('builtins.input',side_effect=['',EOFError()]),patch.object(app.console,'print'):
            app.modo_pulsar(lambda *args:processed.append(args),Mock(),ear,None,True)
        self.assertEqual(processed,[('Qué hora es','Qué hora es')])


class OidoAdaptativoTests(unittest.TestCase):
    def test_piso_de_ruido_adaptativo_ignora_musica_y_corta_al_terminar_voz(self):
        import numpy as np
        from taki.oido import BLOCK_SIZE, Oido

        oido = Oido(umbral_silencio=0.015, duracion_silencio=0.4)
        # 5 bloques de música de fondo (RMS ~0.045), luego 5 de voz (RMS ~0.16), luego 6 de música otra vez (RMS ~0.045)
        bloques = (
            [np.full((BLOCK_SIZE, 1), 0.045, dtype=np.float32) for _ in range(5)]
            + [np.full((BLOCK_SIZE, 1), 0.16, dtype=np.float32) for _ in range(5)]
            + [np.full((BLOCK_SIZE, 1), 0.045, dtype=np.float32) for _ in range(6)]
        )

        class FakeStream:
            def __init__(self, callback, **_kwargs):
                self._cb = callback
            def __enter__(self):
                for b in bloques:
                    self._cb(b, BLOCK_SIZE, None, None)
                return self
            def __exit__(self, *args):
                return False

        with patch('taki.oido.sd.InputStream', FakeStream):
            audio = oido.grabar_frase(max_segundos=10.0, espera_inicial=5.0)
        self.assertIsNotNone(audio)
        # Debe cortar rápido tras 0.4 s de vuelta al ruido de fondo (no grabar los 10 s completos)
        self.assertLess(len(audio) / 16000.0, 2.5)
        self.assertFalse(oido.ocupado)

    def test_escucha_activa_atenua_musica_y_restaura_volumen(self):
        import contextlib, time
        from taki.reproductores import Pista

        eventos = []
        class FakeRep:
            def actual(self):
                return Pista('BBYROMEO', 'rusowsky', 'firefox', 'Playing')
            @contextlib.contextmanager
            def atenuar(self, pista, pct):
                eventos.append(('bajar', pct))
                try:
                    yield True
                finally:
                    eventos.append(('restaurar', pct))

        ear = Mock(_whisper=object())
        ear.grabar_frase.side_effect = [None, KeyboardInterrupt()]
        state = {'forzar_hasta': time.monotonic() + 20.0, 'forzado_pendiente': True}
        with patch.object(app.console, 'print'):
            app.modo_continuo(
                NS(wake_word='taki', follow_up_seconds=8),
                lambda *a: None,
                NS(es_femenina=False),
                ear,
                None,
                True,
                state,
                NS(activo=lambda k: k == 'pc_control'),
                threading.Event(),
                reproductores=FakeRep(),
            )
        self.assertEqual(eventos[:2], [('bajar', 20), ('restaurar', 20)])
        ear.reiniciar_calibracion.assert_called()

        # Respeta valor personalizado (100 = no bajar música)
        eventos.clear()
        ear.grabar_frase.side_effect = [None, KeyboardInterrupt()]
        state2 = {'forzar_hasta': time.monotonic() + 20.0, 'forzado_pendiente': True, 'atenuacion_escucha': 100}
        with patch.object(app.console, 'print'):
            app.modo_continuo(
                NS(wake_word='taki', follow_up_seconds=8),
                lambda *a: None,
                NS(es_femenina=False),
                ear,
                None,
                True,
                state2,
                NS(activo=lambda k: k == 'pc_control'),
                threading.Event(),
                reproductores=FakeRep(),
            )
        self.assertEqual(eventos, [])

    def test_pausar_temporal_pausa_y_reanuda_solo_si_seguia_pausado(self):
        from taki.reproductores import Pista, Reproductores
        estado = ['Playing']
        acciones = []
        def ejecutar(args):
            acciones.append(args[-1])
            if args[-1] == 'pause':
                estado[0] = 'Paused'; return ''
            if args[-1] == 'status':
                return estado[0]
            if args[-1] == 'play':
                estado[0] = 'Playing'; return ''
            return ''
        rep = Reproductores(sistema='Linux', ejecutar=ejecutar)
        pista = Pista('I KNOW ?', 'Travis Scott', 'chromium.instance1', 'Playing')
        with rep.atenuar(pista, 0) as ok:
            self.assertTrue(ok)
            self.assertEqual(estado[0], 'Paused')
        self.assertEqual(estado[0], 'Playing')
        self.assertEqual(acciones, ['pause', 'status', 'play'])

    def test_modo_breve_en_acciones_no_reabre_seguimiento(self):
        ear = Mock(_whisper=object())
        ear.grabar_frase.side_effect = ['audio', KeyboardInterrupt()]
        ear.transcribir.return_value = 'Taki, pausa la música'
        state = {}
        cfg = NS(wake_word='taki', follow_up_seconds=8, respuestas_acciones='breve', saludar_inicio=False)
        with patch.object(app.console, 'print'):
            app.modo_continuo(
                cfg,
                lambda *a: 'Pausado.',
                NS(es_femenina=False),
                ear,
                None,
                True,
                state,
                NS(activo=lambda k: k != 'solo_atajo'),
                threading.Event(),
            )
        self.assertEqual(state.get('seguir_hasta', 0.0), 0.0)

    def test_wake_word_detecta_separacion_de_whisper_como_ta_ki(self):
        for frase, esperado in [
            ('Hola ta ki, ¿cómo estás?', '¿cómo estás?'),
            ('Taqui, qué hora es', 'qué hora es'),
            ('tacky', ''),
            ('Takki, pon música', 'pon música'),
        ]:
            ok, resto = app.extraer_despues_de_wake(frase, 'taki')
            self.assertTrue(ok, frase)
            self.assertEqual(resto, esperado)

    def test_detecta_cierre_conversacion_para_no_reabrir_microfono(self):
        self.assertTrue(app.es_cierre_conversacion('Muchas gracias.', 'De nada, Alex. Aquí estoy cuando me necesites.'))
        self.assertTrue(app.es_cierre_conversacion('Eso es todo, gracias', 'Con gusto.'))
        self.assertTrue(app.es_cierre_conversacion('Perfecto', 'Aquí estoy cuando me necesites.'))
        self.assertFalse(app.es_cierre_conversacion('Gracias, ¿qué hora es?', 'Son las once.'))
        self.assertFalse(app.es_cierre_conversacion('Hola Taki, ¿cómo estás?', 'Muy bien, ¿qué tal tu día?'))

    def test_cierre_de_conversacion_consume_forzado_pendiente_y_no_acepta_siguiente_orden(self):
        import time
        frases = iter(['Así estoy bien, gracias.', 'abre YouTube'])
        procesadas = []
        state = {'forzar_hasta': time.monotonic() + 10.0, 'forzado_pendiente': True}
        ear = Mock(_whisper=object())
        def grabar(**_):
            try:
                return next(frases)
            except StopIteration:
                state['salir'] = True
                return None
        ear.grabar_frase.side_effect = grabar
        ear.transcribir.side_effect = lambda audio: audio
        cfg = NS(wake_word='taki', follow_up_seconds=10.0, saludo_inicio='', saludar_inicio=False, user_name='', nombre_asistente='Taki')
        with patch.object(app.console, 'print'):
            app.modo_continuo(
                cfg,
                lambda msg, raw=None: (procesadas.append(msg), 'ok')[1],
                Mock(es_femenina=False),
                ear,
                None,
                True,
                state,
                NS(activo=lambda k: False),
                threading.Event(),
            )
        self.assertEqual(procesadas, [])
        self.assertFalse(state.get('forzado_pendiente'))
