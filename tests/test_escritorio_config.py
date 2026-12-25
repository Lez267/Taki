import tempfile, unittest
from pathlib import Path
from taki.escritorio_config import PreferenciasEscritorio
from taki.rutas import rutas_usuario

class EscritorioConfigTests(unittest.TestCase):
    def test_preferencias_persisten_y_rechazan_modos_imposibles(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'desktop.json';s=PreferenciasEscritorio(p)
            self.assertEqual(s.serializar()['vista'],'isla')
            self.assertFalse(s.serializar()['cerrar_al_clic_fuera'])
            s.actualizar({'vista':'ambos','activacion':'apagado','respuesta_en':'isla','microfono':'USB Mic','microfono_ganancia':150,'microfono_sensibilidad':75,'oido_perfil':'equilibrado','cancelacion_eco':True,'atenuacion_escucha':0,'confirmacion_rapida':'voz','mostrar_al_escuchar':False,'cerrar_al_clic_fuera':True})
            saved=PreferenciasEscritorio(p).serializar()
            self.assertEqual(saved['activacion'],'apagado')
            self.assertEqual(saved['respuesta_en'],'isla')
            self.assertEqual(saved['microfono'],'USB Mic')
            self.assertEqual(saved['microfono_ganancia'],150)
            self.assertEqual(saved['microfono_sensibilidad'],75)
            self.assertEqual(saved['oido_perfil'],'equilibrado')
            self.assertTrue(saved['cancelacion_eco'])
            self.assertEqual(saved['atenuacion_escucha'],0)
            self.assertEqual(saved['confirmacion_rapida'],'voz')
            self.assertTrue(saved['cerrar_al_clic_fuera'])
            for data in ({'vista':'otro'},{'activacion':'magia'},{'respuesta_en':'ninguno'},{'microfono_ganancia':10},{'microfono_ganancia':400},{'microfono_sensibilidad':5},{'microfono_sensibilidad':120},{'oido_perfil':'ultra'},{'cancelacion_eco':'si'},{'atenuacion_escucha':-1},{'atenuacion_escucha':101},{'atenuacion_escucha':True},{'confirmacion_rapida':'gritar'},{'mostrar_al_escuchar':'no'},{'cerrar_al_clic_fuera':'si'},{'api_key':'oops'},{'pantalla':True},{'posicion':'cualquier'},{'posicion_x':-10}):
                with self.assertRaises(ValueError):s.actualizar(data)
            self.assertEqual(s.serializar()['vista'],'ambos')
    def test_binarios_y_datos_no_se_mezclan_en_instalacion(self):
        base,datos,env=rutas_usuario(Path('/bundle'),True,'Windows',{'LOCALAPPDATA':'/profile/local'})
        self.assertEqual(base,Path('/bundle'));self.assertEqual(datos,Path('/profile/local/Taki/datos'))
        self.assertEqual(env,Path('/profile/local/Taki/.env'))
    def test_desarrollo_conserva_datos_existentes_y_override_aisla_pruebas(self):
        self.assertEqual(rutas_usuario(Path('/src'),False,'Linux',{})[1],Path('/src/datos'))
        self.assertEqual(rutas_usuario(Path('/src'),True,'Linux',{'TAKI_DATA_DIR':'/tmp/test'})[1],Path('/tmp/test/datos'))
