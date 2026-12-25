import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from taki.cerebro import Cerebro
from taki.config import Config
from taki.memoria import Memoria

class FakeResponse:
    def __init__(self,message):self.message=message
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self):return json.dumps({'message':self.message}).encode()

class CerebroTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        p=Path(self.tmp.name)
        self.cfg=Config(ai_provider='ollama',historial_path=p/'historial.json')
        self.mem=Memoria(p/'mem.json')
        self.calls=[]
        def controlar_volumen(accion:str,porcentaje:int=10)->str:
            """Controla el volumen.\n\nArgs:\n    accion: subir o poner.\n    porcentaje: Nivel de volumen."""
            self.calls.append((accion,porcentaje));return 'volumen real 30'
        self.tool=controlar_volumen
        self.tools=NS(ajustes=NS(activo=lambda k:False),calendario=NS(esta_configurado=lambda:False),lista_funciones=lambda:[self.tool])
        self.brain=Cerebro(self.cfg,self.mem,self.tools)
        self.payloads=[]

    def respond(self,messages,text='pon volumen al 30'):
        iterator=iter(messages)
        def request(req,**kwargs):
            self.payloads.append(json.loads(req.data));return FakeResponse(next(iterator))
        with patch('taki.cerebro.urllib.request.urlopen',side_effect=request):return self.brain.responder(text)

    def call(self,name='controlar_volumen',args=None):
        return {'role':'assistant','content':'','tool_calls':[{'function':{'name':name,'arguments':args if args is not None else {'accion':'poner','porcentaje':30}}}]}

    def test_herramienta_ejecutada_y_resultado_enviado(self):
        output=self.respond([self.call(),{'role':'assistant','content':'Volumen ajustado.'}])
        self.assertEqual(output,'Volumen ajustado.')
        self.assertEqual(self.calls,[('poner',30)])
        self.assertEqual(self.payloads[0]['tools'][0]['function']['parameters']['required'],['accion'])
        self.assertEqual(self.payloads[1]['messages'][-1],{'role':'tool','tool_name':'controlar_volumen','content':'volumen real 30'})

    def test_defaults_de_herramienta(self):
        self.respond([self.call(args={'accion':'subir'}),{'content':'Listo'}])
        self.assertEqual(self.calls,[('subir',10)])

    def test_herramienta_no_expuesta_no_se_ejecuta(self):
        self.respond([self.call(name='borrar_todo'),{'content':'No disponible'}])
        self.assertEqual(self.calls,[])
        self.assertIn('no disponible',self.payloads[-1]['messages'][-1]['content'].lower())

    def test_argumentos_invalidos_no_se_ejecutan(self):
        for args in ({'accion':'poner','porcentaje':'treinta'},{'accion':'poner','porcentaje':True},{'porcentaje':30},{'accion':'poner','inventado':2}):
            with self.subTest(args=args):
                self.brain._ollama_historial=[]
                self.respond([self.call(args=args),{'content':'No ejecutado'}])
        self.assertEqual(self.calls,[])

    def test_system_permanece_despues_de_quince_turnos(self):
        for i in range(15):self.respond([{'role':'assistant','content':f'respuesta {i}'}],f'pregunta {i}')
        self.assertTrue(all(p['messages'][0]['role']=='system' for p in self.payloads))
        self.assertLessEqual(len(self.payloads[-1]['messages']),22)

    def test_historial_recorta_por_turnos_sin_separar_resultados(self):
        for i in range(12):self.respond([self.call(),{'role':'assistant','content':f'hecho {i}'}],f'pregunta {i}')
        for payload in self.payloads:
            messages=payload['messages']
            self.assertEqual(messages[0]['role'],'system')
            self.assertEqual(messages[1]['role'],'user')
            for index,item in enumerate(messages):
                if item['role']=='tool':self.assertTrue(messages[index-1].get('tool_calls') or messages[index-1]['role']=='tool')

    def test_rondas_acotadas(self):
        output=self.respond([self.call() for _ in range(12)])
        self.assertLessEqual(len(self.calls),5)
        self.assertIn('límite',output.lower())

    def test_respuesta_malformada_devuelve_error(self):
        with patch('taki.cerebro.urllib.request.urlopen',return_value=FakeResponse(None)):
            output=self.brain.responder('hola')
        self.assertIn('respuesta',output.lower())

    def test_error_http_no_deja_preguntas_huerfanas(self):
        with patch('taki.cerebro.urllib.request.urlopen',side_effect=urllib.error.HTTPError('http://localhost',400,'Bad Request',{},None)):
            output=self.brain.responder('hola')
        self.assertIn('ollama',output.lower())
        self.assertFalse(any(m.get('content')=='hola' for m in self.brain._ollama_historial))

    def test_recarga_gemini_conserva_genero(self):
        self.brain._voz_femenina=True
        self.brain._client=Mock()
        self.brain.recargar_herramientas()
        config=self.brain._client.chats.create.call_args.kwargs['config']
        self.assertIn('Tu voz activa es femenina',config.system_instruction)

class VisionCancelacionTests(unittest.TestCase):
    def test_cancelacion_tras_aprobar_no_captura_ni_transmite_imagen(self):
        from taki.permisos import GestorPermisos
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            manager=GestorPermisos(root/'permisos.json',timeout=1)
            self.addCleanup(manager.cerrar)
            manager.on_evento=lambda estado,data:manager.decidir(data['id'],True) if estado=='permiso' else None
            tools=NS(permisos=manager,ajustes=NS(activo=lambda k:False),calendario=NS(esta_configurado=lambda:False))
            brain=Cerebro(Config(ai_provider='gemini',historial_path=root/'historial.json'),Memoria(root/'mem.json'),tools,on_estado=lambda estado:manager.cancelar() if estado=='pantalla' else None)
            brain._chat=Mock()
            brain._chat.send_message.return_value=NS(text='Imagen recibida')
            with patch('taki.cerebro.capturar_pantalla',return_value=b'imagen ficticia') as capture:
                result=brain.responder('Mira mi pantalla')
            capture.assert_not_called()
            brain._chat.send_message.assert_not_called()
            self.assertIn('cancel',result.lower())
