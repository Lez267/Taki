import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from taki.clima_visual import ClienteClima,ServicioClima,_get_json

class ClimaTests(unittest.TestCase):
    def datos(self):
        return {'timezone':'America/Mexico_City','current':{'time':'2026-12-22T09:30','temperature_2m':22,'apparent_temperature':23,'weather_code':2,'relative_humidity_2m':58,'wind_speed_10m':14,'is_day':1,'surface_pressure':1016},'daily':{'temperature_2m_max':[24],'temperature_2m_min':[16],'sunrise':['2026-12-22T06:57'],'sunset':['2026-12-22T17:40'],'uv_index_max':[4],'daylight_duration':[38580]},'hourly':{'time':[f'2026-12-22T{h:02}:00' for h in range(9,24)],'temperature_2m':list(range(15)), 'weather_code':[2]*15,'precipitation_probability':[10]*15}}
    def test_devuelve_datos_reales_y_horas_futuras_de_la_ciudad(self):
        consultas=[]
        def get(url):
            consultas.append(url)
            if 'geocoding' in url:return {'results':[{'name':'Xalapa','admin1':'Veracruz','country':'México','latitude':19.53,'longitude':-96.92}]}
            return self.datos()
        data=ClienteClima(get).consultar('Xalapa, México')
        self.assertEqual(data['temperatura'],22)
        self.assertEqual(data['horas'][0]['hora'],'2026-12-22T10:00')
        self.assertEqual(data['zona_horaria'],'America/Mexico_City')
        self.assertTrue(all('ipwho' not in url for url in consultas))
    def test_ciudad_invalida_y_respuesta_incompleta_no_inventan_datos(self):
        c=ClienteClima(lambda _:{})
        with self.assertRaises(ValueError):c.consultar('')
        with self.assertRaises(ValueError):c.consultar('Ciudad inexistente')
        def get(url):return {'results':[{'name':'Xalapa','latitude':1,'longitude':1}]} if 'geocoding' in url else {'current':{}}
        with self.assertRaises(ValueError):ClienteClima(get).consultar('Xalapa')
    def test_servicio_desactivado_no_consulta_red(self):
        class Cliente:
            def consultar(self,_):raise AssertionError('No debe usar la red')
        servicio=ServicioClima(Cliente(),permitido=lambda:False)
        self.addCleanup(servicio.cerrar)
        self.assertFalse(servicio.solicitar({'ciudad':'Xalapa'})['ok'])
        self.assertIsNone(servicio.estado()['datos'])
    def test_servicio_cerrado_no_inicia_solicitudes(self):
        servicio=ServicioClima(ClienteClima(lambda _:{}));servicio.cerrar()
        self.assertFalse(servicio.solicitar({'ciudad':'Xalapa'})['ok'])

    def test_opcionales_ausentes_son_none_y_dia_usa_fecha_local(self):
        datos = self.datos()
        datos['current']['time'] = '2026-12-23T00:30'
        datos['daily'] = {'time': ['2026-12-22', '2026-12-23'], 'temperature_2m_max': [24, 29]}
        datos['hourly'] = {'time': ['2026-12-22T23:00', '2026-12-23T01:00'], 'temperature_2m': [20, 19]}
        def get(url):
            return {'results': [{'name': 'Xalapa', 'latitude': 1, 'longitude': 1}]} if 'geocoding' in url else datos
        data = ClienteClima(get).consultar('Xalapa')
        self.assertEqual(data['maxima'], 29)
        self.assertIsNone(data['minima'])
        self.assertIsNone(data['amanecer'])
        self.assertEqual(data['horas'], [{'hora': '2026-12-23T01:00', 'temperatura': 19, 'codigo': None, 'lluvia': None, 'es_dia': None}])

    def test_horas_usan_dia_y_noche_de_la_fuente_sin_adivinar(self):
        datos = self.datos()
        datos['hourly']['is_day'] = [1, 0, 1, 2, 'sí', None, True]
        consultas = []
        def get(url):
            consultas.append(url)
            return {'results': [{'name': 'Xalapa', 'latitude': 1, 'longitude': 1}]} if 'geocoding' in url else datos
        data = ClienteClima(get).consultar('Xalapa')
        self.assertEqual([hora.get('es_dia') for hora in data['horas'][:7]], [False, True, None, None, None, True, None])
        self.assertIn('is_day', parse_qs(urlsplit(consultas[-1]).query)['hourly'][0].split(','))

    def test_cache_no_bloquea_ni_duplica_y_respeta_ttl(self):
        inicio, terminar, listo = threading.Event(), threading.Event(), threading.Event()
        llamadas = []
        class Cliente:
            def consultar(self, ciudad):
                llamadas.append(ciudad)
                inicio.set()
                terminar.wait(2)
                listo.set()
                return {'ciudad': ciudad, 'horas': []}
        servicio = ServicioClima(Cliente())
        self.addCleanup(servicio.cerrar)
        self.addCleanup(terminar.set)
        self.assertIsNone(servicio.estado()['datos'])
        self.assertTrue(servicio.solicitar({'ciudad': 'Xalapa'})['cargando'])
        self.assertTrue(inicio.wait(1))
        self.assertFalse(servicio.solicitar({'ciudad': 'Veracruz'})['ok'])
        self.assertEqual(llamadas, ['Xalapa'])
        terminar.set()
        self.assertTrue(listo.wait(1))
        servicio._thread.join(1)
        self.assertEqual(servicio.estado()['datos']['ciudad'], 'Xalapa')
        self.assertTrue(servicio.solicitar({'ciudad': 'Xalapa'})['ok'])
        self.assertEqual(llamadas, ['Xalapa'])
        servicio.estado()['datos']['horas'].append('no modificar cache')
        self.assertEqual(servicio.estado()['datos']['horas'], [])
        with patch('taki.clima_visual.time.monotonic', return_value=10**12):
            self.assertTrue(servicio.solicitar({'ciudad': 'Xalapa'})['ok'])
            servicio._thread.join(1)
        self.assertEqual(len(llamadas), 2)

    def test_errores_visibles_y_datos_malformados_rechazados(self):
        class Cliente:
            def consultar(self, _):
                raise ValueError('Ciudad no encontrada')
        servicio = ServicioClima(Cliente())
        self.addCleanup(servicio.cerrar)
        for dato in ({}, {'ciudad': ''}, {'ciudad': []}, {'ciudad': 'X', 'otro': True}):
            with self.assertRaises(ValueError):
                servicio.solicitar(dato)
        servicio.solicitar({'ciudad': 'Xalapa'})
        servicio._thread.join(1)
        self.assertFalse(servicio.estado()['cargando'])
        self.assertIn('Ciudad no encontrada', servicio.estado()['error'])
        self.assertIsNone(servicio.estado()['datos'])

    def test_lectura_http_acota_tamano_y_timeout_sin_red_real(self):
        class Respuesta:
            def __init__(self, raw): self.raw = raw
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, limite):
                self.limite = limite
                return self.raw[:limite]
        respuesta = Respuesta(b'{"current":{}}')
        with patch('taki.clima_visual.urlopen', return_value=respuesta) as abrir:
            self.assertEqual(_get_json('https://api.open-meteo.com/v1/forecast'), {'current': {}})
            self.assertEqual(abrir.call_args.kwargs['timeout'], 8)
            self.assertEqual(respuesta.limite, 1024 * 1024 + 1)
        with patch('taki.clima_visual.urlopen', return_value=Respuesta(b'x' * (1024 * 1024 + 1))):
            with self.assertRaisesRegex(ValueError, 'demasiado grande'):
                _get_json('https://api.open-meteo.com/v1/forecast')

    def test_cierre_durante_consulta_descarta_resultado(self):
        inicio, terminar = threading.Event(), threading.Event()
        class Cliente:
            def consultar(self, _):
                inicio.set()
                terminar.wait(2)
                return {'ciudad': 'Xalapa'}
        servicio = ServicioClima(Cliente())
        self.addCleanup(terminar.set)
        self.addCleanup(servicio.cerrar)
        servicio.solicitar({'ciudad': 'Xalapa'})
        self.assertTrue(inicio.wait(1))
        servicio.cerrar()
        terminar.set()
        servicio._thread.join(1)
        self.assertIsNone(servicio.estado()['datos'])
        self.assertFalse(servicio.estado()['cargando'])
        self.assertFalse(servicio.solicitar({'ciudad': 'Veracruz'})['ok'])

    def test_ciudad_se_guarda_y_precarga_al_reabrir(self):
        from pathlib import Path
        import tempfile
        llamadas = []
        class Cliente:
            def consultar(self, ciudad):
                llamadas.append(ciudad)
                return {'ciudad': ciudad, 'temperatura': 21, 'horas': []}
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / 'clima.json'
            s1 = ServicioClima(Cliente(), ruta=ruta)
            self.addCleanup(s1.cerrar)
            s1.solicitar({'ciudad': 'Guadalajara'})
            s1._thread.join(1)
            self.assertEqual(s1.estado()['ciudad_guardada'], 'Guadalajara')
            s2 = ServicioClima(Cliente(), ruta=ruta)
            self.addCleanup(s2.cerrar)
            # Lectura sola no llama a la red, pero ya conoce la ciudad guardada
            self.assertEqual(s2.estado()['ciudad_guardada'], 'Guadalajara')
            self.assertEqual(llamadas, ['Guadalajara'])
            # Al iniciar la app, cargar_guardada() precarga esa ciudad
            s2.cargar_guardada()
            s2._thread.join(1)
            self.assertEqual(s2.estado()['datos']['ciudad'], 'Guadalajara')
            self.assertEqual(llamadas, ['Guadalajara', 'Guadalajara'])

    def test_dias_incluyen_horas_y_calidad_del_aire_es_opcional(self):
        datos = self.datos()
        datos['current'].update(dew_point_2m=12.5, cloud_cover=40, visibility=18000, wind_direction_10m=135, wind_gusts_10m=24, precipitation=0.0)
        datos['daily'] = {
            'time': ['2026-12-22', '2026-12-23'],
            'weather_code': [2, 61],
            'temperature_2m_max': [24, 18],
            'temperature_2m_min': [16, 11],
            'apparent_temperature_max': [25, 17],
            'apparent_temperature_min': [15, 10],
            'precipitation_probability_max': [20, 75],
            'precipitation_sum': [0.0, 6.4],
            'wind_speed_10m_max': [16, 22],
            'wind_direction_10m_dominant': [90, 180],
            'uv_index_max': [5, 3],
            'sunrise': ['2026-12-22T06:57', '2026-12-23T06:58'],
            'sunset': ['2026-12-22T17:40', '2026-12-23T17:41'],
            'daylight_duration': [38580, 38580],
        }
        datos['hourly'] = {
            'time': ['2026-12-22T10:00', '2026-12-23T09:00', '2026-12-23T15:00'],
            'temperature_2m': [22, 14, 18],
            'weather_code': [2, 61, 61],
            'precipitation_probability': [10, 60, 75],
            'is_day': [1, 1, 1],
            'wind_speed_10m': [12, 18, 20],
        }
        def get_ok(url):
            if 'geocoding' in url:
                return {'results': [{'name': 'Xalapa', 'latitude': 19.53, 'longitude': -96.92}]}
            if 'air-quality' in url:
                return {'current': {'us_aqi': 42, 'european_aqi': 30, 'pm2_5': 9.1, 'pm10': 16.4, 'ozone': 54}}
            return datos
        res = ClienteClima(get_ok).consultar('Xalapa')
        self.assertEqual(res['calidad_aire']['aqi'], 42)
        self.assertEqual(res['visibilidad_km'], 18.0)
        self.assertEqual(res['punto_rocio'], 12.5)
        self.assertEqual(len(res['dias']), 2)
        self.assertEqual(res['dias'][1]['lluvia_prob'], 75)
        self.assertEqual(len(res['dias'][1]['horas']), 2)
        self.assertEqual(res['dias'][1]['horas'][0]['hora'], '2026-12-23T09:00')

        def get_sin_aire(url):
            if 'air-quality' in url:
                raise OSError('air-quality caído')
            return get_ok(url)
        res2 = ClienteClima(get_sin_aire).consultar('Xalapa')
        self.assertIsNone(res2['calidad_aire'])
        self.assertEqual(res2['temperatura'], 22)
