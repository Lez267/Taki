import json
from pathlib import Path
import tempfile
import threading
import unittest
from taki.apariencia import Apariencia
from taki.reproductores import MonitorMusica,Pista,Reproductores

class AparienciaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'apariencia.json';self.a=Apariencia(self.path)
    def test_conserva_diseno_esencial_por_defecto(self):
        data=self.a.serializar()
        self.assertEqual(data['vista'],'esencial')
        self.assertTrue(data['transicion_texto'])
    def test_vistas_y_paletas_se_guardan_y_recuperan(self):
        for vista in ('panorama','notch','esencial'):
            self.a.actualizar({'vista':vista})
            self.assertEqual(Apariencia(self.path).serializar()['vista'],vista)
        for tema in ('noche','aurora','amanecer','ocaso'):
            self.a.actualizar({'vista':'panorama','paleta':tema,'reloj_24h':True})
            self.assertEqual(Apariencia(self.path).serializar()['paleta'],tema)
            self.assertTrue(Apariencia(self.path).serializar()['reloj_24h'])
    def test_valores_ajenos_no_se_guardan(self):
        self.a.actualizar({'vista':'panorama'})
        before=self.path.read_text()
        for dato in ({'vista':'../../.env'},{'paleta':[]},{'reloj_24h':'sí'},{'mostrar_musica':1},{'foo':True}):
            with self.subTest(dato=dato),self.assertRaises(ValueError):self.a.actualizar(dato)
        self.assertEqual(self.path.read_text(),before)
    def test_json_invalido_vuelve_a_esencial(self):
        self.path.write_text('[]')
        self.assertEqual(Apariencia(self.path).serializar()['vista'],'esencial')
    def test_estilos_y_color_sincronizados_se_validan_y_persisten(self):
        for estilo in ('studio','apple','material3','doodles','astryx','liquid'):
            res=self.a.actualizar({'estilo':estilo,'tema':'light','color':'#7C4DFF','intensidad':85,'opacidad':70,'transparencia_modo':'todo','transicion_tarjetas':'tarjetas_3d','transicion_texto':False})
            self.assertEqual(res['estilo'],estilo)
            self.assertEqual(res['tema'],'light')
            self.assertEqual(res['color'],'#7c4dff')
            self.assertEqual(res['intensidad'],85)
            self.assertEqual(res['opacidad'],70)
            self.assertEqual(res['transparencia_modo'],'todo')
            self.assertEqual(res['transicion_tarjetas'],'tarjetas_3d')
            self.assertFalse(res['transicion_texto'])
        reloaded=Apariencia(self.path).serializar()
        self.assertEqual(reloaded['estilo'],'liquid')
        self.assertEqual(reloaded['color'],'#7c4dff')
        self.assertEqual(reloaded['opacidad'],70)
        self.assertEqual(reloaded['transparencia_modo'],'todo')
        self.assertEqual(reloaded['transicion_tarjetas'],'tarjetas_3d')
        self.assertFalse(reloaded['transicion_texto'])
        for bad in ({'estilo':'neon'},{'tema':'sepia'},{'color':'azul'},{'intensidad':150},{'intensidad':True},{'opacidad':10},{'opacidad':120},{'opacidad':False},{'transparencia_modo':'mitad'},{'transicion_tarjetas':'cubo'},{'transicion_texto':'si'},{'transicion_texto':1}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):self.a.actualizar(bad)

class MonitorTests(unittest.TestCase):
    def test_consulta_no_bloquea_y_no_crea_lecturas_simultaneas(self):
        class Reproductor:
            def actual(self):
                entrar.set();soltar.wait(2);return Pista('Canción','Artista','spotify','Playing')
        entrar=threading.Event();soltar=threading.Event()
        monitor=MonitorMusica(Reproductor())
        self.addCleanup(monitor.cerrar)
        self.assertIsNone(monitor.consultar()['pista'])
        self.assertTrue(entrar.wait(1));self.assertIsNone(monitor.consultar()['pista'])
        soltar.set();monitor._thread.join(1)
        self.assertEqual(monitor.consultar()['pista']['titulo'],'Canción')
    def test_cerrar_no_reinicia_consultas(self):
        class Reproductor:
            def actual(self):raise AssertionError('No debe consultar después de cerrar')
        monitor=MonitorMusica(Reproductor());monitor.cerrar()
        self.assertIsNone(monitor.consultar()['pista'])
    def test_controlar_usa_respaldo_seek_cuando_navegador_reporta_sin_siguiente(self):
        cmds=[]
        def fake_exec(cmd):
            cmds.append(cmd)
            if cmd==['playerctl','-l']:return 'firefox.instance_1_2072\n'
            if cmd[0]=='busctl' and cmd[-1]=='CanGoNext':return 'b false'
            if cmd[0]=='busctl' and cmd[-1]=='CanSeek':return 'b true'
            return ''
        rep=Reproductores(ejecutar=fake_exec,sistema='Linux')
        res=rep.controlar_detallado('next')
        self.assertTrue(res['ok'])
        self.assertEqual(res['modo'],'seek')
        self.assertIn(['playerctl','--player','firefox.instance_1_2072','position','10+'],cmds)
    def test_controlar_usa_next_nativo_cuando_reproductor_lo_soporta(self):
        cmds=[]
        def fake_exec(cmd):
            cmds.append(cmd)
            if cmd==['playerctl','-l']:return 'spotify\n'
            if cmd[0]=='busctl' and cmd[-1]=='CanGoNext':return 'b true'
            return ''
        rep=Reproductores(ejecutar=fake_exec,sistema='Linux')
        res=rep.controlar_detallado('next')
        self.assertTrue(res['ok'])
        self.assertEqual(res['modo'],'track')
        self.assertIn(['playerctl','--player','spotify','next'],cmds)
