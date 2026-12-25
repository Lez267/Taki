import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock,patch
from urllib.parse import urlsplit,parse_qs
from taki.cerebro import Cerebro
from taki.config import Config
from taki.herramientas import Herramientas
from taki.memoria import Memoria

class YoutubeTests(unittest.TestCase):
    def tool(self):
        tool=object.__new__(Herramientas)
        tool.permisos=None
        return tool

    def test_busqueda_con_acentos_se_codifica_una_sola_vez(self):
        tool=self.tool()
        self.assertTrue(callable(getattr(tool,'buscar_youtube',None)))
        with patch('taki.multimedia.webbrowser.open',return_value=True) as opened,patch('taki.multimedia.traer_navegador_al_frente',return_value=False):
            tool.buscar_youtube('Álvaro Díaz')
        url=opened.call_args.args[0]
        self.assertEqual(parse_qs(urlsplit(url).query)['search_query'],['Álvaro Díaz'])
        self.assertNotIn('%25C3',url)

    def test_nombre_previamente_codificado_no_se_duplica(self):
        tool=self.tool()
        self.assertTrue(callable(getattr(tool,'buscar_youtube',None)))
        with patch('taki.multimedia.webbrowser.open',return_value=True) as opened,patch('taki.multimedia.traer_navegador_al_frente',return_value=False):
            tool.buscar_youtube('%C3%81lvaro+D%C3%ADaz')
        self.assertEqual(parse_qs(urlsplit(opened.call_args.args[0]).query)['search_query'],['Álvaro Díaz'])

    def test_codificacion_utf8_incompleta_no_abre_busqueda_rota(self):
        tool=self.tool()
        self.assertTrue(callable(getattr(tool,'buscar_youtube',None)))
        with patch('taki.multimedia.webbrowser.open') as opened:
            result=tool.buscar_youtube('%C3%lvaro+D%C3%ADaz')
        opened.assert_not_called()
        self.assertIn('codific',result.lower())

    def test_reproduccion_abre_video_y_no_solo_resultados(self):
        tool=self.tool()
        self.assertTrue(callable(getattr(tool,'reproducir_youtube',None)))
        with patch('taki.multimedia.resolver_video_youtube',return_value=('abcDEF12345','Álvaro Díaz - canción')),patch('taki.multimedia.webbrowser.open',return_value=True) as opened,patch('taki.multimedia.traer_navegador_al_frente',return_value=False),patch('taki.multimedia.confirmar_reproduccion_youtube',return_value=False):
            result=tool.reproducir_youtube('Álvaro Díaz')
        url=urlsplit(opened.call_args.args[0])
        self.assertEqual(url.path,'/watch')
        self.assertEqual(parse_qs(url.query),{'v':['abcDEF12345'],'autoplay':['1']})
        self.assertIn('no pude confirmar',result.lower())

    def test_fallo_busqueda_no_inventa_que_esta_sonando(self):
        tool=self.tool()
        self.assertTrue(callable(getattr(tool,'reproducir_youtube',None)))
        with patch('taki.multimedia.resolver_video_youtube',return_value=None),patch('taki.multimedia.webbrowser.open',return_value=True),patch('taki.multimedia.traer_navegador_al_frente',return_value=False):
            result=tool.reproducir_youtube('Álvaro Díaz')
        self.assertIn('no encontré',result.lower())
        self.assertNotIn('reproduciendo',result.lower())

    def test_orden_youtube_usa_nombre_original_sin_modelo(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);called=[]
            def reproducir_youtube(busqueda:str)->str:called.append(busqueda);return 'resultado real'
            tools=NS(ajustes=NS(activo=lambda k:True),lista_funciones=lambda:[reproducir_youtube])
            brain=Cerebro(Config(historial_path=root/'historial.json'),Memoria(root/'mem.json'),tools)
            with patch.object(brain,'_responder_gemini',side_effect=AssertionError('No debe fabricar una URL')):
                result=brain.responder('Pon a Álvaro Díaz en YouTube')
            self.assertEqual(result,'resultado real')
            self.assertEqual(called,['Álvaro Díaz'])
