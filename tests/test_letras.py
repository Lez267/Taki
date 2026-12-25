import tempfile
import threading
import unittest
from pathlib import Path
from taki import letras


class LetrasTests(unittest.TestCase):
    def test_lrc_repeticiones_offset_y_no_inventa_palabras(self):
        lines=letras.parsear_lrc('[offset:200]\n[00:01.00][00:09.00]Una luz\n[00:03.50]En casa',12)
        self.assertEqual([x['inicio'] for x in lines],[1.2,3.7,9.2])
        self.assertEqual(lines[0]['texto'],'Una luz')
        self.assertEqual(lines[0]['palabras'],[])
        self.assertEqual(lines[-1]['fin'],12)
    def test_enhanced_lrc_con_tiempos_por_palabra(self):
        lines=letras.parsear_lrc('[00:01.00]<00:01.00>Una <00:01.80>luz<00:02.80>\n[00:04.00]Otra línea',8)
        self.assertEqual(lines[0]['texto'],'Una luz')
        self.assertEqual(lines[0]['palabras'][1],{'texto':'luz','inicio':1.8,'fin':2.8})
    def test_lyricsfile_tiempos_reales_y_respaldo_sin_tiempos(self):
        raw={'lyricsfile':"version: '1.0'\nlines:\n  - text: 'Una luz'\n    start_ms: 1000\n    end_ms: 3200\n    words:\n      - {text: 'Una ', start_ms: 1000, end_ms: 1800}\n      - {text: 'luz', start_ms: 1800, end_ms: 3200}\n"}
        data=letras.normalizar_respuesta(raw,10)
        self.assertEqual(data['tipo'],'palabra')
        self.assertEqual(data['lineas'][0]['palabras'][1]['inicio'],1.8)
        self.assertEqual(letras.normalizar_respuesta({'plainLyrics':'Una luz\nEn casa'},10)['tipo'],'texto')
        self.assertEqual(letras.normalizar_respuesta({'instrumental':True},10)['tipo'],'instrumental')
    def test_yaml_peligroso_y_tiempos_invalidos_no_entran_al_renderer(self):
        for raw in ['lines: &x [*x]', '!!python/object:os.system {}', 'lines: [{text: luz, start_ms: -1}]']:
            data=letras.normalizar_respuesta({'lyricsfile':raw,'syncedLyrics':'[00:02.00]Respaldo'},10)
            self.assertEqual(data['lineas'][0]['texto'],'Respaldo')
        self.assertEqual(letras.parsear_lrc('[99:99.99]mal\n[00:02]bien',8)[0]['texto'],'bien')
    def test_desactivado_no_red_y_opciones_validas(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls=[]
            service=letras.ServicioLetras(Path(tmp)/'letras.json',lambda:{'pista':{'titulo':'Uno','artista':'Dos'}},descargar=lambda p:calls.append(p))
            self.assertEqual(service.estado()['estado'],'desactivado');self.assertEqual(calls,[])
            for val in (
                {'activo':'sí'},{'desfase_ms':True},{'desfase_ms':20001},
                {'modo_barra':'invalido'},{'estilo_letras':'otro'},
                {'intensidad_movimiento':'extrema'},{'mostrar_contexto':'si'},
                {'versos_largos':'saltar'},{'ocultar_micro_letra':'no'},
                {'desfases_reproductor':{'spotify':25000}},{'desfases_reproductor':{'':100}},
                {'url':'https://bad.invalid'},
            ):
                with self.assertRaises(ValueError):service.actualizar(val)
            self.assertEqual(service.estado()['opciones']['estilo_letras'],'simple')
            self.assertEqual(service.estado()['opciones']['intensidad_movimiento'],'media')
            self.assertTrue(service.estado()['opciones']['mostrar_contexto'])
            self.assertEqual(service.estado()['opciones']['versos_largos'],'bloques')
            self.assertTrue(service.estado()['opciones']['ocultar_micro_letra'])
            service.actualizar({
                'activo':True,'desfase_ms':350,'modo_barra':'letra',
                'estilo_letras':'flujo','intensidad_movimiento':'expresiva',
                'mostrar_contexto':False,'versos_largos':'desplazar',
                'ocultar_micro_letra':False,'desfases_reproductor':{'Google Chrome':-250,'Spotify':150},
            })
            service.actualizar({'estilo_letras':'sencillo'})
            service.actualizar({'estilo_letras':'cinetico','desfases_reproductor':{'Spotify':None}})
            service.cerrar()
            reloaded=letras.ServicioLetras(Path(tmp)/'letras.json',lambda:{}).estado()['opciones']
            self.assertEqual(reloaded['desfase_ms'],350)
            self.assertEqual(reloaded['modo_barra'],'letra')
            self.assertEqual(reloaded['estilo_letras'],'cinetico')
            self.assertEqual(reloaded['intensidad_movimiento'],'expresiva')
            self.assertFalse(reloaded['mostrar_contexto'])
            self.assertEqual(reloaded['versos_largos'],'desplazar')
            self.assertFalse(reloaded['ocultar_micro_letra'])
            self.assertEqual(reloaded['desfases_reproductor'],{'chromium':-250})
    def test_pista_anterior_no_contamina_cambio_y_apagado(self):
        with tempfile.TemporaryDirectory() as tmp:
            entered=threading.Event();release=threading.Event();done=threading.Event()
            current={'pista':{'titulo':'Primera','artista':'Taki','reproductor':'test','duracion_seg':10}}
            def fetch(p):
                entered.set();release.wait(2);done.set();return {'syncedLyrics':'[00:01]Primera'}
            service=letras.ServicioLetras(Path(tmp)/'l.json',lambda:current,descargar=fetch)
            service.actualizar({'activo':True});service.estado();self.assertTrue(entered.wait(1))
            current['pista']={**current['pista'],'titulo':'Segunda'}
            self.assertEqual(service.estado()['lineas'],[])
            service.actualizar({'activo':False});release.set();self.assertTrue(done.wait(1))
            self.assertEqual(service.estado()['lineas'],[]);service.cerrar()
    def test_lrc_no_expande_producto_marcas_por_palabras_sin_limite(self):
        source='[00:01.00]'*400+''.join(f'<00:01.{i:03d}>a ' for i in range(400))+'<00:03.00>'
        lines=letras.parsear_lrc(source,10)
        self.assertLessEqual(len(lines),500)
        self.assertLessEqual(sum(len(line['palabras']) for line in lines),4000)
        self.assertLessEqual(sum(len(line['texto']) for line in lines),64000)

    def test_youtube_limpia_solo_etiquetas_editoriales_y_conserva_unicode(self):
        q=letras.preparar_consulta({'titulo':'Álvaro Díaz - Una mañana (Official Video)','artista':'AlvaroDiazVEVO','reproductor':'firefox'})
        self.assertEqual(q['titulo'],'Una mañana');self.assertEqual(q['artista'],'Álvaro Díaz')
        original={'titulo':'Idea - Segunda parte','artista':'Taki','reproductor':'spotify'}
        self.assertEqual(letras.preparar_consulta(original),original)
        live=letras.preparar_consulta({'titulo':'Una mañana (En vivo)','artista':'Taki - Topic','reproductor':'chromium'})
        self.assertEqual(live['titulo'],'Una mañana (En vivo)');self.assertEqual(live['artista'],'Taki')

    def test_identificacion_y_permiso_internet(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=letras.ServicioLetras(Path(tmp)/'l.json',lambda:{'pista':{'titulo':'Uno','artista':'Dos'}},permitido=lambda:False)
            s.actualizar({'activo':True})
            self.assertEqual(s.estado()['estado'],'sin_internet');s.cerrar()

    def test_lyricsplus_palabra_a_palabra_y_cascada_proveedores(self):
        raw = {
            '_fuente': 'LyricsPlus · apple',
            'lyrics': [
                {
                    'time': 1500, 'duration': 2500, 'text': 'Quiere volver',
                    'syllabus': [
                        {'text': 'Quiere', 'time': 1500, 'duration': 900},
                        {'text': 'volver', 'time': 2500, 'duration': 1500},
                    ],
                },
                {'time': 4200, 'duration': 2000, 'text': 'A ser mi mujer', 'syllabus': []},
            ],
        }
        norm = letras.normalizar_respuesta(raw, 180)
        self.assertEqual(norm['tipo'], 'palabra')
        self.assertEqual(norm['fuente'], 'LyricsPlus · apple')
        self.assertEqual(norm['lineas'][0]['palabras'][0], {'texto': 'Quiere ', 'inicio': 1.5, 'fin': 2.4})
        self.assertEqual(norm['lineas'][0]['palabras'][1], {'texto': 'volver', 'inicio': 2.5, 'fin': 4.0})
        from unittest.mock import patch
        pista = {'titulo': 'Test', 'artista': 'Artista', 'duracion_seg': 180}
        with patch.object(letras, 'consultar_lyricsplus', return_value={}), \
             patch.object(letras, 'consultar_lrclib', return_value={}), \
             patch.object(letras, 'consultar_lrclib_busqueda', return_value={'syncedLyrics': '[00:02.00]Fallback', '_fuente': 'LRCLIB'}):
            res = letras.consultar_proveedores(pista)
            self.assertEqual(letras.normalizar_respuesta(res, 180)['lineas'][0]['texto'], 'Fallback')

    def test_validacion_duracion_detecta_video_con_intro_y_prioriza_proveedor_validado(self):
        raw_desfasado = {
            '_fuente': 'LyricsPlus · Apple',
            'metadata': {'totalDuration': '3:41.295'},
            'lyrics': [{'time': 1000, 'duration': 2000, 'text': 'Verso', 'syllabus': []}],
        }
        norm_bad = letras.normalizar_respuesta(raw_desfasado, 281.5)
        self.assertEqual(norm_bad['validacion']['estado'], 'desfasada')
        self.assertGreater(abs(norm_bad['validacion']['diferencia_seg']), 50)

        raw_exacto = {
            '_fuente': 'LRCLIB',
            'duration': 280,
            'syncedLyrics': '[00:19.00]Verso exacto del video',
        }
        norm_ok = letras.normalizar_respuesta(raw_exacto, 281.5)
        self.assertEqual(norm_ok['validacion']['estado'], 'validada')

        from unittest.mock import patch
        pista = {'titulo': 'Video', 'artista': 'Artista', 'duracion_seg': 281.5}
        with patch.object(letras, 'consultar_lyricsplus', return_value=raw_desfasado), \
             patch.object(letras, 'consultar_lrclib', return_value=raw_exacto), \
             patch.object(letras, 'consultar_lrclib_busqueda', return_value={}):
            elegido = letras.consultar_proveedores(pista)
            self.assertEqual(elegido['_fuente'], 'LRCLIB')

    def test_youtube_multiartista_invertido_y_desfase_por_pista_persistente(self):
        q1 = letras.preparar_consulta({'titulo': 'Rei, Neo Pistea, DUKI - Pininfarina (Remix)', 'artista': 'Rei', 'reproductor': 'chromium'})
        self.assertEqual(q1['titulo'], 'Pininfarina (Remix)')
        self.assertEqual(q1['artista'], 'Rei, Neo Pistea, DUKI')
        self.assertEqual(q1['_artista_principal'], 'Rei')

        q2 = letras.preparar_consulta({'titulo': 'NO ME CONOCEN (REMIX) - BANDIDO, DUKI, REI, TIAGO PZK (VIDEO OFICIAL)', 'artista': 'Bandido', 'reproductor': 'chromium'})
        self.assertEqual(q2['titulo'], 'NO ME CONOCEN (REMIX)')
        self.assertEqual(q2['artista'], 'BANDIDO, DUKI, REI, TIAGO PZK')
        self.assertEqual(q2['_artista_principal'], 'Bandido')

        q3 = letras.preparar_consulta({'titulo': 'KHEA || BZRP Music Sessions #34', 'artista': 'Bizarrap', 'reproductor': 'chromium'})
        self.assertEqual(q3['titulo'], 'KHEA || BZRP Music Sessions #34')

        with tempfile.TemporaryDirectory() as tmp:
            pista_actual = {'pista': {'titulo': 'Video Oficial', 'artista': 'Artista', 'reproductor': 'chromium.instance1', 'duracion_seg': 281.5}}
            srv = letras.ServicioLetras(Path(tmp) / 'letras.json', lambda: pista_actual, descargar=lambda p: {})
            srv.actualizar({'desfase_pista_ms': -18500})
            self.assertEqual(srv.estado()['desfase_pista_ms'], -18500)
            srv.cerrar()

            # Incluso si cambia el PID de Chromium, recupera el desfase guardado en disco
            pista_actual['pista']['reproductor'] = 'chromium.instance999'
            srv2 = letras.ServicioLetras(Path(tmp) / 'letras.json', lambda: pista_actual, descargar=lambda p: {})
            self.assertEqual(srv2.estado()['desfase_pista_ms'], -18500)
            srv2.actualizar({'desfase_pista_ms': None})
            self.assertIsNone(srv2.estado()['desfase_pista_ms'])
            srv2.cerrar()

    def test_bitchord_segunda_voz_y_alineacion_dueto(self):
        # 1. Segunda voz entre paréntesis en LRC (línea y palabras)
        lines = letras.parsear_lrc("[00:10.00]Pero igual no te voy a pedir perdón (pedir perdón)\n[00:14.00][Coro]\n[00:15.00]Siguiente línea", 30)
        self.assertEqual(lines[0]['texto'], 'Pero igual no te voy a pedir perdón')
        self.assertEqual(lines[0]['fondo']['texto'], 'pedir perdón')
        self.assertTrue(lines[1].get('seccion'))
        self.assertEqual(lines[1]['texto'], 'Coro')

        # 2. Dueto v1 / v2 + coro grupal v1000 en LyricsPlus + palabras en segunda voz
        raw_duet = {
            '_fuente': 'LyricsPlus · Apple',
            'lyrics': [
                {'time': 1000, 'duration': 3000, 'text': 'Yo te miro (te miro)', 'element': {'singer': 'v1'},
                 'syllabus': [
                     {'text': 'Yo', 'time': 1000, 'duration': 500},
                     {'text': 'te', 'time': 1500, 'duration': 500},
                     {'text': 'miro', 'time': 2000, 'duration': 600},
                     {'text': '(te', 'time': 2700, 'duration': 500},
                     {'text': 'miro)', 'time': 3200, 'duration': 600},
                 ]},
                {'time': 4500, 'duration': 3000, 'text': 'Y tú respondes', 'element': {'singer': 'v2'}, 'syllabus': []},
                {'time': 8000, 'duration': 3000, 'text': 'Cantamos juntos', 'element': {'singer': 'v1000'}, 'syllabus': []},
            ],
        }
        norm = letras.normalizar_respuesta(raw_duet, 20)
        self.assertEqual(norm['lineas'][0]['texto'], 'Yo te miro')
        self.assertEqual(norm['lineas'][0]['fondo']['texto'], 'te miro')
        self.assertEqual(len(norm['lineas'][0]['fondo']['palabras']), 2)
        self.assertNotIn('alineacion', norm['lineas'][0])
        self.assertEqual(norm['lineas'][1].get('alineacion'), 'fin')
        self.assertTrue(norm['lineas'][2].get('coro'))

if __name__=='__main__':unittest.main()
