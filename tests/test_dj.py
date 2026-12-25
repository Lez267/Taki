"""El DJ nunca debe hablar fuera de la música/configuración que autorizó el usuario."""
import contextlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from taki.dj import ModoDJ, validar_comentario, construir_prompt
from taki.reproductores import Pista, Reproductores, volumen_temporal


class Musica:
    def __init__(self):
        self.pista = Pista('Mariposas en el aire', 'Álvaro Díaz', 'spotify', 'Playing')
        self.eventos = []
        self.volumen = 0.8
        self.admite = True
    def actual(self):
        self.eventos.append('leer')
        return self.pista
    @contextlib.contextmanager
    def atenuar(self, pista, porcentaje):
        with volumen_temporal([(lambda: self.volumen, self.cambiar)], porcentaje / 100) if self.admite else contextlib.nullcontext(False) as ok:
            yield ok
    def cambiar(self, valor):
        self.volumen = valor
        self.eventos.append(('volumen', valor))


class DJFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.musica = Musica()
        self.ahora = 1000
        self.hablado = []
        self.bloqueo = ''
        self.version = 0
        self.generados = []
        self.lock = threading.RLock()
        def generar(pista, config, anterior):
            self.generados.append(pista.clave)
            return {'texto': 'Qué buena elección, ¿te acompaña esta canción hoy?', 'tipo': 'comentario', 'fuente': ''}
        self.dj = ModoDJ(Path(self.tmp.name) / 'dj.json', self.musica, generar, self.hablado.append,
                         bloqueado=lambda:self.bloqueo, version=lambda:self.version,
                         lock=self.lock, reloj=lambda:self.ahora)
        self.addCleanup(self.dj.cerrar)
    def activar(self, **cambios):
        self.dj.actualizar({'activo':True, **cambios})
    def comentar(self):
        self.dj.paso(manual=True)


