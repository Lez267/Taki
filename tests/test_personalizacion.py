import tempfile,unittest
from pathlib import Path
from taki.personalizacion import PerfilPersonal,render_saludo

class PerfilTests(unittest.TestCase):
    def test_preguntas_persisten_sin_sobrescribir_memoria_y_saludo_sin_evaluar(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'perfil.json';profile=PerfilPersonal(p)
            profile.actualizar({'nombre_usuario':'Alex','nombre_asistente':'Kase','gustos_musicales':'Álvaro Díaz, indie','saludo_inicio':'Hola {nombre}, soy {asistente}. {otra}','saludar_inicio':False})
            loaded=PerfilPersonal(p).serializar();self.assertEqual(loaded['nombre_usuario'],'Alex');self.assertFalse(loaded['saludar_inicio'])
            self.assertEqual(render_saludo(loaded['saludo_inicio'],'Alex','Kase'),'Hola Alex, soy Kase. {otra}')
            self.assertFalse((p.parent/'memoria.json').exists())
    def test_nombres_y_tipos_invalidos_no_guardan(self):
        with tempfile.TemporaryDirectory() as tmp:
            profile=PerfilPersonal(Path(tmp)/'perfil.json')
            for bad in [{'nombre_asistente':''},{'nombre_asistente':'x'*50},{'saludar_inicio':'sí'},{'gustos_musicales':'x'*501},{'api_key':'secret'}]:
                with self.assertRaises(ValueError):profile.actualizar(bad)
            self.assertFalse(profile.ruta.exists())

    def test_config_usa_nombre_de_activacion_gustos_y_saludo_guardados(self):
        from unittest.mock import patch
        from taki.config import cargar_config
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);PerfilPersonal(path/'personalizacion.json').actualizar({'nombre_usuario':'Alex','nombre_asistente':'Kase','gustos_musicales':'indie','saludo_inicio':'Hola {nombre}','saludar_inicio':False})
            with patch('taki.config.DATOS_DIR',path),patch('taki.primer_inicio.cargar_clave_gemini',return_value=''):
                cfg=cargar_config()
            self.assertEqual(cfg.wake_word,'kase');self.assertEqual(cfg.user_name,'Alex');self.assertEqual(cfg.gustos_musicales,'indie');self.assertFalse(cfg.saludar_inicio)
    def test_inicio_en_silencio_no_sintetiza_saludo(self):
        import threading
        from types import SimpleNamespace as N
        from unittest.mock import Mock,patch
        from taki.app import modo_continuo,console
        voice=Mock(es_femenina=False);ear=Mock();state={'salir':True}
        cfg=N(wake_word='kase',saludar_inicio=False,saludo_inicio='Hola {nombre}',user_name='Alex',nombre_asistente='Kase')
        with patch.object(console,'print'):
            modo_continuo(cfg,Mock(),voice,ear,None,False,state,N(activo=lambda _:True),threading.Event())
        voice.hablar.assert_not_called();ear.cargar_modelo.assert_not_called()

    def test_trato_tono_intereses_y_prompt_sin_apodos_pesados(self):
        from taki.dj import construir_prompt
        from taki.reproductores import Pista
        with tempfile.TemporaryDirectory() as tmp:
            profile=PerfilPersonal(Path(tmp)/'perfil.json')
            res=profile.actualizar({'trato_usuario':'femenino','tono':'cercano','intereses':'diseño, música'})
            self.assertEqual(res['trato_usuario'],'femenino')
            self.assertEqual(res['tono'],'cercano')
            self.assertEqual(res['intereses'],'diseño, música')
            for bad in [{'trato_usuario':'robot'},{'tono':'grosero'},{'intereses':'x'*401}]:
                with self.assertRaises(ValueError):profile.actualizar(bad)
        prompt=construir_prompt(Pista('Tema','Álvaro Díaz','firefox','Playing'),{'estilo':'bromista'},[],'',trato_usuario='femenino',tono='natural')
        self.assertIn('en femenino',prompt)
        self.assertIn('Nunca uses modismos ni apodos callejeros',prompt)

    def test_respuestas_acciones_breve_y_completo(self):
        from taki.cerebro import construir_system_prompt
        from taki.config import Config
        from taki.memoria import Memoria
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'perfil.json'
            profile = PerfilPersonal(p)
            self.assertEqual(profile.serializar()['respuestas_acciones'], 'completo')
            res = profile.actualizar({'respuestas_acciones': 'breve'})
            self.assertEqual(res['respuestas_acciones'], 'breve')
            with self.assertRaises(ValueError):
                profile.actualizar({'respuestas_acciones': 'silencio_total'})
            mem = Memoria(Path(tmp) / 'mem.json')
            p_completo = construir_system_prompt(Config(respuestas_acciones='completo'), mem)
            p_breve = construir_system_prompt(Config(respuestas_acciones='breve'), mem)
            self.assertNotIn('MODO BREVE EN ACCIONES', p_completo)
            self.assertIn('MODO BREVE EN ACCIONES', p_breve)

    def test_saludos_predefinidos_sin_corchetes_y_proveedor_ia_seguro(self):
        from types import SimpleNamespace as N
        from taki.personalizacion import SALUDOS_PREDEFINIDOS, detectar_saludo_predefinido
        from taki.primer_inicio import actualizar_proveedor, estado_proveedor

        self.assertEqual(detectar_saludo_predefinido(SALUDOS_PREDEFINIDOS['cercano']), 'cercano')
        self.assertEqual(detectar_saludo_predefinido(SALUDOS_PREDEFINIDOS['breve']), 'breve')
        self.assertEqual(detectar_saludo_predefinido(SALUDOS_PREDEFINIDOS['discreto']), 'discreto')
        self.assertEqual(detectar_saludo_predefinido('¿Qué onda? Listo para empezar.'), 'personalizado')

        class FakeAlmacen:
            def __init__(self):
                self.val = None
            def obtener(self):
                return self.val
            def guardar(self, v):
                self.val = v
            def borrar(self):
                self.val = None

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            alm = FakeAlmacen()
            cfg = N(ai_provider='gemini', gemini_model='gemini-3.5-flash-lite', ollama_model='qwen2.5:7b', ollama_url='http://localhost:11434', gemini_api_key='')
            st0 = estado_proveedor(cfg, almacen=alm)
            self.assertFalse(st0['gemini_clave_guardada'])

            st1 = actualizar_proveedor({'ai_provider': 'gemini', 'gemini_model': 'gemini-2.5-flash', 'gemini_api_key': 'AIzaTestKey12345'}, cfg, datos_dir=p, almacen=alm)
            self.assertTrue(st1['gemini_clave_guardada'])
            self.assertTrue(st1['gemini_en_almacen'])
            self.assertEqual(cfg.gemini_api_key, 'AIzaTestKey12345')
            self.assertNotIn('AIzaTestKey12345', (p / 'proveedor.json').read_text(encoding='utf-8'))
            self.assertNotIn('gemini_api_key', st1)

            st2 = actualizar_proveedor({'ai_provider': 'ollama', 'ollama_model': 'llama3.2:3b', 'ollama_url': 'http://127.0.0.1:11434'}, cfg, datos_dir=p, almacen=alm)
            self.assertEqual(st2['ai_provider'], 'ollama')
            self.assertEqual(cfg.ollama_model, 'llama3.2:3b')

            st3 = actualizar_proveedor({'ai_provider': 'gemini', 'borrar_gemini_key': True}, cfg, datos_dir=p, almacen=alm)
            self.assertFalse(st3['gemini_clave_guardada'])
            self.assertEqual(cfg.gemini_api_key, '')

            with self.assertRaises(ValueError):
                actualizar_proveedor({'ai_provider': 'gemini', 'gemini_api_key': 'clave con espacios'}, cfg, datos_dir=p, almacen=alm)
            with self.assertRaises(ValueError):
                actualizar_proveedor({'ai_provider': 'ollama', 'ollama_url': 'https://evil.example.com:11434'}, cfg, datos_dir=p, almacen=alm)
