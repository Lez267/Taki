"""Ciclo real de autorización y herramientas con HTTP/IA simulada."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from taki.cerebro import Cerebro
from taki.config import Config
from taki.memoria import Memoria
from taki.permisos import GestorPermisos
from taki.ui import TakiUI

class Response:
    def __init__(self,message):self.message=message
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def read(self):return json.dumps({'message':self.message}).encode()

class IntegracionTests(unittest.TestCase):
    def test_herramienta_sensible_espera_decision_http_y_no_reutiliza_permiso(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            pending=threading.Event();calls=[]
            manager=GestorPermisos(root/'permisos.json',on_evento=lambda estado,data:pending.set() if estado=='permiso' else None,timeout=3)
            self.addCleanup(manager.cerrar)
            def enviar_aviso_celular(mensaje:str)->str:
                """Envía un aviso al celular del propietario."""
                calls.append(mensaje);return 'aviso ficticio entregado'
            tools=NS(ajustes=NS(activo=lambda k:False),calendario=NS(esta_configurado=lambda:False),lista_funciones=lambda:[manager.envolver(enviar_aviso_celular)])
            brain=Cerebro(Config(ai_provider='ollama',historial_path=root/'historial.json'),Memoria(root/'memoria.json'),tools)
            responses=iter([{'content':'','tool_calls':[{'function':{'name':'enviar_aviso_celular','arguments':{'mensaje':'ficticio'}}}]},{'content':'Terminé.'}])
            results=[]
            with patch('taki.ui.guardar_puerto_activo'),patch('taki.ui.limpiar_puerto_activo'):
                ui=TakiUI(meta='test',on_texto=lambda t:None,on_callar=lambda:None,puerto=0,get_permisos=manager.serializar,on_permiso=lambda d:{'ok':manager.decidir(d['id'],d['permitir'])})
                ui.iniciar(False)
                try:
                    with patch('taki.cerebro.urllib.request.urlopen',side_effect=lambda *a,**k:Response(next(responses))):
                        worker=threading.Thread(target=lambda:results.append(brain.responder('avisa')),daemon=True)
                        worker.start()
                        self.assertTrue(pending.wait(2))
                        self.assertEqual(calls,[])
                        item=manager.serializar()['pendientes'][0]
                        conn=http.client.HTTPConnection('127.0.0.1',ui.puerto,timeout=2)
                        body=json.dumps({'id':item['id'],'permitir':True})
                        conn.request('POST','/permisos',body=body,headers={'Content-Type':'application/json','Origin':ui.url,'X-Taki-Isla-Token':ui.clave})
                        response=conn.getresponse()
                        self.assertEqual(response.status,200)
                        self.assertTrue(json.loads(response.read())['ok']);conn.close()
                        worker.join(3)
                        self.assertFalse(worker.is_alive())
                    self.assertEqual(results,['Terminé.'])
                    self.assertEqual(calls,['ficticio'])
                    self.assertFalse(manager.decidir(item['id'],True))
                finally:ui.cerrar()

    def test_firmas_envueltas_son_compatibles_con_gemini(self):
        from google import genai
        from google.genai import types
        with tempfile.TemporaryDirectory() as directory:
            manager=GestorPermisos(Path(directory)/'permisos.json')
            self.addCleanup(manager.cerrar)
            def controlar_volumen(accion:str,porcentaje:int=10)->str:
                """Controla el volumen.\n\nArgs:\n    accion: poner, subir o bajar.\n    porcentaje: Nivel de volumen."""
                raise AssertionError('La prueba de esquema no debe ejecutar acciones')
            client=genai.Client(api_key='clave-ficticia-para-esquema')
            self.addCleanup(client.close)
            declaration=types.FunctionDeclaration.from_callable(client=client,callable=manager.envolver(controlar_volumen))
            self.assertEqual(declaration.name,'controlar_volumen')
            self.assertEqual(declaration.parameters.required,['accion'])