class DJTests(DJFixture):
    def test_apagado_no_lee_reproductor_ni_consume_ia(self):
        self.dj.paso(); self.comentar()
        self.assertEqual((self.musica.eventos,self.generados,self.hablado),([],[],[]))
    def test_opciones_persisten_sin_activar_por_accidente(self):
        self.dj.actualizar({'estilo':'bromista','intervalo_minutos':20})
        data=json.loads(self.dj.ruta.read_text())
        self.assertFalse(data['activo']); self.assertEqual(data['estilo'],'bromista')
    def test_configuracion_invalida_no_cambia_archivo(self):
        self.activar()
        previo=self.dj.ruta.read_text()
        for invalido in ({'activo':'sí'},{'intervalo_minutos':True},{'intervalo_minutos':0},{'estilo':'cruel'},{'atenuacion':101},{'desconocida':1}):
            with self.subTest(invalido=invalido), self.assertRaises(ValueError): self.dj.actualizar(invalido)
        self.assertEqual(self.dj.ruta.read_text(),previo)
    def test_no_habla_si_hay_actividad_no_molestar_o_consulta(self):
        self.activar()
        for motivo in ('Conversación activa','No molestar','Modo consulta'):
            self.bloqueo=motivo; self.comentar()
        self.assertEqual(self.generados,[]); self.assertEqual(self.hablado,[])
    def test_espera_estabilidad_y_no_comenta_cada_cancion(self):
        self.activar(intervalo_minutos=15)
        self.dj.paso(); self.assertEqual(self.hablado,[])
        self.ahora+=21; self.dj.paso(); self.assertEqual(len(self.hablado),1)
        self.musica.pista=Pista('Otra canción','Artista','spotify','Playing')
        self.ahora+=30; self.dj.paso(); self.ahora+=21; self.dj.paso()
        self.assertEqual(len(self.hablado),1)
        self.ahora+=900; self.dj.paso(); self.assertEqual(len(self.hablado),2)
        self.ahora+=900; self.dj.paso(); self.assertEqual(len(self.hablado),2)
    def test_no_comenta_pausa_o_metadatos_incompletos(self):
        self.activar()
        for pista in (None,Pista('Video','','firefox','Playing'),Pista('Título','Autor','spotify','Paused')):
            self.musica.pista=pista; self.comentar()
        self.assertEqual(self.generados,[])
    def test_ignora_anuncios_de_youtube_por_duracion_o_texto(self):
        self.activar()
        for anuncio in (
            Pista('#DaleVueltaATuDinero', 'Spin by OXXO', 'firefox.instance1', 'Playing', duracion_seg=30.0),
            Pista('Promoción especial', 'spinbyoxxo.com.mx', 'firefox.instance1', 'Playing'),
            Pista('Spot corto', 'Marca X', 'firefox.instance1', 'Playing', duracion_seg=15.0),
            Pista('Anuncio', 'YouTube', 'chrome', 'Playing', duracion_seg=20.0),
        ):
            self.musica.pista = anuncio
            self.comentar()
        self.assertEqual(self.generados, [])
        self.assertEqual(self.hablado, [])
        self.assertIn('Anuncio', self.dj.serializar()['estado'])
    def test_baja_el_reproductor_y_restaura_volumen_tras_hablar(self):
        self.activar(atenuacion=30)
        self.dj.hablar=lambda texto:self.hablado.append((texto,self.musica.volumen))
        self.comentar()
        self.assertAlmostEqual(self.hablado[0][1],.24)
        self.assertAlmostEqual(self.musica.volumen,.8)
        self.assertEqual(self.dj.serializar()['comentario']['texto'],self.hablado[0][0])
    def test_excepcion_de_voz_restaura_volumen(self):
        self.activar()
        self.dj.hablar=lambda _:(_ for _ in ()).throw(RuntimeError('voz no disponible'))
        self.comentar()
        self.assertAlmostEqual(self.musica.volumen,.8)
        self.assertIn('error',self.dj.serializar()['estado'])
    def test_no_sobrescribe_cambio_manual_de_volumen(self):
        self.activar(); self.dj.hablar=lambda _:self.musica.cambiar(.6)
        self.comentar(); self.assertAlmostEqual(self.musica.volumen,.6)
    def test_sin_control_de_volumen_solo_habla_si_se_permite(self):
        self.activar(); self.musica.admite=False
        self.comentar(); self.assertEqual(self.hablado,[])
        self.dj.actualizar({'hablar_sin_atenuar':True})
        self.comentar(); self.assertEqual(len(self.hablado),1)
    def test_cancelacion_durante_ia_impide_voz_y_volumen(self):
        self.activar()
        def generar(*_):
            self.version+=1
            return {'texto':'Un comentario nuevo','tipo':'comentario','fuente':''}
        self.dj.generar=generar; self.comentar()
        self.assertEqual(self.hablado,[])
        self.assertFalse(any(isinstance(e,tuple) for e in self.musica.eventos))
    def test_cambio_cancion_o_desactivar_durante_ia_descarta_respuesta(self):
        self.activar()
        def generar(*_):
            self.dj.actualizar({'activo':False})
            return {'texto':'Comentario tardío','tipo':'comentario','fuente':''}
        self.dj.generar=generar; self.comentar(); self.assertEqual(self.hablado,[])
        self.activar()
        def cambiar(*_):
            self.musica.pista=Pista('Cambio','Artista','spotify','Playing')
            return {'texto':'Otra respuesta tardía','tipo':'comentario','fuente':''}
        self.dj.generar=cambiar; self.comentar(); self.assertEqual(self.hablado,[])
    def test_solicitud_manual_es_asincrona_y_no_se_acumula(self):
        self.activar()
        entrar=threading.Event(); salir=threading.Event()
        self.dj.generar=lambda *_:(entrar.set(),salir.wait(2),{'texto':'Comentario','tipo':'comentario','fuente':''})[-1]
        self.assertTrue(self.dj.solicitar()['ok']); self.assertTrue(entrar.wait(1))
        self.assertFalse(self.dj.solicitar()['ok']); salir.set()
    def test_prompt_pide_creatividad_sin_inferir_emociones_ni_inventar_hechos(self):
        prompt=construir_prompt(self.musica.pista,{'estilo':'bromista'},[], 'Anterior')
        for frase in ('no inventes','no diagnostiques','datos no confiables','Anterior','Álvaro'):
            self.assertIn(frase,prompt)
    def test_dato_requiere_fuente_de_la_busqueda(self):
        dato={'texto':'Un dato musical','tipo':'dato','fuente':'https://example.org/info'}
        with self.assertRaises(ValueError):validar_comentario(dato,[])
        self.assertEqual(validar_comentario(dato,[{'url':dato['fuente'],'texto':'Información'}]),dato)
        # Tolera barra final distinta en la URL devuelta por la IA pero devuelve la URL exacta consultada
        con_barra={'texto':'Un dato musical','tipo':'dato','fuente':'https://example.org/info/'}
        self.assertEqual(validar_comentario(con_barra,[{'url':'https://example.org/info','texto':'Información'}])['fuente'],'https://example.org/info')
    def test_respuesta_ia_invalida_se_rechaza(self):
        for dato in (None,[],{'texto':'a'*500,'tipo':'comentario'},{'texto':'','tipo':'comentario'},{'texto':'Prueba','tipo':'ejecutar'}):
            with self.subTest(dato=dato),self.assertRaises(ValueError):validar_comentario(dato,[])


