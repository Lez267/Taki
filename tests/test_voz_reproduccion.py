import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from taki.voz import Voz

class ReproduccionTests(unittest.TestCase):
    def test_sin_dispositivo_ni_reproductor_no_afirma_exito(self):
        voice=Voz();voice._player=None
        with patch.object(voice,'_reproducir_sounddevice',return_value=False),patch('taki.voz.platform.system',return_value='Linux'),patch('taki.voz.shutil.which',return_value=None):
            self.assertIs(voice._reproducir_archivo(Path('/tmp/falso.mp3')),False)
    def test_preparacion_transmite_fallo_de_reproduccion(self):
        voice=Voz()
        async def synth(text,dest):dest.write_bytes(b'ficticio')
        with patch.object(voice,'_generar_mp3',side_effect=synth),patch.object(voice,'_reproducir_archivo',return_value=False):
            self.assertIs(voice.hablar('Prueba sin audio'),False)
