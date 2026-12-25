"""Una consulta de clima del asistente también debe mostrar su tarjeta en la isla."""
import unittest
from unittest.mock import patch
from taki.herramientas import Herramientas

class ClimaIslaTests(unittest.TestCase):
    def test_resultado_de_herramienta_avisara_a_la_isla_sin_cambiar_respuesta(self):
        tool=object.__new__(Herramientas);events=[];tool.on_clima_visual=events.append
        geo={'results':[{'name':'Xalapa','latitude':19.5,'longitude':-96.9}]}
        weather={'current':{'temperature_2m':22,'weather_code':2},'daily':{}}
        with patch('taki.acciones.web._get_json',side_effect=[geo,weather]):respuesta=tool.consultar_clima('Xalapa')
        self.assertIn('22°C',respuesta);self.assertEqual(events,['Xalapa'])
    def test_error_visual_no_rompe_la_consulta_del_usuario(self):
        tool=object.__new__(Herramientas)
        tool.on_clima_visual=lambda _:(_ for _ in ()).throw(RuntimeError('Interfaz cerrada'))
        geo={'results':[{'name':'Xalapa','latitude':19.5,'longitude':-96.9}]}
        with patch('taki.acciones.web._get_json',side_effect=[geo,{'current':{'temperature_2m':22},'daily':{}}]):respuesta=tool.consultar_clima('Xalapa')
        self.assertIn('22°C',respuesta)