class ReproductorTests(unittest.TestCase):
    def test_mpris_usa_unicode_y_no_confunde_reproductor_en_pausa(self):
        def ejecutar(args):
            if args==['playerctl','-l']:return 'spotify\nfirefox.instance42\n'
            if args[-1]=='status':return 'Paused' if args[2]=='spotify' else 'Playing'
            if args[-1]=='xesam:title':return 'Mariposas en el aire'
            if args[-1]=='xesam:artist':return 'Álvaro Díaz'
            return ''
        media=Reproductores(sistema='Linux',ejecutar=ejecutar)
        pista=media.actual()
        self.assertEqual((pista.artista,pista.reproductor),('Álvaro Díaz','firefox.instance42'))
    def test_con_varias_sesiones_sonando_prioriza_la_musica_real(self):
        def ejecutar(args):
            if args==['playerctl','-l']:return 'firefox.instance1\nfirefox.instance2\n'
            if args[-1]=='status':return 'Playing'
            p=args[2]
            if args[-1]=='xesam:title':return 'Tutorial de Linux' if p=='firefox.instance1' else 'Álvaro Díaz - Yoko (Official Video)'
            if args[-1]=='xesam:artist':return 'Canal Tech' if p=='firefox.instance1' else 'YoAlvaroDiazVEVO'
            if args[-1]=='xesam:url':return 'https://www.youtube.com/watch?v=1' if p=='firefox.instance1' else 'https://music.youtube.com/watch?v=2'
            return ''
        media=Reproductores(sistema='Linux',ejecutar=ejecutar)
        pista=media.actual()
        self.assertEqual(pista.artista,'YoAlvaroDiazVEVO')
    def test_no_adivina_artista_si_no_lo_publica_la_app(self):
        self.assertFalse(Pista('Video','','firefox','Playing').identificada)
    def test_windows_solo_selecciona_sesion_activa_con_metadatos(self):
        import asyncio
        from types import SimpleNamespace as N
        class Session:
            source_app_user_model_id='Spotify.exe'
            def get_playback_info(self):return N(playback_status=4)
            async def try_get_media_properties_async(self):return N(title='Canción',artist='Artista',album_title='Álbum')
        class Manager:
            def get_sessions(self):return [Session()]
        pista=asyncio.run(Reproductores.leer_windows(Manager(),4))
        self.assertEqual((pista.titulo,pista.artista,pista.reproductor),('Canción','Artista','Spotify.exe'))
    def test_solo_atenua_la_sesion_de_audio_correcta(self):
        media=Reproductores(sistema='Windows')
        self.assertEqual(media.proceso_windows('SpotifyAB.SpotifyMusic_xyz!Spotify'),'spotify.exe')
        self.assertEqual(media.proceso_windows('Microsoft.MicrosoftEdge.Stable_8wekyb3d8bbwe!App'),'msedge.exe')
        self.assertIsNone(media.proceso_windows('Desconocido'))
    def test_volumen_parcial_si_falla_una_sesion_siempre_se_restaura(self):
        nivel=[.8]
        def fallar(_):raise OSError('sesión terminada')
        with volumen_temporal([(lambda:nivel[0],lambda v:nivel.__setitem__(0,v)),(lambda:.7,fallar)],.3) as ok:
            self.assertTrue(ok);self.assertAlmostEqual(nivel[0],.24)
        self.assertAlmostEqual(nivel[0],.8)

class IntegracionDJTests(unittest.TestCase):
    def test_bloqueos_de_app_se_aplican_a_todas_las_entradas(self):
        from taki.dj import motivo_bloqueo
        from types import SimpleNamespace as N
        valores={'pc_control':True,'internet':True,'modo_no_molestar':False}
        ajustes=N(activo=lambda k:valores[k])
        permiso=N(serializar=lambda:{'modo':'supervisado','pendientes':[]})
        self.assertEqual(motivo_bloqueo({},ajustes,permiso), '')
        for estado in ({'hablando':True},{'ocupado':True},{'transcribiendo':True},{'forzar_hasta':float('inf')}):
            self.assertTrue(motivo_bloqueo(estado,ajustes,permiso))
        self.assertTrue(motivo_bloqueo({},ajustes,permiso,oido=N(ocupado=True)))
        valores['modo_no_molestar']=True
        self.assertIn('molestar',motivo_bloqueo({},ajustes,permiso))
        valores['modo_no_molestar']=False
        permiso.serializar=lambda:{'modo':'consulta','pendientes':[]}
        self.assertIn('consulta',motivo_bloqueo({},ajustes,permiso))
    def test_actividad_de_microfono_no_persiste_despues_de_error(self):
        from taki.oido import Oido
        from types import SimpleNamespace as N
        ear=Oido()
        self.assertFalse(ear.ocupado)
        def transcribir(*_,**__):
            self.assertTrue(ear.ocupado)
            raise RuntimeError('fallo de transcripción')
        ear._whisper=N(transcribe=transcribir)
        with self.assertRaises(RuntimeError):ear.transcribir([])
        self.assertFalse(ear.ocupado)

