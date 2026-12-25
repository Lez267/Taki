import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from taki.voz import Voz

class VozCancelacionTests(unittest.TestCase):
    def test_cancelar_durante_sintesis_no_inicia_reproduccion(self):
        voz=Voz()
        async def generar(texto,destino):
            destino.write_bytes(b'mp3 ficticio')
            voz.detener()
        with patch.object(voz,'_generar_mp3',side_effect=generar),patch.object(voz,'_reproducir_archivo') as reproducir:
            voz.hablar('respuesta ficticia')
        reproducir.assert_not_called()

    def test_audio_preparado_se_descarta_si_se_cancela_antes_de_reproducir(self):
        voz=Voz()
        async def generar(texto,destino):destino.write_bytes(b'audio simulado')
        with patch.object(voz,'_generar_mp3',side_effect=generar),patch.object(voz,'_reproducir_archivo') as play:
            with voz.preparar('Un comentario') as reproducir:
                voz.detener()
                if reproducir:reproducir()
        play.assert_not_called()
    def test_vigencia_se_comprueba_otra_vez_despues_de_sintesis(self):
        voz=Voz();vigente=[True]
        async def generar(texto,destino):
            destino.write_bytes(b'audio simulado');vigente[0]=False
        with patch.object(voz,'_generar_mp3',side_effect=generar),patch.object(voz,'_reproducir_archivo') as play:
            with voz.preparar('Un comentario',vigente=lambda:vigente[0]) as reproducir:
                if reproducir:reproducir()
        play.assert_not_called()

    def test_cancelar_al_fallar_sounddevice_no_lanza_reproductor_externo(self):
        voz=Voz();voz._player='ffplay'
        def audio(_):voz.detener();return False
        with patch.object(voz,'_reproducir_sounddevice',side_effect=audio),patch('taki.voz.extraer_envolvente',return_value=[]),patch('taki.voz.subprocess.Popen') as popen:
            voz._reproducir_archivo(Path('/tmp/audio-ficticio.mp3'))
        popen.assert_not_called()