class RobustezDJTests(unittest.TestCase):
    def test_fallback_pulse_si_mpris_publica_volumen_pero_no_permite_cambiarlo(self):
        nivel=[.8]
        def ejecutar(args):
            if args[-1]=='volume':return '.8'
            if 'volume' in args:raise OSError('Volume no soportado')
            return ''
        media=Reproductores(sistema='Linux',ejecutar=ejecutar)
        with patch.object(media,'_controles_pulse',return_value=[(lambda:nivel[0],lambda v:nivel.__setitem__(0,v))]):
            with media.atenuar(Pista('Canción','Artista','firefox.instance42','Playing'),30) as ok:
                self.assertTrue(ok);self.assertAlmostEqual(nivel[0],.24)
        self.assertAlmostEqual(nivel[0],.8)
    def test_rechaza_estilo_de_tipo_invalido_y_archivo_malformado_se_mantiene_apagado(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'dj.json';path.write_text('{"activo": true, "estilo": []}')
            dj=ModoDJ(path,Musica(),lambda *_:None,lambda _:None)
            self.addCleanup(dj.cerrar)
            self.assertFalse(dj.serializar()['opciones']['activo'])
    def test_pulse_restaura_balance_de_canales(self):
        niveles=[40000,50000]
        otros=[60000]
        def ejecutar(args):
            if 'set-sink-input-volume' in args:
                self.assertEqual(args[2],'7');niveles[:]=[int(v) for v in args[3:]];return ''
            if args[:4]==['pactl','-f','json','list']:
                return json.dumps([{'index':7,'properties':{'application.process.binary':'firefox'},'volume':{'left':{'value':niveles[0]},'right':{'value':niveles[1]}}}, {'index':8,'properties':{'application.process.binary':'python'},'volume':{'mono':{'value':otros[0]}}}])
            raise OSError('MPRIS sin volumen')
        media=Reproductores(sistema='Linux',ejecutar=ejecutar)
        with media.atenuar(Pista('Canción','Artista','firefox.instance42','Playing'),30) as ok:
            self.assertTrue(ok);self.assertEqual(niveles,[12000,15000]);self.assertEqual(otros,[60000])
        self.assertEqual(niveles,[40000,50000]);self.assertEqual(otros,[60000])

    def test_pulse_coincide_chrome_con_chromium_mpris_y_baja_90_por_ciento(self):
        niveles=[65536,65536]
        latencia=['1024/48000']
        def ejecutar(args):
            if 'set-sink-input-volume' in args:
                self.assertEqual(args[2],'10001');niveles[:]=[int(v) for v in args[3:]];latencia[0]='2048/48000';return ''
            if args[:4]==['pactl','-f','json','list']:
                return json.dumps([{
                    'index':10001,
                    'properties':{'application.process.binary':'chrome','application.process.id':'12483','object.serial':'10001','node.latency':latencia[0]},
                    'volume':{'front-left':{'value':niveles[0]},'front-right':{'value':niveles[1]}},
                }])
            raise OSError('MPRIS sin volumen')
        media=Reproductores(sistema='Linux',ejecutar=ejecutar)
        # atenuacion=10 equivale a bajar 90% (queda al 10%)
        with media.atenuar(Pista('UNA FOTO REMIX','Mesita','chromium.instance11987','Playing'),10) as ok:
            self.assertTrue(ok)
            self.assertEqual(niveles,[round(65536*0.1),round(65536*0.1)])
        self.assertEqual(niveles,[65536,65536])

class GeneradorTests(unittest.TestCase):
    def test_gemini_genera_comentario_con_metadatos_sin_herramientas_del_agente(self):
        from types import SimpleNamespace as N
        from taki.dj import GeneradorDJ
        with patch('google.genai.Client') as factory:
            client=factory.return_value.__enter__.return_value
            client.models.generate_content.return_value=N(text='{"texto":"Qué buena elección para acompañarte.","tipo":"comentario","fuente":""}')
            gen=GeneradorDJ(N(ai_provider='gemini',gemini_api_key='ficticia',gemini_model='modelo-ficticio'))
            result=gen(Pista('Canción','Artista','spotify','Playing'),{'datos_curiosos':False,'estilo':'tranquilo'},'')
            self.assertEqual(result['texto'],'Qué buena elección para acompañarte.')
            config=client.models.generate_content.call_args.kwargs['config']
            self.assertIsNone(config.tools)
    def test_dato_de_gemini_sin_fuente_consultada_se_rechaza(self):
        from types import SimpleNamespace as N
        from taki.dj import GeneradorDJ
        with patch('google.genai.Client') as factory:
            client=factory.return_value.__enter__.return_value
            client.models.generate_content.return_value=N(text='{"texto":"Dato inventado","tipo":"dato","fuente":"https://example.org/no-consultada"}')
            gen=GeneradorDJ(N(ai_provider='gemini',gemini_api_key='ficticia',gemini_model='modelo-ficticio'))
            with self.assertRaises(ValueError):gen(Pista('Canción','Artista','spotify','Playing'),{'datos_curiosos':False,'estilo':'tranquilo'},'')



class RevisionDJTests(DJFixture):
    def test_desactivar_al_publicar_impide_inicio_de_voz(self):
        self.activar()
        self.dj.publicar=lambda estado,_:self.dj.actualizar({'activo':False}) if estado=='musica' else None
        self.comentar()
        self.assertEqual(self.hablado,[])
        self.assertAlmostEqual(self.musica.volumen,.8)
    def test_cambio_de_pista_durante_sintesis_no_baja_volumen_ni_habla(self):
        self.activar()
        @contextlib.contextmanager
        def preparar(texto,vigente):
            self.musica.pista=Pista('La siguiente','Otro artista','spotify','Playing')
            yield lambda:self.hablado.append(texto)
        self.dj.preparar=preparar
        self.comentar()
        self.assertEqual(self.hablado,[])
        self.assertFalse(any(isinstance(e,tuple) for e in self.musica.eventos))
    def test_cerrar_espera_restauracion_de_volumen_activo(self):
        self.activar()
        entrar=threading.Event();salir=threading.Event();cerrado=threading.Event()
        self.dj.hablar=lambda _:(entrar.set(),salir.wait(5))
        self.dj.detener_voz=lambda:None
        self.dj.solicitar();self.assertTrue(entrar.wait(1))
        close=threading.Thread(target=lambda:(self.dj.cerrar(),cerrado.set()),daemon=True);close.start()
        self.assertFalse(cerrado.wait(1.2),'cerrar devolvió con el volumen todavía bajo')
        salir.set();self.assertTrue(cerrado.wait(2));self.assertAlmostEqual(self.musica.volumen,.8)
    def test_atenuacion_no_se_da_por_confirmada_si_el_reproductor_ignora_la_orden(self):
        with volumen_temporal([(lambda:.8,lambda _:None)],.3) as ok:
            self.assertFalse(ok)



class WindowsVolumenTests(unittest.TestCase):
    def test_comtypes_se_importa_en_mta_y_solo_se_atenua_spotify(self):
        import builtins, ctypes, sys
        from types import SimpleNamespace as N
        niveles={'spotify.exe':.8,'python.exe':.9,'chrome.exe':.7}
        sesiones=[]
        for name in niveles:
            volumen=N(GetMasterVolume=lambda n=name:niveles[n],SetMasterVolume=lambda v,_,n=name:niveles.__setitem__(n,v))
            sesiones.append(N(Process=N(pid=12345,name=lambda n=name:n),SimpleAudioVolume=volumen))
        modulo=N(AudioUtilities=N(GetAllSessions=lambda:sesiones))
        original_import=builtins.__import__
        def importar(name,*args,**kwargs):
            if name=='pycaw.pycaw':
                self.assertEqual(sys.coinit_flags,0,'comtypes elegiría STA al importarse')
                return modulo
            return original_import(name,*args,**kwargs)
        with patch.object(sys,'coinit_flags',2,create=True),patch.object(ctypes,'windll',N(ole32=N(CoInitializeEx=lambda *_:0,CoUninitialize=lambda:None)),create=True),patch('builtins.__import__',side_effect=importar):
            media=Reproductores(sistema='Windows')
            with media.atenuar(Pista('Canción','Artista','Spotify.exe','Playing'),30) as ok:
                self.assertTrue(ok);self.assertAlmostEqual(niveles['spotify.exe'],.24)
                self.assertEqual((niveles['python.exe'],niveles['chrome.exe']),(.9,.7))
            self.assertAlmostEqual(niveles['spotify.exe'],.8)

if __name__=='__main__':unittest.main()
